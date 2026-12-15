"""Measure label layout independently of GPIO and user configuration."""
import os
import sys
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from text_layout import fit_text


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
                self.assertEqual(bool(detail.winfo_ismapped()), title != "egoFM")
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
