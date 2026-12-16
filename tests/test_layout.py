"""Measure label layout independently of GPIO and user configuration."""
import os
import sys
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from text_layout import fit_details, fit_text


class Font:
    def configure(self, size):
        self.pixels = -size

    def measure(self, text):
        return sum(1 if c == 'W' else 0.25 if c == 'i' else 0.5 for c in text) * self.pixels


class LayoutTests(unittest.TestCase):
    def fit(self, text, width=680):
        self.font = Font()
        result = fit_text(text, self.font, width, (32, 30, 28, 26, 24))
        self.assertLessEqual(len(result.splitlines()), 2)
        for line in result.splitlines():
            self.assertLessEqual(self.font.measure(line), width)
        return result

    def test_short(self):
        self.assertEqual(self.fit("K.I.Z • Rap über Hass"), "K.I.Z • Rap über Hass")
        self.assertEqual(self.font.pixels, 32)

    def test_font_width(self):
        self.fit("i" * 24)
        self.assertEqual(self.font.pixels, 32)
        self.fit("W" * 24)
        self.assertEqual(self.font.pixels, 28)

    def test_album_boundary(self):
        self.assertEqual(self.fit("Florence + The Machine • How Big, How Blue, How Beautiful"),
                         "Florence + The Machine\nHow Big, How Blue, How Beautiful")

    def test_guest_stays_together(self):
        for marker in ("feat.", "ft.", "FEAT", "featuring"):
            line = self.fit("A Long Artist Name " + marker + " Guest Artist", 300)
            self.assertIn("\n" + marker + " Guest", line)

    def test_whitespace_and_empty(self):
        self.assertEqual(self.fit("  Son\tLux\n  "), "Son Lux")
        self.assertEqual(self.fit(None), "")

    def test_long_album_preserves_artist(self):
        self.assertTrue(self.fit("BHZ • " + "Long " * 90).startswith("BHZ\n"))
        self.assertTrue(self.fit("W" * 4096).endswith("…"))


    def test_inline_keeps_duplicate_album(self):
        artist, album = Font(), Font()
        self.assertEqual(fit_details("Justice", "Flower In A Hurricane", artist, album, 680),
                         ("Justice", " • Flower In A Hurricane", True))
        self.assertEqual((artist.pixels, album.pixels), (32, 28))

    def test_album_moves_before_artist_shrinks(self):
        artist, album = Font(), Font()
        name = "Tyler, The Creator"
        record = "CALL ME IF YOU GET LOST"
        self.assertEqual(fit_details(name, record, artist, album, 500), (name, record, False))
        self.assertEqual(artist.pixels, 32)

    def test_guest_and_long_album(self):
        artist, album = Font(), Font()
        name, record, inline = fit_details("A Long Artist Name feat. Guest Artist",
                                           "W" * 500, artist, album, 300)
        self.assertFalse(inline)
        self.assertIn("\nfeat. Guest", name)
        self.assertTrue(record.endswith("…"))
        self.assertLessEqual(album.measure(record), 300)

    def test_album_only(self):
        self.assertEqual(fit_details(None, " Live ", Font(), Font(), 680), ("", "Live", False))


@unittest.skipUnless(os.getenv("SONOS_TEST_TK") == "1", "requires virtual X server")
class TkLayoutTests(unittest.TestCase):
    def test_display(self):
        from PIL import Image
        with patch.dict(sys.modules, {"sonos_settings": SimpleNamespace()}):
            import display_controller as dc
        with patch.object(dc, "Backlight"):
            display = dc.DisplayController(None, True, True, None, True, False, False, "Consolas")
        self.addCleanup(display.root.destroy)
        image = Image.new("RGB", (600, 600))
        for overlay in (True, False):
            display.overlay_text = overlay
            for title, artist, album in [
                ("2 Nicos", "K.I.Z", "Rap über Hass"),
                ("Only God Knows", "Young Fathers", "Only God Knows"),
                ("egoFM", "egoFM", None),
                ("Back in Love", "Suki Waterhouse", None),
                ("Very long title " * 8, "An artist feat. Another Artist", "Live " * 12),
                ("W" * 120, "BHZ", "W" * 200),
            ]:
                display.update(None, image, SimpleNamespace(
                    trackname=title, artist=artist, album=album, station="egoFM"))
                display.root.update()
                track, detail = display.label_track, display.label_detail
                self.assertEqual(display.root.winfo_width(), 720)
                self.assertEqual(display.root.title(), "Sonos Music Screen")
                self.assertEqual(str(display.root.cget("cursor")), "none")
                self.assertEqual(bool(detail.winfo_ismapped()), title != "egoFM")
                lowest = detail if detail.winfo_ismapped() else track
                self.assertEqual(lowest.winfo_y() + lowest.winfo_height(), 710)
                self.assertEqual(bool(display.label_album.winfo_ismapped()), bool(album))
                if title == "Only God Knows":
                    self.assertIn(title, display.label_album.cget("text"))
                if detail.winfo_ismapped():
                    self.assertLessEqual(track.winfo_y() + track.winfo_height(), detail.winfo_y())
                for label in (track, detail):
                    if label.winfo_ismapped():
                        self.assertLessEqual(label.winfo_reqwidth(), 720)
                        self.assertLessEqual(label.winfo_y() + label.winfo_reqheight(), 720)
                if overlay:
                    self.assertIs(display.thumb_image, display.album_image)
                else:
                    self.assertLessEqual(display.THUMB_H, track.winfo_y())
