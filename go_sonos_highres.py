"""
This file is for use with the Pimoroni HyperPixel 4.0 Square (Non Touch) High Res display
it integrates with your local Sonos sytem to display what is currently playing
"""
import asyncio
from copy import copy
import logging
from logging.handlers import RotatingFileHandler
import performance as perf
import os
import re
import signal
import subprocess
import sys
import time
from io import BytesIO

from aiohttp import ClientError, ClientSession
from PIL import Image

import async_demaster
from radio_logos import RadioLogos
from radio_stations import RadioStations
from music_covers import MAX_IMAGE, MusicCovers, read_limited, speaker
from display_controller import DisplayController, SonosDisplaySetupError
from sonos_user_data import SonosData
from webhook_handler import SonosWebhook

_LOGGER = logging.getLogger(__name__)

try:
    import sonos_settings
except ImportError:
    _LOGGER.error("ERROR: Config file not found. Copy 'sonos_settings.py.example' to 'sonos_settings.py' before you edit. You can do this with the command: cp sonos_settings.py.example sonos_settings.py")
    sys.exit(1)

show_spotify_code = getattr(sonos_settings, "show_spotify_code", None)
show_spotify_albumart = getattr(sonos_settings, "show_spotify_albumart", None)

if show_spotify_code or show_spotify_albumart:
    try:
        import spotipy
        from spotipy.oauth2 import SpotifyClientCredentials
        spotify_import_success = True
    except ImportError:
        _LOGGER.error("ERROR: spotipy not found. Install spotipy with the command: pip install spotipy")
        sys.exit(1)

###############################################################################
# Global variables and setup
API_STANDBY_FAILURES = 6

# Hold only the last compressed cover. A stable URL can change its contents.
COVER_TTL = 300
MAX_COVER_EDGE = 4096
DISPLAY_EDGE = 720


###############################################################################
# Functions

async def get_image_data(session, url):
    """Return image data from a URL if available."""
    if not url:
        return None

    try:
        async with session.get(url, timeout=10) as response:
            response.raise_for_status()
            content_type = response.headers.get('content-type')
            if content_type and not content_type.startswith('image/'):
                _LOGGER.warning(
                    "Not a valid image type (%s): %s", content_type, url)
                return None
            return await read_limited(response, MAX_IMAGE)
    except asyncio.TimeoutError:
        perf.field("timeout", "yes")
        _LOGGER.warning("Image request timed out")
    except ClientError as err:
        _LOGGER.warning("Problem connecting to %s [%s]", url, err)
    except Exception as err:
        _LOGGER.warning("Image failed to load: %s [%s]", url, err)
    return None


def decode_image(data):
    """Fully decode before handing an image to Tk or caching its bytes."""
    if not data or len(data) > MAX_IMAGE:
        return None
    image = None
    try:
        # Only use lazy decoders for remote artwork. Check before allocating pixels.
        image = Image.open(BytesIO(data), formats=("JPEG", "PNG", "GIF", "WEBP", "BMP"))
        if max(image.size) > MAX_COVER_EDGE:
            raise ValueError(f"cover dimensions exceed limit: {image.size}")
        if image.format == "JPEG":
            image.draft("RGB", (DISPLAY_EDGE, DISPLAY_EDGE))
        image.load()
        if image.mode in ("P", "PA"):
            alpha = image.mode == "PA" or "transparency" in image.info or image.palette.mode == "RGBA"
            image = image.convert("RGBA" if alpha else "RGB")
        # Bound retained images in the active and prefetched slots.
        if max(image.size) > 2 * DISPLAY_EDGE:
            image.thumbnail((2 * DISPLAY_EDGE, 2 * DISPLAY_EDGE))
        return image
    except (OSError, ValueError, SyntaxError, Image.DecompressionBombError) as err:
        if image is not None:
            image.close()
        _LOGGER.warning("Invalid image: %s", err)
        return None


def retry_due(display):
    retry = getattr(display, "_cover_retry", None)
    return retry is not None and time.monotonic() >= retry[1]


async def load_cover(session, display, url, source, station, prepare):
    key = (url, source, station if source == "radio" else None)
    retry = getattr(display, "_cover_retry", None)
    display._cover_retry = None
    cached = getattr(display, "_last_cover", None)
    if cached and cached[0] == key and time.monotonic() < cached[1]:
        perf.field("cover", "ram")
        with perf.stage("decode_ms"):
            return decode_image(cached[2])

    perf.field("cover", "network" if url else "missing")
    with perf.stage("download_ms"):
        data = await prepare(get_image_data(session, url))
    with perf.stage("decode_ms"):
        image = decode_image(data)
    if image is not None and len(data) <= MAX_IMAGE:
        display._last_cover = (key, time.monotonic() + COVER_TTL, data)
    elif url and image is None:
        delay = 60 if retry and retry[0] == key else 10
        display._cover_retry = (key, time.monotonic() + delay)
    return image


def frame_key(data):
    return tuple(getattr(data, name, None) for name in (
        "room", "status", "type", "station", "previous_track", "trackname",
        "artist", "album", "uri", "image_uri"))


class SupersededFrame(Exception):
    """A newer playback state arrived while preparing this frame."""


async def redraw(session, sonos_data, display):
    """Serialize renders without delaying status updates or cancelling the monitor."""
    if not hasattr(display, "_render_lock"):
        display._render_lock = asyncio.Lock()
        display._render_task = None
        display._render_pending = False

    active = display._render_task
    if active and not active.done() and display._render_key != frame_key(sonos_data):
        active.cancel()

    async with display._render_lock:
        # A queued caller reads the latest state after acquiring the lock.
        key = display._render_key = frame_key(sonos_data)

        async def prepare(operation):
            task = display._render_task = asyncio.create_task(operation)
            try:
                # A child cancellation supersedes this frame. Parent cancellation
                # must still propagate during service shutdown.
                await asyncio.wait({task})
                if task.cancelled():
                    raise SupersededFrame
                result = task.result()
                if key != frame_key(sonos_data):
                    raise SupersededFrame
                return result
            finally:
                display._render_task = None
                if not task.done():
                    task.cancel()
                    await asyncio.gather(task, return_exceptions=True)

        try:
            await render_frame(session, sonos_data, display, prepare)
        except SupersededFrame:
            _LOGGER.debug("Discarded superseded frame")


async def render_frame(session, sonos_data, display, prepare):
    music = getattr(display, "music_covers", None)
    if music and (sonos_data.status != "PLAYING" or sonos_data.type != "track"
                  or show_spotify_albumart or show_spotify_code or not speaker(sonos_data.image_uri)):
        music.reset()
        music = None
    if music:
        music.sync(sonos_data.image_uri, sonos_data.next_image_uri)
    logos = getattr(display, "radio_logos", None)
    if sonos_data.status == "API error":
        if sonos_data.failures >= API_STANDBY_FAILURES and display.is_showing:
            if logos:
                logos.pause()
            display.hide_album()
            _LOGGER.warning("Display standby after %d failed Sonos polls", sonos_data.failures)
        return

    radio = (logos is not None and sonos_data.type == "radio"
             and bool((sonos_data.station or "").strip()) and not show_spotify_albumart)
    if music or radio or sonos_data.status != "PLAYING":
        display._cover_retry = None
    if logos and not radio:
        logos.reset()
    elif radio and sonos_data.status != "PLAYING":
        logos.pause()

    pil_image = None
    code_image = None
    spotify_code_uri = None
    spotify_albumart_uri = None
    spotify_client_id = None
    spotify_client_secret = None
    spotify_auth_success = False 

    def should_sleep():
        """Determine if screen should be sleeping."""
        if sonos_data.type == "line_in":
            return getattr(sonos_settings, "sleep_on_linein", False)
        if sonos_data.type == "TV":
            return getattr(sonos_settings, "sleep_on_tv", False)

    if should_sleep():
        if display.is_showing:
            _LOGGER.debug("Input source is %s, sleeping", sonos_data.type)
            display.hide_album()
        return

    # see if something is playing
    if sonos_data.status == "PLAYING":
        new_track_info = sonos_data.is_track_new()
        force_update = bool(display._render_pending or retry_due(display) or (music and music.changed)
                            or (radio and logos.needs_update()))
        # Cleanup may await network responses. Never write cleaned text back to live state.
        sonos_data = copy(sonos_data)

        if not new_track_info:
            # Ensure the album frame is displayed in case the current track was paused, seeked, etc
            if not display.is_showing:
                _LOGGER.debug("Waking up display...")
                force_update = True
                display.show_album()

        if new_track_info or force_update:
            # A cancelled render already consumed is_track_new(). Retry on recovery.
            display._render_pending = True
            # slim down the album and track names
            if sonos_settings.demaster and sonos_data.type not in ["line_in", "TV"]:
                offline = not getattr(
                    sonos_settings, "demaster_query_cloud", False)
                with perf.stage("cleanup_ms"):
                    sonos_data.trackname = await prepare(async_demaster.strip_name(sonos_data.trackname, session, offline))
                    sonos_data.album = await prepare(async_demaster.strip_name(sonos_data.album, session, offline))

            _LOGGER.debug("The new_track_info state is %s and force_update state is %s, resetting display with new information", new_track_info, force_update)

            if sonos_data.artist != "" and sonos_data.trackname !="":
                if show_spotify_code or show_spotify_albumart:
                    spotify_client_id = getattr(sonos_settings, "spotify_client_id", None)
                    spotify_client_secret = getattr(sonos_settings, "spotify_client_secret", None)

                    if spotify_client_id and spotify_client_secret:
                        client_credentials_manager = SpotifyClientCredentials(spotify_client_id, spotify_client_secret)
                        try:
                            spotify_auth_success = True
                            spotify = spotipy.Spotify(client_credentials_manager=client_credentials_manager)
                            _LOGGER.debug("Authorising Spotify developer account successful")
                        except:
                            spotify_auth_success = False
                            _LOGGER.warning("Problem authorising Spotify developer account, please check your credentials in sonos_settings.py are correct")
                    else:
                        spotify_auth_success = False

                if spotify_client_id and spotify_client_secret:
                    if show_spotify_code or show_spotify_albumart and spotify_auth_success:
                        spotify_code_path = "https://scannables.scdn.co/uri/plain/png/368A7D/white/320/"

                        try:
                            results = spotify.search(q="artist:" + re.sub("´|`|'|’", "", sonos_data.artist) + " track:" + re.sub("´|`|'|’", "", sonos_data.trackname), type="track", limit=1, market=sonos_settings.spotify_market)

                            if results['tracks']['total'] != 0:
                                results = results['tracks']['items'][0]  # Find top result
                                uri = results['uri']
                                spotify_albumart_uri = results['album']['images'][0]['url']
                                _LOGGER.debug("Spotify album art URI successfully obtained: %s", spotify_albumart_uri)
                                if sonos_data.uri.startswith('x-sonos-spotify:'):
                                    spotify_code_uri = sonos_data.uri.replace('x-sonos-spotify:', '')
                                else:                            
                                    spotify_code_uri = uri
                                _LOGGER.debug("Spotify Code URI successfully obtained: %s", spotify_code_uri)
                            else:
                                spotify_code_uri = None
                                spotify_albumart_uri = None
                        except:
                            spotify_code_uri = None
                            spotify_albumart_uri = None
                            _LOGGER.warning("Problem searching Spotify, defaulting to Sonos system")

                        if spotify_code_uri != None:
                            spotify_code_url = "".join(filter(None, [spotify_code_path, spotify_code_uri]))
                        else:
                            spotify_code_url = None

                        if spotify_code_url != None:
                            code_data = await prepare(get_image_data(session, spotify_code_url))
                            if code_data:
                                code_image = decode_image(code_data)
                            else:
                                code_image = None
                        else:
                            code_image = None

                        if code_image == None:
                                _LOGGER.warning("Spotify Code not available")
                        if spotify_albumart_uri == None:
                                _LOGGER.warning("Spotify album art not available")
                    else:
                        code_image = None
                else:
                    if show_spotify_code or show_spotify_albumart:
                        _LOGGER.warning("No Spotify API client ID or Secret in settings file, cannot search the Spotify API")
            else:
                _LOGGER.debug("Either artist and/or trackname was blank, skipped searching Spotify")

            if show_spotify_albumart and spotify_auth_success and spotify_albumart_uri != None:
                cover_url = spotify_albumart_uri
            else:
                cover_url = sonos_data.image_uri

            if music:
                pil_image = music.current()
            elif radio:
                pil_image = logos.current(sonos_data.station, cover_url, getattr(sonos_data, "station_logo", ""))
                perf.field("cover", "radio_ready" if pil_image is not None else "radio_pending")
            else:
                pil_image = await load_cover(
                    session, display, cover_url, sonos_data.type, sonos_data.station, prepare
                )
            fallback = pil_image is None
            perf.field("fallback", "yes" if fallback else "no")
            if pil_image is None and sonos_data.type == "line_in":
                pil_image = Image.open(sys.path[0] + "/line_in.png")
            elif pil_image is None and sonos_data.type == "TV":
                pil_image = Image.open(sys.path[0] + "/tv.png")

            if pil_image is None:
                if show_spotify_code or show_spotify_albumart:
                    pil_image = Image.open(sys.path[0] + "/spotify_sonos.png")
                else:
                    pil_image = Image.open(sys.path[0] + "/sonos.png")
                if not radio and not music:
                    _LOGGER.warning("Image not available, using default")

            if fallback:
                # Finish reading the bundled PNG and release its file descriptor.
                pil_image.load()
            with perf.stage("display_ms"):
                display.update(code_image, pil_image, sonos_data)
            display._render_pending = False
    else:
        display.hide_album()


def log_git_hash():
    """Log the current git hash for troubleshooting purposes."""
    try:
        git_hash = subprocess.check_output(
            ["git", "describe", "--always"], cwd=sys.path[0], text=True).strip()
    except (OSError, subprocess.CalledProcessError) as err:
        _LOGGER.debug("Error getting current version: %s", err)
    else:
        _LOGGER.info("Current script version: %s", git_hash)


def setup_logging():
    """Set up logging facilities for the script."""
    log_level = getattr(sonos_settings, "log_level", logging.INFO)
    log_file = getattr(sonos_settings, "log_file", None)
    if log_file:
        log_path = os.path.expanduser(log_file)
    else:
        log_path = None

    fmt = "%(asctime)s %(levelname)7s - %(message)s"
    logging.basicConfig(format=fmt, level=log_level)

    # Suppress overly verbose logs from libraries that aren't helpful
    logging.getLogger("aiohttp.access").setLevel(logging.WARNING)
    logging.getLogger("PIL.PngImagePlugin").setLevel(logging.WARNING)

    if log_path is None:
        return

    log_path_exists = os.path.isfile(log_path)
    log_dir = os.path.dirname(log_path)

    if (log_path_exists and os.access(log_path, os.W_OK)) or (
        not log_path_exists and os.access(log_dir, os.W_OK)
    ):
        _LOGGER.info("Writing to log file: %s", log_path)
        logfile_handler = RotatingFileHandler(log_path, maxBytes=1024**2, backupCount=2)

        logfile_handler.setLevel(log_level)
        logfile_handler.setFormatter(logging.Formatter(fmt))

        logger = logging.getLogger("")
        logger.addHandler(logfile_handler)
    else:
        _LOGGER.error(
            "Cannot write to %s, check permissions and ensure directory exists", log_path)


async def open_display(*args):
    """Allow XWayland to start after the user service, without delaying a ready desktop."""
    for attempt in range(16):
        try:
            display = DisplayController(*args)
        except SonosDisplaySetupError as error:
            if attempt == 15:
                _LOGGER.error("Desktop unavailable after 16 attempts: %s", error)
                raise
            if attempt == 0:
                _LOGGER.warning("Waiting for desktop: %s", error)
            await asyncio.sleep(2)
        else:
            _LOGGER.info("Display ready on attempt %d", attempt + 1)
            return display


async def main():
    """Let startup and polling failures propagate to the service manager."""
    loop = asyncio.get_running_loop()
    task = asyncio.current_task()
    for signame in ("SIGINT", "SIGTERM", "SIGQUIT"):
        loop.add_signal_handler(getattr(signal, signame), task.cancel)

    setup_logging()
    perf.enabled = getattr(sonos_settings, "performance_logging", False) is True
    log_git_hash()
    show_details_timeout = getattr(
        sonos_settings, "show_details_timeout", None)
    overlay_text = getattr(sonos_settings, "overlay_text", None)
    show_play_state = getattr(sonos_settings, "show_play_state", None)
    use_font_family = getattr(sonos_settings, "use_font_family", "Consolas")

    if sonos_settings.room_name_for_highres == "":
        print("No room name found in sonos_settings.py")
        print("You can specify a room name manually below")
        print("Note: manual entry works for testing purposes, but if you want this to run automatically on startup then you should specify a room name in sonos_settings.py")
        print("You can edit the file with the command: nano sonos_settings.py")
        print("")
        sonos_room = input("Enter a Sonos room name for testing purposes>>>  ")
    else:
        sonos_room = sonos_settings.room_name_for_highres
        _LOGGER.info("Monitoring room: %s", sonos_room)

    display = await open_display(
        loop, sonos_settings.show_details, sonos_settings.show_artist_and_album,
        show_details_timeout, overlay_text, show_play_state, show_spotify_code, use_font_family
    )
    try:
        async with ClientSession() as session:
            await monitor(session, display, sonos_room)
    finally:
        display.cleanup(wake=sys.exc_info()[0] in (None, asyncio.CancelledError, KeyboardInterrupt))


async def monitor(session, display, sonos_room):
    stations = RadioStations(session)
    sonos_data = SonosData(
        sonos_settings.sonos_http_api_address,
        sonos_settings.sonos_http_api_port,
        sonos_room,
        session,
        stations,
    )

    display.music_covers = MusicCovers(
        session, decode_image, getattr(sonos_settings, "music_prefetch", True)
    )
    display.radio_logos = RadioLogos(
        session, f"http://{sonos_data.api_host}:{sonos_data.api_port}", decode_image
    )

    async def webhook_callback():
        """Callback to trigger after webhook is processed."""
        await redraw(session, sonos_data, display)

    webhook = SonosWebhook(display, sonos_data, webhook_callback)
    try:
        await webhook.listen()
        while True:
            if sonos_data.poll_due() or (stations.changed and sonos_data.is_playing()):
                stations.changed = False
                with perf.measure("poll"):
                    with perf.stage("api_ms"):
                        await sonos_data.refresh()
                    await redraw(session, sonos_data, display)
            elif display.music_covers.changed:
                with perf.measure("music_update"):
                    await redraw(session, sonos_data, display)
            elif sonos_data.status == "PLAYING" and retry_due(display):
                with perf.measure("cover_retry"):
                    await redraw(session, sonos_data, display)
            elif sonos_data.status == "PLAYING" and display.radio_logos.needs_update():
                with perf.measure("radio_update"):
                    await redraw(session, sonos_data, display)
            display.music_covers.tick()
            await asyncio.sleep(1)
    finally:
        stations.reset()
        display.music_covers.reset()
        display.radio_logos.reset()
        await webhook.stop()


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except (asyncio.CancelledError, KeyboardInterrupt):
        pass
