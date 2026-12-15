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
