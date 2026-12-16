"""Implementation of the DisplayController class."""
import logging
import performance as perf
import os
import sys
import tkinter as tk
from tkinter import Y, font as tkFont

from PIL import ImageTk

from hyperpixel_backlight import Backlight
from text_layout import fit_details, fit_text

_LOGGER = logging.getLogger(__name__)

try:
    import sonos_settings
except ImportError:
    _LOGGER.error("ERROR: Config file not found. Copy 'sonos_settings.py.example' to 'sonos_settings.py' before you edit. You can do this with the command: cp sonos_settings.py.example sonos_settings.py")
    sys.exit(1)

class SonosDisplaySetupError(Exception):
    """Error connecting to Sonos display."""

class DisplayController:  # pylint: disable=too-many-instance-attributes
    """Controller to handle the display hardware and GUI interface."""

    def __init__(self, loop, show_details, show_artist_and_album, show_details_timeout, overlay_text, show_play_state, show_spotify_code, use_font_family):
        """Initialize the display controller."""

        self.SCREEN_W = 720
        self.SCREEN_H = 720
        self.THUMB_W = 0
        self.THUMB_H = 0

        self.loop = loop
        self.show_details = show_details
        self.show_artist_and_album = show_artist_and_album
        self.show_details_timeout = show_details_timeout
        self.overlay_text = overlay_text
        self.show_play_state = show_play_state
        self.show_spotify_code = show_spotify_code
        self.use_font_family = use_font_family

        self.album_image = None
        self.thumb_image = None
        self.code_image = None
        self.label_track = None
        self.label_detail = None
        self.label_play_state = None
        self.label_spotify_code = None
        self.label_spotify_code_detail = None
        self.track_font = None
        self.detail_font = None
        self.timeout_future = None
        self.is_showing = False

        try:
            self.root = tk.Tk()
        except tk.TclError:
            self.root = None

        if not self.root:
            os.environ["DISPLAY"] = ":0"
            try:
                self.root = tk.Tk()
            except tk.TclError as error:
                raise SonosDisplaySetupError(str(error)) from error

        self.root.title("Sonos Music Screen")
        self.root.geometry(f"{self.SCREEN_W}x{self.SCREEN_H}")
        # Hide the mouse cursor
        self.root.config(cursor="none")

        self.album_frame = tk.Frame(
            self.root, bg="black", width=self.SCREEN_W, height=self.SCREEN_H
        )
        self.album_frame.grid(row=0, column=0, sticky="news")

        self.detail_frame = tk.Frame(
            self.root, bg="black", width=self.SCREEN_W, height=self.SCREEN_H
        )
        self.detail_frame.grid(row=0, column=0, sticky="news")

        self.curtain_frame = tk.Frame(
            self.root, bg="black", width=self.SCREEN_W, height=self.SCREEN_H
        )
        self.curtain_frame.grid(row=0, column=0, sticky="news")

        self.track_name = tk.StringVar()
        self.play_state_text = tk.StringVar()

        self.track_font = tkFont.Font(family=self.use_font_family, size=-38)
        self.detail_font = tkFont.Font(family=self.use_font_family, size=-32)
        self.play_state_font = tkFont.Font(family=self.use_font_family, size=14)

        self.label_albumart = tk.Label(
            self.album_frame,
            image=None,
            borderwidth=0,
            highlightthickness=0,
            fg="white",
            bg="black",
        )
        self.label_albumart.place(relx=0.5, rely=0.5, anchor=tk.CENTER)

        self.label_albumart_detail = tk.Label(
            self.detail_frame,
            image=None,
            borderwidth=0,
            highlightthickness=0,
            fg="white",
            bg="black",
        )
        self.label_track = tk.Label(
            self.detail_frame,
            textvariable=self.track_name,
            fg="white",
            bg="black",
            wraplength=0,
            justify="center",
        )
        self.album_font = tkFont.Font(family=self.use_font_family, size=-28)
        self.label_detail = tk.Frame(self.detail_frame, bg="black")
        style = dict(bg="black", borderwidth=0, padx=0, pady=0, highlightthickness=0)
        self.label_artist = tk.Label(self.label_detail, font=self.detail_font, fg="white", **style)
        self.label_album = tk.Label(self.label_detail, font=self.album_font, fg="#d0d0d0", **style)
        self.label_play_state = tk.Label(
            self.detail_frame,
            textvariable=self.play_state_text,
            fg="white",
            bg="black",
            wraplength=700,
            justify="center",
        )
        self.label_spotify_code = tk.Label(
            self.album_frame,
            image=None,
            borderwidth=0,
            highlightthickness=0,
            fg="white",
            bg="#368A7D",
        )
        self.label_spotify_code.pack(side=tk.RIGHT, padx=10, pady=2, anchor=tk.NW)
        
        self.label_spotify_code_detail = tk.Label(
            self.detail_frame,
            image=None,
            borderwidth=0,
            highlightthickness=0,
            fg="white",
            bg="#368A7D",
        )
        self.label_spotify_code_detail.pack(side=tk.RIGHT, padx=10, pady=2, anchor=tk.NW)

        self.album_frame.grid_propagate(False)
        self.detail_frame.grid_propagate(False)

        self.root.attributes("-fullscreen", True)
        self.root.update()
        self.backlight = Backlight()

    def show_album(self, show_details=None, detail_timeout=None):
        """Show album with optional detail display and timeout."""
        def handle_timeout():
            self.timeout_future = None
            self.show_album(show_details=False)

        if show_details is None and detail_timeout is None:
            self.curtain_frame.lower()
        elif show_details:
            self.detail_frame.lift()
            if detail_timeout:
                if self.timeout_future:
                    self.timeout_future.cancel()
                self.timeout_future = self.loop.call_later(detail_timeout, handle_timeout)
        else:
            self.album_frame.lift()

        self.is_showing = True
        self.root.attributes("-fullscreen", True)
        self.root.update()
        self.backlight.set_power(True)

    def hide_album(self):
        """Hide album if showing."""
        if self.timeout_future:
            self.timeout_future.cancel()
            self.timeout_future = None
            self.album_frame.lift()

        self.is_showing = False
        self.backlight.set_power(False)
        self.curtain_frame.lift()
        self.root.attributes("-fullscreen", True)
        self.root.update()
        self.label_spotify_code.destroy()
        self.label_spotify_code_detail.destroy()

    def update(self, code_image, image, sonos_data):
        """Update displayed image and text."""

        def resize_image(image, length):
            """Resizes the image, assumes square image."""
            try:
                resample_mode = ImageTk.Image.Resampling.LANCZOS
            except AttributeError:
                resample_mode = ImageTk.Image.ANTIALIAS

            with perf.stage("resize_ms"):
                image = image.resize((length, length), resample_mode)
            return ImageTk.PhotoImage(image)

        if code_image != None:
            code_image = ImageTk.PhotoImage(code_image)
        self.code_image = code_image

        display_trackname = sonos_data.trackname or sonos_data.station

        artist = album = None
        play_state_text = ""
        if self.show_artist_and_album:
            album = sonos_data.album
            if sonos_data.artist != display_trackname:
                artist = sonos_data.artist

        if self.show_play_state:
            play_state_volume = sonos_data.volume or None
            play_state_shuffle = sonos_data.shuffle or None
            play_state_repeat = sonos_data.repeat or None
            play_state_crossfade = sonos_data.crossfade or None

            play_state_volume_text = "Volume: " + str(play_state_volume)

            play_state_shuffle_text = "Shuffle: " + str(play_state_shuffle).capitalize()

            play_state_repeat_text = "Repeat: " + str(play_state_repeat).capitalize()

            play_state_crossfade_text = "Crossfade: " + str(play_state_crossfade).capitalize()

            play_state_text = " • ".join(filter(None, [play_state_volume_text, play_state_shuffle_text, play_state_repeat_text, play_state_crossfade_text]))

        width = self.SCREEN_W - 40
        artist, album, inline = fit_details(artist, album, self.detail_font, self.album_font, width)
        has_details = bool(artist or album)
        display_trackname = fit_text(
            display_trackname, self.track_font, width,
            (38, 36, 34, 32, 30) if has_details else (50, 44, 38, 34, 30)
        )
        self.label_track.configure(font=self.track_font)
        self.track_name.set(display_trackname)
        self.label_track.pack_forget()
        self.label_detail.pack_forget()
        # Measure children directly. Tk propagates frame sizes only when idle.
        heights = []
        for label, value in ((self.label_artist, artist), (self.label_album, album)):
            label.pack_forget()
            label.configure(text=value)
            if value:
                label.pack(side=tk.LEFT if inline else tk.TOP)
                heights.append(label.winfo_reqheight())
        bottom = 10
        text_height = self.label_track.winfo_reqheight() + 2 + bottom
        if has_details:
            self.label_detail.pack(side=tk.BOTTOM, padx=4, pady=(2, bottom))
            text_height += (max(heights) if inline else sum(heights)) + 4
        self.label_track.pack(side=tk.BOTTOM, padx=4, pady=(2, 2 if has_details else bottom))

        # Store the images as attributes to preserve scope for Tk
        self.album_image = resize_image(image, self.SCREEN_W)
        if self.overlay_text:
            self.thumb_image = self.album_image
            self.label_albumart_detail.place(relx=0.5, rely=0.5, anchor=tk.CENTER)
        else:
            self.root.update_idletasks()
            self.THUMB_W = self.THUMB_H = max(1, self.SCREEN_H - text_height - 8)
            self.thumb_image = resize_image(image, self.THUMB_W)
            self.label_albumart_detail.place(relx=0.5, y=self.THUMB_H / 2, anchor=tk.CENTER)

        if not self.show_play_state:
            self.label_play_state.destroy()
        else:
            if self.label_play_state.winfo_exists() == 0:
                self.label_play_state = tk.Label(
                    self.detail_frame,
                    textvariable=self.play_state_text,
                    font=self.play_state_font,
                    fg="white",
                    bg="black",
                    wraplength=700,
                    justify="center",
                )
            self.label_play_state.pack(side=tk.TOP, padx=4, pady=2)
            self.label_play_state.configure(font=self.play_state_font)

        if not self.show_spotify_code or code_image == None  or not has_details:
            self.label_spotify_code.destroy()
            self.label_spotify_code_detail.destroy()
        else:
            if self.label_spotify_code.winfo_exists() == 0:
                self.label_spotify_code = tk.Label(
                    self.album_frame,
                    image=None,
                    borderwidth=0,
                    highlightthickness=0,
                    fg="white",
                    bg="#368A7D",
                )
                self.label_spotify_code.pack(side=tk.RIGHT, padx=10, pady=2, anchor=tk.NE)
            if code_image != None:
                self.label_spotify_code.configure(image=code_image)

            if self.label_spotify_code_detail.winfo_exists() == 0:
                self.label_spotify_code_detail = tk.Label(
                    self.detail_frame,
                    image=None,
                    borderwidth=0,
                    highlightthickness=0,
                    fg="white",
                    bg="#368A7D",
                )
                self.label_spotify_code_detail.pack(side=tk.RIGHT, padx=10, pady=2, anchor=tk.NE)
            if code_image != None:
                self.label_spotify_code_detail.configure(image=code_image) 

        self.label_albumart.configure(image=self.album_image)
        self.label_albumart_detail.configure(image=self.thumb_image)
        self.play_state_text.set(play_state_text)
        
        self.root.update_idletasks()
        self.show_album(self.show_details, self.show_details_timeout)

    def cleanup(self, wake=True):
        """Run cleanup actions."""
        self.backlight.cleanup(wake=wake)
        