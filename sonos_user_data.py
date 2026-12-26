"""
Helper class to retrieve and process data from `node-http-sonos-api`.
"""
from datetime import timedelta
import asyncio
import logging
import re
import time
from urllib.parse import quote, unquote
import sonos_settings

from aiohttp import ClientError, ClientTimeout


_LOGGER = logging.getLogger(__name__)

# Only standalone radio status tokens. Leave song titles and raw event identity intact.
_RADIO_STATUS = re.compile(r"(?:ZPSTREAM|ZPSTR(?:EAM)?_[A-Z0-9_]+)", re.I)

# Sonos shows the file name of a stream until the station sends a title.
_STREAM_FILE = re.compile(r"\S+\.(?:mp3|aac|m3u8?|pls|ogg|opus|flac)(?:\?\S*)?", re.I)

PLAYING_CHECK_SECONDS = 10
IDLE_CHECK_SECONDS = 30


def checked_room(value):
    """Keep the original Unicode name, but reject paths and malformed input."""
    if (not isinstance(value, str) or not value.strip() or not value.isprintable()
            or value.strip() in (".", "..") or "/" in value or "\\" in value
            or re.match(r"^[A-Za-z][A-Za-z0-9+.-]*:", value.lstrip())):
        raise ValueError("Invalid Sonos room")
    return value


def is_stream_file(title, uri):
    """Recognize the end of the stream address, or an audio file name, used as a title."""
    title = title.strip()
    path, mark, query = uri.partition("?")
    return bool(title) and (unquote(title) == unquote(path.rpartition("/")[2] + mark + query)
                            or _STREAM_FILE.fullmatch(title) is not None)


class SonosData():
    """Holds all data related to the chosen Sonos speaker."""

    def __init__(self, api_host, api_port, sonos_room, session, stations=None):
        """Initialize the object."""
        self.stations = stations
        self.api_host = api_host
        self.api_port = api_port
        self.retry_at = 0
        self.failures = 0
        self.last_poll = 0
        self.last_webhook = 0
        self.previous_image_uri = None
        self.previous_track = None
        self.next_image_uri = None
        self.room = checked_room(sonos_room)
        self.session = session
        self.poll_count = 0
        self.webhook_count = 0
        self.webhook_miss_count = 0
        self._event_track = None
        self.webhook_active = False
        self._speaker_uri = None
        self._track_is_new = True

        self.type = ""
        self.raw_trackname = ""
        self.trackname = ""
        self.artist = ""
        self.album = ""
        self.station = ""
        self.station_logo = ""
        self.duration = 0
        self.image_uri = ""
        self.status = ""

        self.volume = 0
        self.repeat = ""
        self.shuffle = ""
        self.crossfade = ""

    @property
    def last_update(self):
        if self.last_webhook > self.last_poll:
            return self.last_webhook
        return self.last_poll

    def set_room(self, room):
        """Change the actively monitored room."""
        room = checked_room(room)
        if room == self.room:
            return
        self.room = room
        self._speaker_uri = None
        self.webhook_active = False
        self.last_poll = self.last_webhook = self.retry_at = self.failures = 0
        _LOGGER.info("Monitoring room: %s", room)

    def get_speaker_uri(self, json_data):
        """Return the speaker's URL based on the state JSON."""
        if self._speaker_uri:
            return self._speaker_uri

        next_track_art = (json_data.get("nextTrack") or {}).get("absoluteAlbumArtUri") or ""
        match = re.search(r"(^https?:\/\/.*:1400)\/getaa\?.*", next_track_art)
        if match:
            self._speaker_uri = match.group(1)
            _LOGGER.debug("URL for %s found: %s", self.room, self._speaker_uri)
            return self._speaker_uri

    def is_playing(self):
        """Return True if actively playing."""
        return self.status == "PLAYING"

    def is_track_new(self):
        """Return True if the track has changed since last update."""
        is_new = self._track_is_new
        self._track_is_new = False
        return is_new

    def set_track_info(self, payload):

        """Update attributes from the JSON payload. Returns new track_id or None."""
        self.raw_trackname = payload['currentTrack'].get('title', "")
        self.artist = payload['currentTrack'].get('artist', "")
        self.album = payload['currentTrack'].get('album', "")
        self.station = payload['currentTrack'].get('stationName', "")
        self.uri = payload['currentTrack'].get('uri', "")

        self.station_logo = ""
        if self.type == "radio" and not self.station.strip() and self.stations is not None:
            # Streams started by Home Assistant carry no station name.
            found = self.stations.current(self.uri)
            if found:
                self.station = found["name"]
                self.station_logo = found["logo"]
                # Same layout as a Sonos favorite, including "artist - title" splitting.
                self.artist = self.artist or self.station

        if self.type == "radio" and self.station.strip():
            if _RADIO_STATUS.fullmatch(self.raw_trackname.strip()) or is_stream_file(self.raw_trackname, self.uri):
                self.raw_trackname = ""
            if _RADIO_STATUS.fullmatch(self.artist.strip()):
                self.artist = ""
            if _RADIO_STATUS.fullmatch(self.album.strip()):
                self.album = ""

        self.volume = payload.get('volume', "")
        self.repeat = payload['playMode'].get('repeat', "")
        self.shuffle = payload['playMode'].get('shuffle', "")
        self.crossfade = payload['playMode'].get('crossfade', "")

        if sonos_settings.artist_and_album_newlook :
           if self.raw_trackname.startswith("x-sonosapi-") :
              self.raw_trackname = self.station

           if self.artist == self.station and self.type == "radio" :
              if self.raw_trackname.count("~") : c = "~"
              elif self.raw_trackname.count("˗") : c = "˗"
              elif self.raw_trackname.count("*") : c = "*"
              elif self.raw_trackname.count("|") : c = "|"
              elif self.raw_trackname.count(" - ") : c = " - "
              elif self.raw_trackname.count(" / ") : c = " / "
              else : c = ""

              if c :
                 oldstr=self.raw_trackname.casefold()
                 splitstr = oldstr.split(c)
                 SplitStr = self.raw_trackname.split(c)
                 if self.raw_trackname.startswith("TYPE=SNG|") :
                    if self.raw_trackname == "TYPE=SNG|TITLE |ARTIST |ALBUM" :
                        self.raw_trackname = self.station
                        self.artist = ""
                    else : 
                        self.artist = SplitStr[2][7:]
                        self.raw_trackname = SplitStr[1][6:]
                        self.album = SplitStr[3][6:]
                    if c == "~" :
                        self.album = ' '.join(word[0].upper() + word[1:] for word in splitstr[2].split())                     
                 elif self.raw_trackname.startswith("BR P|TYPE=SNG|") :
                    if self.raw_trackname == "BR P|TYPE=SNG|TITLE |ARTIST |ALBUM" :
                        if "bbc_radio" in self.uri :
                            self.raw_trackname = "BBC " + self.station
                        else :
                            self.raw_trackname = self.station
                        self.artist = ""
                    else : 
                        self.artist = SplitStr[3][7:]
                        self.raw_trackname = SplitStr[2][6:]
                    if c == "~" :
                        self.album = ' '.join(word[0].upper() + word[1:] for word in splitstr[2].split())
                    else :
                        self.album = ""
                 else :
                    self.artist = ' '.join(word[0].upper() + word[1:] for word in splitstr[0].split())
                    self.raw_trackname = ' '.join(word[0].upper() + word[1:] for word in splitstr[1].split())
                    if c == "~" :
                        self.album = ' '.join(word[0].upper() + word[1:] for word in splitstr[2].split())
                    else :
                        self.album = ""

        # Abort update if all data is empty
        if not any([self.album, self.artist, self.duration, self.station, self.raw_trackname]):
            _LOGGER.debug("No data returned by the API, skipping update")
            return None

        if self.type == "radio" and not self.station:
            # if not then try to look it up (usually because its played from Alexa)
            self.station = find_unknown_radio_station_name(self.raw_trackname)

        # Clear uninteresting tracknames
        if self.raw_trackname.startswith("x-sonosapi-") or self.raw_trackname.endswith(".m3u8") or self.raw_trackname.endswith(".mp3") or (
                self.type == "radio" and is_stream_file(self.raw_trackname, self.uri)):
            self.trackname = ""
        else:
            self.trackname = self.raw_trackname


        track_id = self.artist
        if self.trackname:
            track_id += f" - {self.trackname}"
        if self.album:
            track_id += f" ({self.album})"
        if self.duration:
            track_id += f" - {timedelta(seconds=self.duration)}"
        if self.station:
            track_id += f" [{self.station}]"

        return track_id

    async def refresh(self, payload=None):
        """Refresh the Sonos media data with provided payload or a new get request."""
        polling = payload is None
        webhook_before = self.last_webhook
        room = self.room
        try:
            if polling:
                self.poll_count += 1
                self.last_poll = time.monotonic()
                base = f"http://{self.api_host}:{self.api_port}"
                url = f"{base}/{quote(room, safe='')}/state"
                async with self.session.get(url, timeout=ClientTimeout(total=4), allow_redirects=False) as response:
                    response.raise_for_status()
                    payload = await response.json()
                if webhook_before != self.last_webhook or room != self.room:
                    return False
            obj = normalize_state(payload)
        except (ClientError, asyncio.TimeoutError, ValueError) as err:
            if not polling or webhook_before != self.last_webhook or room != self.room:
                return False
            self.webhook_active = False
            self.status = "API error"
            self.failures += 1
            delay = 2 ** min(self.failures - 1, 3)
            self.retry_at = time.monotonic() + delay
            if self.failures <= 4 or self.failures % 30 == 0:
                _LOGGER.warning("Sonos API unavailable (%s), retry in %ds", type(err).__name__, delay)
            return False

        if polling and self.webhook_active:
            # Silence is expected during long tracks and pauses. Compare only
            # playback identity, not elapsed time, volume, queue or artwork URLs.
            missed = self.status != obj["playbackState"]
            if not missed and self.status == "PLAYING":
                missed = self._event_track != track_identity(obj)
            if missed:
                self.webhook_active = False
                self.webhook_miss_count += 1
                _LOGGER.warning("Playback change detected by control poll, resuming fast polling")
        if self.failures:
            _LOGGER.info("Sonos state available after %d failed polls", self.failures)
            self.failures = 0
            self.retry_at = 0
        if not polling:
            if not self.webhook_active:
                _LOGGER.info("Switching to webhook updates")
            self.webhook_count += 1
            self.last_webhook = time.monotonic()
            self._event_track = track_identity(obj)
            self.webhook_active = True
        self.status = obj["playbackState"]
        self.next_image_uri = None

        # Don't bother processing the payload unless media is actively playing
        if self.status != "PLAYING":
            return True

        self.type = obj['currentTrack']['type']
        if self.type == "track":
            self.next_image_uri = obj["nextTrack"].get("absoluteAlbumArtUri")
        self.duration = obj['currentTrack']['duration']

        if self.type == "line_in":
            uri = obj['currentTrack']['uri']
            if uri.startswith('x-sonos-htastream:'):
                self.type = track_id = "TV"
            else:
                track_id = "Line-In"
            self.image_uri = None
            self.trackname = track_id
            self.artist = ""
            self.album = ""
            self.station = ""
        else:
            track_id = self.set_track_info(obj)

            if not track_id:
                return True

            album_art_uri = obj['currentTrack'].get('albumArtUri', "")
            speaker_uri = self.get_speaker_uri(obj)
            if album_art_uri.startswith('http'):
                self.image_uri = album_art_uri
            elif speaker_uri and album_art_uri:
                self.image_uri = f"{speaker_uri}{album_art_uri}"
            else:
                self.image_uri = obj['currentTrack'].get('absoluteAlbumArtUri', "")

        if track_id != self.previous_track:
            _LOGGER.info("New track: %s", track_id)
        elif self.image_uri != self.previous_image_uri:
            _LOGGER.debug("Updated image URI: %s", self.image_uri)
        else:
            return True

        self.previous_image_uri = self.image_uri
        self.previous_track = track_id
        self._track_is_new = True
        return True

    @property
    def poll_interval(self):
        if self.failures:
            return None  # retry_at controls error recovery
        if not self.webhook_active:
            return 1
        if self.status in ("STOPPED", "PAUSED_PLAYBACK"):
            return IDLE_CHECK_SECONDS
        return PLAYING_CHECK_SECONDS

    def poll_due(self):
        now = time.monotonic()
        if self.failures:
            return now >= self.retry_at
        return not self.last_update or now - self.last_update >= self.poll_interval


def track_identity(state):
    if state["playbackState"] == "PLAYING":
        track = state["currentTrack"]
        return tuple(track.get(key) for key in ("type", "uri", "stationName", "title", "artist", "album"))
    return None


def normalize_state(data):
    """Validate before replacing the current display state."""
    if not isinstance(data, dict) or not isinstance(data.get("playbackState"), str) or not data["playbackState"]:
        raise ValueError("Missing playback state")
    if data["playbackState"] != "PLAYING":
        return data
    track = data.get("currentTrack")
    if not isinstance(track, dict) or not isinstance(track.get("type"), str) or not track["type"]:
        raise ValueError("Missing track type")
    track = track.copy()
    for key in ("title", "artist", "album", "stationName", "uri", "albumArtUri", "absoluteAlbumArtUri"):
        if track.get(key) is None:
            track[key] = ""
        if not isinstance(track[key], str):
            raise ValueError("Invalid track text")
    track["duration"] = track.get("duration") or 0
    if not isinstance(track["duration"], (int, float)) or not 0 <= track["duration"] < 1_000_000_000 * 86400:
        raise ValueError("Invalid duration")
    mode = data.get("playMode") or {}
    following = data.get("nextTrack") or {}
    if not isinstance(mode, dict) or not isinstance(following, dict):
        raise ValueError("Invalid playback metadata")
    if not isinstance(following.get("absoluteAlbumArtUri") or "", str):
        raise ValueError("Invalid artwork link")
    return dict(data, currentTrack=track, playMode=mode, nextTrack=following)


def find_unknown_radio_station_name(filename):
    # BBC streams started via alexa don't return their real name, which is annoying... but fixable:
    # if you find other stations which are not shown then you can add them below. Please put up on github will a pull request if you do
    if filename == "bbc_radio_two.m3u8": return "BBC Radio 2"
    if filename == "bbc_6music.m3u8": return "BBC Radio 6 Music"
    if filename == "bbc_radio_hereford_worcester.m3u8": return "BBC Hereford & Worcester"
    if filename == "bbc_radio_one.m3u8": return "BBC Radio 1"
    if filename == "bbc_1xtra.m3u8": return "BBC Radio 1Xtra"
    if filename == "bbc_radio_two.m3u8": return "BBC Radio 2"
    if filename == "bbc_radio_three.m3u8": return "BBC Radio 3"
    if filename == "bbc_radio_fourfm.m3u8": return "BBC Radio 4"
    if filename == "bbc_radio_five_live.m3u8": return "BBC Radio 5 Live"
    if filename == "bbc_radio_five_live_sports_extra.m3u8": return "BBC Radio 5 Live Sports Extra"
    if filename == "bbc_world_service.m3u8": return "BBC World Service"

    # if not found:
    return "Radio"
