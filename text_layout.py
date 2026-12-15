"""Fit Sonos metadata using the actual display font, including Tk substitutions."""
import re

GUEST = re.compile(r"^(?:feat\.?|ft\.?|featuring)$", re.IGNORECASE)


def _shorten(text, fits):
    if fits(text):
        return text
    lo, hi = 0, len(text)
    while hi - lo > 1:
        mid = (lo + hi) // 2
        if fits(text[:mid] + "…"):
            lo = mid
        else:
            hi = mid
    prefix = text[:lo].rstrip(" •")
    if prefix and GUEST.fullmatch(prefix.split()[-1]):
        prefix = prefix.rpartition(" ")[0]
    return prefix + "…"


def fit_text(text, font, width, sizes):
    """Set a pixel-sized Tk font and return at most two explicitly wrapped lines."""
    text = " ".join((text or "").split())
    if not text:
        return ""
    # Bound work for malformed metadata and keep large unbroken strings safe.
    if len(text) > 512:
        text = text[:511] + "…"
    words = text.split()

    def fits(value):
        return font.measure(value) <= width

    for size in sizes:
        font.configure(size=-size)
        if fits(text):
            return text
        # Prefer one compact line if the next size is just a little smaller.
        if size == sizes[0] and len(sizes) > 1:
            continue
        artist, separator, album = text.partition(" • ")
        if separator and fits(artist) and fits(album):
            return artist + "\n" + album

        options = []
        for i in range(1, len(words)):
            if GUEST.fullmatch(words[i-1]) or words[i-1] == "•" or words[i] == "•":
                continue
            left = " ".join(words[:i])
            a = font.measure(left)
            if a > width:
                break
            right = " ".join(words[i:])
            b = font.measure(right)
            if b <= width:
                options.append((not GUEST.fullmatch(words[i]), abs(a-b), left, right))
        if options:
            _, _, left, right = min(options)
            return left + "\n" + right

    # Preserve the performer before spending remaining space on the album.
    if separator and fits(artist):
        return artist + "\n" + _shorten(album, fits)
    content = artist if separator else text
    words = content.split()
    split = 0
    for i in range(1, len(words)):
        if not fits(" ".join(words[:i])):
            break
        if not GUEST.fullmatch(words[i-1]):
            split = i
    if split:
        return " ".join(words[:split]) + "\n" + _shorten(" ".join(words[split:]), fits)
    return _shorten(content, fits)


def fit_details(artist, album, artist_font, album_font, width):
    """Keep the artist large. Return artist, album and whether to share a row."""
    artist = fit_text(artist, artist_font, width, (32, 30, 28, 26, 24))
    album = " ".join((album or "").split())
    if not album:
        return artist, "", False
    if len(album) > 512:
        album = album[:511] + "…"
    album_font.configure(size=-28)
    if not artist:
        return "", fit_text(album, album_font, width, (28, 26, 24)), False
    if "\n" not in artist and artist_font.measure(artist) + album_font.measure(" • " + album) <= width:
        return artist, " • " + album, True
    for size in (28, 26, 24):
        album_font.configure(size=-size)
        if album_font.measure(album) <= width:
            return artist, album, False
    return artist, _shorten(album, lambda value: album_font.measure(value) <= width), False
