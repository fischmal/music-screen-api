"""Use the HyperPixel kernel driver, or BCM 19 on legacy installations."""
import logging
from pathlib import Path

_LOGGER = logging.getLogger(__name__)
BACKLIGHT_PIN = 19
BACKLIGHT_DIR = Path("/sys/class/backlight/backlight")


class Backlight:
    def __init__(self, initial_value=False):
        self.power = None
        self.gpio = None
        self.brightness = BACKLIGHT_DIR / "brightness"
        if BACKLIGHT_DIR.exists():
            # Never take over the kernel driver's GPIO on a permission error.
            self.level = int((BACKLIGHT_DIR / "max_brightness").read_text())
            if self.level < 1:
                raise ValueError("Invalid HyperPixel max_brightness")
            _LOGGER.info("Backlight: sysfs (%s)", self.brightness)
        else:
            try:
                import RPi.GPIO as GPIO
                GPIO.setmode(GPIO.BCM)
                GPIO.setup(BACKLIGHT_PIN, GPIO.OUT)
            except (ImportError, RuntimeError, OSError):
                _LOGGER.warning("No backlight control available", exc_info=True)
                return
            self.gpio = GPIO
            _LOGGER.info("Backlight: legacy GPIO %d", BACKLIGHT_PIN)
        self.set_power(initial_value)

    def set_power(self, new_state):
        if self.power == new_state:
            return
        if self.gpio is not None:
            self.gpio.output(BACKLIGHT_PIN, new_state)
        elif hasattr(self, "level"):
            self.brightness.write_text(f"{self.level if new_state else 0}\n")
        else:
            return
        self.power = new_state
        _LOGGER.debug("Backlight power: %s", new_state)

    def cleanup(self, wake=True):
        """Leave the desktop visible after a service stop."""
        try:
            if wake:
                self.set_power(True)
        finally:
            if self.gpio is not None:
                self.gpio.cleanup(BACKLIGHT_PIN)
