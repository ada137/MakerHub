"""Decode only single-frame local gallery formats. Never re-encode originals."""

import struct
import warnings
from io import BytesIO

from PIL import Image, ImageOps

from makerhub.domain.catalog import CatalogError

MAX_BYTES = 50 * 1024 * 1024
MAX_PIXELS = 40_000_000
THUMB = 512
_INVALID = (OSError, ValueError, SyntaxError, EOFError, IndexError, OverflowError, TypeError,
            struct.error, Image.DecompressionBombError, Image.DecompressionBombWarning)


def thumbnail(raw: bytes) -> bytes:
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            with Image.open(BytesIO(raw), formats=("JPEG", "PNG", "WEBP")) as source:
                if source.width * source.height > MAX_PIXELS:
                    raise CatalogError("Over 40 megapixels")
                if getattr(source, "n_frames", 1) != 1:
                    raise CatalogError("Choose a single-frame image")
                source.verify()
            with Image.open(BytesIO(raw), formats=("JPEG", "PNG", "WEBP")) as source:
                source.thumbnail((THUMB, THUMB), Image.Resampling.LANCZOS)
                image = ImageOps.exif_transpose(source).convert("RGBA")
                image.info.clear()
                result = BytesIO()
                image.save(result, "PNG")
                return result.getvalue()
    except _INVALID as exc:
        raise CatalogError("Invalid image. Use a single-frame JPEG, PNG or WebP.") from exc


def valid_cache(raw: bytes) -> bool:
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            with Image.open(BytesIO(raw), formats=("PNG",)) as image:
                if max(image.size) > THUMB or image.n_frames != 1:
                    return False
                image.load()
                return True
    except _INVALID:
        return False
