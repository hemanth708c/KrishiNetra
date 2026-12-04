from __future__ import annotations

import struct
import zlib
from pathlib import Path
from uuid import uuid4

import pytest

from krishinetra_api.security.images import (
    ImageTooLargeError,
    InvalidImageError,
    UnsupportedImageMediaTypeError,
    detect_image_content_type,
    validate_image_upload,
)
from krishinetra_api.services.storage import (
    InvalidStorageKey,
    LocalImageStorage,
    StorageCollisionError,
    StoredObjectNotFound,
    generate_report_image_key,
    validate_storage_key,
)


def _png_chunk(chunk_type: bytes, data: bytes) -> bytes:
    crc = zlib.crc32(chunk_type + data) & 0xFFFFFFFF
    return struct.pack(">I", len(data)) + chunk_type + data + struct.pack(">I", crc)


def _make_valid_png(width: int = 2, height: int = 3) -> bytes:
    ihdr = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    raw_scanlines = b"".join(b"\x00" + (b"\x10\x20\x30" * width) for _ in range(height))
    idat = zlib.compress(raw_scanlines)
    return (
        b"\x89PNG\r\n\x1a\n"
        + _png_chunk(b"IHDR", ihdr)
        + _png_chunk(b"IDAT", idat)
        + _png_chunk(b"IEND", b"")
    )


def _make_valid_jpeg(width: int = 4, height: int = 5) -> bytes:
    sof0 = b"\xff\xc0" + struct.pack(">HBHHBBBB", 11, 8, height, width, 1, 1, 0x11, 0)
    app0 = b"\xff\xe0\x00\x10JFIF\x00\x01\x01\x00\x00\x01\x00\x01\x00\x00"
    sos = b"\xff\xda\x00\x08\x01\x01\x00\x00\x3f\x00"
    return b"\xff\xd8" + app0 + sof0 + sos + b"\x7f\x00\xff\xd9"


def _make_valid_webp_vp8l(width: int = 6, height: int = 7) -> bytes:
    packed = ((width - 1) & 0x3FFF) | (((height - 1) & 0x3FFF) << 14)
    payload = b"\x2f" + packed.to_bytes(4, "little")
    chunk = b"VP8L" + len(payload).to_bytes(4, "little") + payload + b"\x00"
    return b"RIFF" + (4 + len(chunk)).to_bytes(4, "little") + b"WEBP" + chunk


def _make_valid_webp_vp8(width: int = 8, height: int = 9) -> bytes:
    payload = b"\x00\x00\x00\x9d\x01\x2a" + struct.pack("<HH", width, height)
    chunk = b"VP8 " + len(payload).to_bytes(4, "little") + payload
    return b"RIFF" + (4 + len(chunk)).to_bytes(4, "little") + b"WEBP" + chunk


def test_validate_image_upload_accepts_valid_png_jpeg_and_webp() -> None:
    png_info = validate_image_upload(
        _make_valid_png(2, 3), claimed_content_type="image/png", max_bytes=10_000
    )
    assert (png_info.content_type, png_info.extension, png_info.width, png_info.height) == (
        "image/png",
        "png",
        2,
        3,
    )

    jpg_info = validate_image_upload(
        _make_valid_jpeg(4, 5), claimed_content_type="image/jpeg; charset=binary", max_bytes=10_000
    )
    assert (jpg_info.content_type, jpg_info.extension, jpg_info.width, jpg_info.height) == (
        "image/jpeg",
        "jpg",
        4,
        5,
    )

    webp_info = validate_image_upload(
        _make_valid_webp_vp8l(6, 7), claimed_content_type="image/webp", max_bytes=10_000
    )
    assert (webp_info.content_type, webp_info.extension, webp_info.width, webp_info.height) == (
        "image/webp",
        "webp",
        6,
        7,
    )
    assert detect_image_content_type(_make_valid_webp_vp8(8, 9)) == "image/webp"


@pytest.mark.parametrize(
    ("data", "claimed", "exc"),
    [
        (b"", "image/png", InvalidImageError),
        (_make_valid_png(), "image/jpeg", InvalidImageError),
        (_make_valid_jpeg(), "image/png", InvalidImageError),
        (_make_valid_png(), "application/pdf", UnsupportedImageMediaTypeError),
        (_make_valid_png(), "image/svg+xml", UnsupportedImageMediaTypeError),
        (_make_valid_png(), "application/octet-stream", UnsupportedImageMediaTypeError),
        (b"MZ\x90\x00executable", "image/jpeg", InvalidImageError),
        (b"<svg xmlns='http://www.w3.org/2000/svg'/>", "image/png", InvalidImageError),
        (b"\x89PNG\r\n\x1a\n\x00\x00\x00\x0dIHDR", "image/png", InvalidImageError),
        (_make_valid_png() + b"trailing", "image/png", InvalidImageError),
        (_make_valid_jpeg()[:-2], "image/jpeg", InvalidImageError),
        (b"\xff\xd8\xff\xe0\x00\x10JFIF\xff\xd9", "image/jpeg", InvalidImageError),
        (b"RIFF\x10\x00\x00\x00WEBP", "image/webp", InvalidImageError),
    ],
)
def test_validate_image_upload_rejects_corrupt_spoofed_and_unsupported(
    data: bytes, claimed: str, exc: type[Exception]
) -> None:
    with pytest.raises(exc):
        validate_image_upload(data, claimed_content_type=claimed, max_bytes=10_000)


def test_validate_image_upload_rejects_bad_png_checksum_and_oversize() -> None:
    png = bytearray(_make_valid_png())
    png[20] ^= 0xFF
    with pytest.raises(InvalidImageError, match="checksum"):
        validate_image_upload(bytes(png), claimed_content_type="image/png", max_bytes=10_000)

    valid_png = _make_valid_png()
    with pytest.raises(ImageTooLargeError):
        validate_image_upload(
            valid_png, claimed_content_type="image/png", max_bytes=len(valid_png) - 1
        )


@pytest.mark.parametrize(
    "bad_key",
    [
        "",
        "../secret.png",
        "reports/../../etc/passwd",
        "/absolute/path.jpg",
        r"reports\windows\file.jpg",
        "C:/drive/file.jpg",
        "reports/.\x00/file.jpg",
        "reports/./file.jpg",
        "reports/bad name.jpg",
    ],
)
def test_storage_rejects_path_traversal_and_invalid_keys(tmp_path: Path, bad_key: str) -> None:
    storage = LocalImageStorage(tmp_path)
    with pytest.raises(InvalidStorageKey):
        validate_storage_key(bad_key)
    with pytest.raises(InvalidStorageKey):
        storage.put_bytes(key=bad_key, data=b"x")


def test_local_storage_random_keys_roundtrip_and_no_overwrite(tmp_path: Path) -> None:
    storage = LocalImageStorage(tmp_path)
    report_id = uuid4()
    key1 = generate_report_image_key(report_id, "png")
    key2 = generate_report_image_key(report_id, "png")
    assert key1 != key2
    assert key1.startswith(f"reports/{report_id}/")
    assert key1.endswith(".png")

    payload = _make_valid_png()
    storage.put_bytes(key=key1, data=payload)
    assert storage.get_bytes(key=key1) == payload

    with pytest.raises(StorageCollisionError):
        storage.put_bytes(key=key1, data=payload)

    storage.delete(key=key1)
    with pytest.raises(StoredObjectNotFound):
        storage.get_bytes(key=key1)
