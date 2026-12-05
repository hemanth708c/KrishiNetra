"""Consistent image decoding, resizing, and tensor preprocessing for inference and training."""

from __future__ import annotations

import io
import struct
import zlib
from dataclasses import dataclass
from typing import Any, Literal

from krishinetra_api.security.images import InvalidImageError, detect_image_content_type

DEFAULT_IMAGE_SIZE = 224
IMAGENET_MEAN = (0.485, 0.456, 0.406)
IMAGENET_STD = (0.229, 0.224, 0.225)


class ImagePreprocessingError(ValueError):
    """Raised when image bytes cannot be decoded or preprocessed."""


@dataclass(frozen=True)
class PreprocessedImage:
    """Normalized NCHW float32 image buffer ready for PyTorch model input."""

    shape: tuple[int, int, int, int]
    dtype: Literal["float32"]
    channels_first_data: tuple[float, ...]
    original_width: int
    original_height: int
    content_type: Literal["image/jpeg", "image/png", "image/webp"]

    def to_torch(self) -> Any:
        """Convert the preprocessed NCHW buffer into a float32 torch.Tensor."""
        try:
            import torch
        except ImportError as exc:
            raise RuntimeError("PyTorch is required to build a torch.Tensor.") from exc
        _, channels, height, width = self.shape
        return torch.tensor(self.channels_first_data, dtype=torch.float32).reshape(
            1, channels, height, width
        )


def _paeth_predictor(a: int, b: int, c: int) -> int:
    p = a + b - c
    pa = abs(p - a)
    pb = abs(p - b)
    pc = abs(p - c)
    if pa <= pb and pa <= pc:
        return a
    if pb <= pc:
        return b
    return c


def _decode_png_rgb_pure(data: bytes) -> tuple[int, int, bytes]:
    """Decode standard 8-bit PNG into tightly packed RGB bytes without external deps."""
    pos = 8
    width = 0
    height = 0
    bit_depth = 0
    color_type = 0
    interlace = 0
    palette: bytes = b""
    idat_parts: list[bytes] = []

    while pos < len(data):
        length = int.from_bytes(data[pos : pos + 4], "big")
        ctype = data[pos + 4 : pos + 8]
        payload = data[pos + 8 : pos + 8 + length]
        pos += 12 + length

        if ctype == b"IHDR":
            width, height, bit_depth, color_type, _, _, interlace = struct.unpack(
                ">IIBBBBB", payload
            )
            if bit_depth != 8 or interlace != 0:
                raise ImagePreprocessingError(
                    "Pillow is required for non-8-bit or interlaced PNG images."
                )
        elif ctype == b"PLTE":
            palette = payload
        elif ctype == b"IDAT":
            idat_parts.append(payload)
        elif ctype == b"IEND":
            break

    channels_map = {0: 1, 2: 3, 3: 1, 4: 2, 6: 4}
    if color_type not in channels_map:
        raise ImagePreprocessingError("Unsupported PNG color type.")
    bpp = channels_map[color_type]
    stride = width * bpp

    try:
        raw = zlib.decompress(b"".join(idat_parts))
    except zlib.error as exc:
        raise ImagePreprocessingError("Corrupt PNG compressed pixel stream.") from exc

    expected_len = height * (1 + stride)
    if len(raw) != expected_len:
        raise ImagePreprocessingError("Corrupt PNG scanline length.")

    rgb = bytearray(width * height * 3)
    prev_row = bytearray(stride)
    idx = 0

    for y in range(height):
        filter_type = raw[idx]
        idx += 1
        row = bytearray(raw[idx : idx + stride])
        idx += stride

        if filter_type == 0:
            pass
        elif filter_type == 1:
            for i in range(bpp, stride):
                row[i] = (row[i] + row[i - bpp]) & 0xFF
        elif filter_type == 2:
            for i in range(stride):
                row[i] = (row[i] + prev_row[i]) & 0xFF
        elif filter_type == 3:
            for i in range(stride):
                left = row[i - bpp] if i >= bpp else 0
                row[i] = (row[i] + ((left + prev_row[i]) >> 1)) & 0xFF
        elif filter_type == 4:
            for i in range(stride):
                left = row[i - bpp] if i >= bpp else 0
                up = prev_row[i]
                up_left = prev_row[i - bpp] if i >= bpp else 0
                row[i] = (row[i] + _paeth_predictor(left, up, up_left)) & 0xFF
        else:
            raise ImagePreprocessingError("Unsupported PNG scanline filter.")

        prev_row = row
        out_base = y * width * 3
        if color_type == 2:
            rgb[out_base : out_base + width * 3] = row
        elif color_type == 6:
            for x in range(width):
                rgb[out_base + x * 3 : out_base + x * 3 + 3] = row[x * 4 : x * 4 + 3]
        elif color_type == 0:
            for x in range(width):
                v = row[x]
                off = out_base + x * 3
                rgb[off] = rgb[off + 1] = rgb[off + 2] = v
        elif color_type == 4:
            for x in range(width):
                v = row[x * 2]
                off = out_base + x * 3
                rgb[off] = rgb[off + 1] = rgb[off + 2] = v
        elif color_type == 3:
            if not palette:
                raise ImagePreprocessingError("Indexed PNG missing PLTE chunk.")
            for x in range(width):
                p_idx = row[x] * 3
                if p_idx + 3 > len(palette):
                    raise ImagePreprocessingError("PNG palette index out of range.")
                rgb[out_base + x * 3 : out_base + x * 3 + 3] = palette[p_idx : p_idx + 3]

    return width, height, bytes(rgb)


def _decode_rgb_pixels(
    data: bytes,
    content_type: Literal["image/jpeg", "image/png", "image/webp"],
) -> tuple[int, int, bytes]:
    try:
        from PIL import Image, UnidentifiedImageError
    except ImportError:
        if content_type == "image/png":
            return _decode_png_rgb_pure(data)
        raise ImagePreprocessingError(
            "Pillow is required to decode JPEG and WebP pixel data."
        ) from None

    try:
        with Image.open(io.BytesIO(data)) as img:
            rgb_img = img.convert("RGB")
            return rgb_img.width, rgb_img.height, rgb_img.tobytes()
    except (UnidentifiedImageError, OSError) as exc:
        raise ImagePreprocessingError("Unable to decode image pixels.") from exc


def _resize_bilinear_rgb(
    rgb_bytes: bytes,
    src_w: int,
    src_h: int,
    dst_size: int,
) -> bytearray:
    if src_w == dst_size and src_h == dst_size:
        return bytearray(rgb_bytes)

    out = bytearray(dst_size * dst_size * 3)
    x_scale = (src_w - 1) / max(1, dst_size - 1) if dst_size > 1 else 0.0
    y_scale = (src_h - 1) / max(1, dst_size - 1) if dst_size > 1 else 0.0

    for dy in range(dst_size):
        sy = dy * y_scale if src_h > 1 else 0.0
        y0 = int(sy)
        y1 = min(y0 + 1, src_h - 1)
        fy = sy - y0
        row0 = y0 * src_w * 3
        row1 = y1 * src_w * 3
        dst_row = dy * dst_size * 3

        for dx in range(dst_size):
            sx = dx * x_scale if src_w > 1 else 0.0
            x0 = int(sx)
            x1 = min(x0 + 1, src_w - 1)
            fx = sx - x0

            i00 = row0 + x0 * 3
            i10 = row0 + x1 * 3
            i01 = row1 + x0 * 3
            i11 = row1 + x1 * 3
            w00 = (1.0 - fx) * (1.0 - fy)
            w10 = fx * (1.0 - fy)
            w01 = (1.0 - fx) * fy
            w11 = fx * fy

            out_idx = dst_row + dx * 3
            for c in range(3):
                val = (
                    rgb_bytes[i00 + c] * w00
                    + rgb_bytes[i10 + c] * w10
                    + rgb_bytes[i01 + c] * w01
                    + rgb_bytes[i11 + c] * w11
                )
                out[out_idx + c] = min(255, max(0, round(val)))
    return out


def preprocess_image_bytes(
    data: bytes,
    *,
    image_size: int = DEFAULT_IMAGE_SIZE,
    mean: tuple[float, float, float] = IMAGENET_MEAN,
    std: tuple[float, float, float] = IMAGENET_STD,
) -> PreprocessedImage:
    """Validate, decode, resize, and normalize image bytes into NCHW float32 form."""
    if image_size < 32 or image_size > 1024:
        raise ValueError("image_size must be between 32 and 1024.")
    if len(mean) != 3 or len(std) != 3 or any(s <= 0 for s in std):
        raise ValueError("mean and std must be 3-element tuples with positive std.")

    try:
        content_type = detect_image_content_type(data)
    except InvalidImageError as exc:
        raise ImagePreprocessingError(str(exc)) from exc

    orig_w, orig_h, rgb = _decode_rgb_pixels(data, content_type)
    resized = _resize_bilinear_rgb(rgb, orig_w, orig_h, image_size)

    hw = image_size * image_size
    normalized = [0.0] * (3 * hw)
    inv_255 = 1.0 / 255.0

    for pixel_idx in range(hw):
        base = pixel_idx * 3
        normalized[pixel_idx] = (resized[base] * inv_255 - mean[0]) / std[0]
        normalized[hw + pixel_idx] = (resized[base + 1] * inv_255 - mean[1]) / std[1]
        normalized[2 * hw + pixel_idx] = (resized[base + 2] * inv_255 - mean[2]) / std[2]

    return PreprocessedImage(
        shape=(1, 3, image_size, image_size),
        dtype="float32",
        channels_first_data=tuple(normalized),
        original_width=orig_w,
        original_height=orig_h,
        content_type=content_type,
    )
