"""Strict pure-Python validation for JPEG, PNG, and WebP image uploads."""

from __future__ import annotations

import zlib
from dataclasses import dataclass
from typing import Literal

ALLOWED_IMAGE_TYPES: dict[str, Literal["jpg", "png", "webp"]] = {
    "image/jpeg": "jpg",
    "image/png": "png",
    "image/webp": "webp",
}
MAX_IMAGE_DIMENSION = 16_384

_PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"
_JPEG_SOF_MARKERS = frozenset(
    {0xC0, 0xC1, 0xC2, 0xC3, 0xC5, 0xC6, 0xC7, 0xC9, 0xCA, 0xCB, 0xCD, 0xCE, 0xCF}
)
_JPEG_STANDALONE_MARKERS = frozenset({0x01, *range(0xD0, 0xD8)})


class InvalidImageError(ValueError):
    """Raised when uploaded bytes are malformed, corrupt, or invalid."""


class ImageTooLargeError(InvalidImageError):
    """Raised when an uploaded image exceeds the configured size limit."""


class UnsupportedImageMediaTypeError(InvalidImageError):
    """Raised when the declared or detected image media type is unsupported."""


@dataclass(frozen=True)
class ValidatedImage:
    """Metadata verified from the actual uploaded image bytes."""

    content_type: Literal["image/jpeg", "image/png", "image/webp"]
    extension: Literal["jpg", "png", "webp"]
    width: int
    height: int
    size_bytes: int


def _validate_dimensions(width: int, height: int) -> None:
    if width < 1 or height < 1 or width > MAX_IMAGE_DIMENSION or height > MAX_IMAGE_DIMENSION:
        raise InvalidImageError("Image dimensions are invalid or exceed supported bounds.")


def _parse_png(data: bytes) -> tuple[int, int]:
    if not data.startswith(_PNG_SIGNATURE):
        raise InvalidImageError("Invalid PNG signature.")
    pos = len(_PNG_SIGNATURE)
    n = len(data)
    width = 0
    height = 0
    seen_ihdr = False
    seen_iend = False

    while pos < n:
        if pos + 12 > n:
            raise InvalidImageError("Truncated PNG chunk.")
        length = int.from_bytes(data[pos : pos + 4], "big")
        chunk_type = data[pos + 4 : pos + 8]
        data_start = pos + 8
        data_end = data_start + length
        crc_end = data_end + 4
        if crc_end > n or not chunk_type.isalpha():
            raise InvalidImageError("Corrupt PNG chunk framing.")

        payload = data[data_start:data_end]
        expected_crc = int.from_bytes(data[data_end:crc_end], "big")
        actual_crc = zlib.crc32(chunk_type + payload) & 0xFFFFFFFF
        if actual_crc != expected_crc:
            raise InvalidImageError("Corrupt PNG chunk checksum.")

        if not seen_ihdr:
            if chunk_type != b"IHDR" or length != 13:
                raise InvalidImageError("PNG missing valid IHDR header.")
            width = int.from_bytes(payload[0:4], "big")
            height = int.from_bytes(payload[4:8], "big")
            bit_depth = payload[8]
            color_type = payload[9]
            if bit_depth not in {1, 2, 4, 8, 16} or color_type not in {0, 2, 3, 4, 6}:
                raise InvalidImageError("Unsupported PNG color format.")
            _validate_dimensions(width, height)
            seen_ihdr = True
        elif seen_iend:
            raise InvalidImageError("Unexpected data after PNG IEND chunk.")

        if chunk_type == b"IEND":
            if length != 0:
                raise InvalidImageError("Corrupt PNG IEND chunk.")
            seen_iend = True

        pos = crc_end

    if not seen_ihdr or not seen_iend:
        raise InvalidImageError("Incomplete PNG image.")
    return width, height


def _parse_jpeg(data: bytes) -> tuple[int, int]:
    n = len(data)
    if n < 4 or data[:2] != b"\xff\xd8":
        raise InvalidImageError("Invalid JPEG header.")
    pos = 2
    width = 0
    height = 0
    sof_found = False
    eoi_found = False

    while pos < n:
        if data[pos] != 0xFF:
            raise InvalidImageError("Corrupt JPEG marker alignment.")
        while pos < n and data[pos] == 0xFF:
            pos += 1
        if pos >= n:
            raise InvalidImageError("Truncated JPEG marker.")
        marker = data[pos]
        pos += 1

        if marker == 0xD9:
            eoi_found = pos == n
            break
        if marker in _JPEG_STANDALONE_MARKERS:
            continue
        if marker == 0xD8:
            raise InvalidImageError("Unexpected nested JPEG SOI marker.")
        if pos + 2 > n:
            raise InvalidImageError("Truncated JPEG segment length.")

        seg_len = int.from_bytes(data[pos : pos + 2], "big")
        if seg_len < 2 or pos + seg_len > n:
            raise InvalidImageError("Corrupt JPEG segment length.")

        if marker in _JPEG_SOF_MARKERS:
            if seg_len < 8:
                raise InvalidImageError("Corrupt JPEG SOF segment.")
            precision = data[pos + 2]
            height = int.from_bytes(data[pos + 3 : pos + 5], "big")
            width = int.from_bytes(data[pos + 5 : pos + 7], "big")
            components = data[pos + 7]
            if precision not in {8, 12, 16} or components not in {1, 3, 4}:
                raise InvalidImageError("Unsupported JPEG frame format.")
            _validate_dimensions(width, height)
            sof_found = True

        pos += seg_len

        if marker == 0xDA:
            # Scan entropy-coded scan data until EOI (0xFFD9) or next non-stuffed/non-RST marker.
            while pos < n:
                if data[pos] != 0xFF:
                    pos += 1
                    continue
                if pos + 1 >= n:
                    raise InvalidImageError("Truncated JPEG entropy stream.")
                nxt = data[pos + 1]
                if nxt == 0x00 or nxt in _JPEG_STANDALONE_MARKERS or nxt == 0xFF:
                    pos += 2 if nxt != 0xFF else 1
                    continue
                break

    if not sof_found or not eoi_found:
        raise InvalidImageError("Incomplete or corrupt JPEG image.")
    return width, height


def _parse_webp(data: bytes) -> tuple[int, int]:
    n = len(data)
    if n < 12 or data[:4] != b"RIFF" or data[8:12] != b"WEBP":
        raise InvalidImageError("Invalid WebP RIFF header.")
    riff_size = int.from_bytes(data[4:8], "little")
    if riff_size + 8 != n:
        raise InvalidImageError("Corrupt WebP container size.")

    pos = 12
    width = 0
    height = 0
    has_bitstream = False

    while pos < n:
        if pos + 8 > n:
            raise InvalidImageError("Truncated WebP chunk.")
        chunk_id = data[pos : pos + 4]
        chunk_len = int.from_bytes(data[pos + 4 : pos + 8], "little")
        payload_start = pos + 8
        payload_end = payload_start + chunk_len
        if payload_end > n:
            raise InvalidImageError("Truncated WebP chunk payload.")
        payload = data[payload_start:payload_end]

        if chunk_id == b"VP8 ":
            if chunk_len < 10 or payload[3:6] != b"\x9d\x01\x2a":
                raise InvalidImageError("Corrupt WebP VP8 bitstream.")
            w = int.from_bytes(payload[6:8], "little") & 0x3FFF
            h = int.from_bytes(payload[8:10], "little") & 0x3FFF
            _validate_dimensions(w, h)
            width = width or w
            height = height or h
            has_bitstream = True
        elif chunk_id == b"VP8L":
            if chunk_len < 5 or payload[0] != 0x2F:
                raise InvalidImageError("Corrupt WebP VP8L bitstream.")
            packed = int.from_bytes(payload[1:5], "little")
            w = (packed & 0x3FFF) + 1
            h = ((packed >> 14) & 0x3FFF) + 1
            _validate_dimensions(w, h)
            width = width or w
            height = height or h
            has_bitstream = True
        elif chunk_id == b"VP8X":
            if chunk_len != 10:
                raise InvalidImageError("Corrupt WebP VP8X header.")
            w = int.from_bytes(payload[4:7], "little") + 1
            h = int.from_bytes(payload[7:10], "little") + 1
            _validate_dimensions(w, h)
            width, height = w, h

        padded_end = payload_end + (chunk_len % 2)
        if padded_end > n:
            raise InvalidImageError("Truncated WebP chunk padding.")
        pos = padded_end

    if not has_bitstream or width < 1 or height < 1:
        raise InvalidImageError("Incomplete WebP image.")
    return width, height


def detect_image_content_type(data: bytes) -> Literal["image/jpeg", "image/png", "image/webp"]:
    """Detect and structurally validate JPEG, PNG, or WebP bytes."""
    if data.startswith(_PNG_SIGNATURE):
        _parse_png(data)
        return "image/png"
    if data.startswith(b"\xff\xd8"):
        _parse_jpeg(data)
        return "image/jpeg"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        _parse_webp(data)
        return "image/webp"
    raise UnsupportedImageMediaTypeError("Unsupported or unrecognized image content.")


def normalize_media_type(raw_content_type: str | None) -> str:
    if not raw_content_type:
        return ""
    return raw_content_type.split(";", 1)[0].strip().casefold()


def validate_image_upload(
    data: bytes,
    *,
    claimed_content_type: str | None,
    max_bytes: int,
) -> ValidatedImage:
    """Validate upload size, declared MIME type, actual content, and dimensions."""
    if not data:
        raise InvalidImageError("Uploaded image is empty.")
    if len(data) > max_bytes:
        raise ImageTooLargeError("Uploaded image exceeds the maximum allowed size.")

    normalized_claimed = normalize_media_type(claimed_content_type)
    if normalized_claimed not in ALLOWED_IMAGE_TYPES:
        raise UnsupportedImageMediaTypeError(
            "Unsupported image media type. Upload JPEG, PNG, or WebP."
        )

    if normalized_claimed == "image/png":
        if not data.startswith(_PNG_SIGNATURE):
            raise InvalidImageError("Image content does not match declared image/png type.")
        width, height = _parse_png(data)
        detected: Literal["image/jpeg", "image/png", "image/webp"] = "image/png"
    elif normalized_claimed == "image/jpeg":
        if not data.startswith(b"\xff\xd8"):
            raise InvalidImageError("Image content does not match declared image/jpeg type.")
        width, height = _parse_jpeg(data)
        detected = "image/jpeg"
    else:
        if not (data[:4] == b"RIFF" and data[8:12] == b"WEBP"):
            raise InvalidImageError("Image content does not match declared image/webp type.")
        width, height = _parse_webp(data)
        detected = "image/webp"

    return ValidatedImage(
        content_type=detected,
        extension=ALLOWED_IMAGE_TYPES[detected],
        width=width,
        height=height,
        size_bytes=len(data),
    )
