import io
import math

import cv2
import numpy as np
from PIL import Image, ImageOps, UnidentifiedImageError

from .errors import FileTooLargeError, UnreadableImageError, UnsupportedFileError

Image.MAX_IMAGE_PIXELS = 50_000_000

ALLOWED_EXTENSIONS = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg"}
_MAGIC = {b"\x89PNG\r\n\x1a\n": "image/png", b"\xff\xd8\xff": "image/jpeg"}
_MIN_SIDE = 400
_TARGET_MIN_WIDTH = 1600
_MAX_LONG_SIDE = 2800


def validate_upload(data: bytes, filename: str, max_bytes: int) -> str:
    ext = "." + filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
    if ext not in ALLOWED_EXTENSIONS:
        raise UnsupportedFileError("Only PNG and JPG/JPEG images are supported.")
    if len(data) > max_bytes:
        raise FileTooLargeError(f"The image is larger than {max_bytes // (1024 * 1024)} MB.")
    mime = next((m for magic, m in _MAGIC.items() if data.startswith(magic)), None)
    if mime is None:
        raise UnsupportedFileError("The file content is not a valid PNG or JPG image.")
    return mime


def decode(data: bytes) -> np.ndarray:
    try:
        with Image.open(io.BytesIO(data)) as im:
            im = ImageOps.exif_transpose(im).convert("RGB")
            if min(im.size) < _MIN_SIDE:
                raise UnreadableImageError("The image resolution is too low to read the bill.")
            return cv2.cvtColor(np.asarray(im), cv2.COLOR_RGB2BGR)
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError) as e:
        raise UnreadableImageError("The image could not be decoded.") from e


def prepare(img: np.ndarray) -> np.ndarray:
    h, w = img.shape[:2]
    scale = 1.0
    if w < _TARGET_MIN_WIDTH:
        scale = _TARGET_MIN_WIDTH / w
    if max(h, w) * scale > _MAX_LONG_SIDE:
        scale = _MAX_LONG_SIDE / max(h, w)
    if abs(scale - 1) > 0.02:
        interp = cv2.INTER_CUBIC if scale > 1 else cv2.INTER_AREA
        img = cv2.resize(img, None, fx=scale, fy=scale, interpolation=interp)
    return deskew(img)


def deskew(img: np.ndarray) -> np.ndarray:
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    edges = cv2.Canny(gray, 50, 150)
    w = img.shape[1]
    lines = cv2.HoughLinesP(edges, 1, np.pi / 720, threshold=200, minLineLength=w // 4, maxLineGap=10)
    if lines is None:
        return img
    angles = [
        math.degrees(math.atan2(y2 - y1, x2 - x1))
        for x1, y1, x2, y2 in lines.reshape(-1, 4)
        if abs(math.degrees(math.atan2(y2 - y1, x2 - x1))) < 10
    ]
    if len(angles) < 3:
        return img
    angle = float(np.median(angles))
    if abs(angle) < 0.4:
        return img
    h = img.shape[0]
    m = cv2.getRotationMatrix2D((w / 2, h / 2), angle, 1.0)
    return cv2.warpAffine(img, m, (w, h), flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE)
