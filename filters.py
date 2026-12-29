"""Photo loading and deterministic edits shared by the two editing modes."""
from io import BytesIO

from PIL import Image, ImageEnhance, ImageFilter, ImageOps, UnidentifiedImageError

LOOKS = ("Original", "Vivid", "Soft matte", "Black and white", "Sepia", "Oil paint")
ROTATIONS = (0, 90, 180, 270)


def open_photo(data, filename):
    if len(data) > 20 * 1024 * 1024:
        raise ValueError("Choose an image under 20 MB.")
    if filename.lower().endswith((".heic", ".heif")):
        from pillow_heif import register_heif_opener
        register_heif_opener()
    try:
        with Image.open(BytesIO(data)) as source:
            if source.width * source.height > 40_000_000:
                raise ValueError("Choose an image under 40 megapixels.")
            if source.format not in {"JPEG", "PNG", "WEBP", "HEIF"}:
                raise ValueError("Choose a JPG, PNG, WebP, or HEIC photo.")
            return ImageOps.exif_transpose(source).convert("RGB")
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError) as error:
        raise ValueError("This file could not be read as a supported photo.") from error


def encoded(image, format):
    buffer = BytesIO()
    image.save(buffer, format=format, **({"quality": 91} if format == "JPEG" else {}))
    return buffer.getvalue()


def adjust(photo, look, brightness, contrast, rotation):
    result = photo
    if look == "Vivid":
        result = ImageEnhance.Color(result).enhance(1.5)
    elif look == "Soft matte":
        result = ImageEnhance.Contrast(result).enhance(0.72)
    elif look == "Black and white":
        result = ImageOps.grayscale(result).convert("RGB")
    elif look == "Sepia":
        result = ImageOps.colorize(ImageOps.grayscale(result), "#30251a", "#f7dfad")
    elif look == "Oil paint":
        brush = result.copy()
        brush.thumbnail((720, 720), Image.Resampling.LANCZOS)
        brush = ImageOps.posterize(brush.filter(ImageFilter.MedianFilter(5)).filter(ImageFilter.SMOOTH_MORE), 5)
        result = Image.blend(brush.resize(result.size, Image.Resampling.BICUBIC), result, 0.16)
    result = ImageEnhance.Brightness(result).enhance(brightness / 100)
    result = ImageEnhance.Contrast(result).enhance(contrast / 100)
    return result.rotate(-rotation, expand=True) if rotation else result
