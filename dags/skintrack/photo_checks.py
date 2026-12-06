"""Free checks on a photo before we pay for an AI call.

A photo that is too dark, too blurry or too small gives a useless analysis,
so we catch it here with plain Python (Pillow) instead of with a paid API call.
"""

import io
from dataclasses import dataclass, field

from PIL import Image, ImageFilter, ImageOps, ImageStat

try:  # iPhone photos are often HEIC; this adds support if pillow-heif is installed
    from pillow_heif import register_heif_opener

    register_heif_opener()
except ImportError:
    pass

MAX_SIDE = 1568      # longest side we send to the AI; bigger costs more but adds little
MIN_SIDE = 400       # smaller than this is too low-resolution to judge pores and spots
MIN_BRIGHTNESS = 60  # average brightness, 0 (black) to 255 (white)
MAX_BRIGHTNESS = 225
MIN_SHARPNESS = 6.0  # spread of edge strength; low means blurry. Tune on your own photos.


@dataclass
class PhotoCheck:
    ok: bool
    problems: list[str] = field(default_factory=list)
    width: int = 0
    height: int = 0
    brightness: float = 0.0
    sharpness: float = 0.0


def load_and_prepare(path: str) -> tuple[bytes, PhotoCheck]:
    """Open a photo, check it, and return it as a resized JPEG ready for the AI."""
    img = Image.open(path)
    img = ImageOps.exif_transpose(img)  # phones store rotation separately; apply it
    img = img.convert("RGB")

    check = PhotoCheck(ok=True, width=img.width, height=img.height)

    if min(img.size) < MIN_SIDE:
        check.problems.append(f"too small ({img.width}x{img.height}), take it closer or at full resolution")

    # Shrink large photos: fewer pixels = fewer tokens = cheaper, same useful detail.
    img.thumbnail((MAX_SIDE, MAX_SIDE))

    gray = img.convert("L")
    check.brightness = round(ImageStat.Stat(gray).mean[0], 1)
    if check.brightness < MIN_BRIGHTNESS:
        check.problems.append(f"too dark (brightness {check.brightness}), use daylight facing a window")
    elif check.brightness > MAX_BRIGHTNESS:
        check.problems.append(f"too bright or washed out (brightness {check.brightness})")

    # Sharp photos have strong, varied edges; blurry ones don't.
    edges = gray.filter(ImageFilter.FIND_EDGES)
    check.sharpness = round(ImageStat.Stat(edges).stddev[0], 1)
    if check.sharpness < MIN_SHARPNESS:
        check.problems.append(f"looks blurry (sharpness {check.sharpness}), hold still and tap to focus")

    check.ok = not check.problems

    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=90)
    return buf.getvalue(), check


def taken_on(path: str):
    """The date the photo was taken (from the camera's EXIF data), or None if unknown."""
    from datetime import datetime

    try:
        exif = Image.open(path).getexif()
        raw = exif.get_ifd(0x8769).get(36867) or exif.get(306)  # DateTimeOriginal, or DateTime
        return datetime.strptime(raw, "%Y:%m:%d %H:%M:%S").date() if raw else None
    except Exception:
        return None
