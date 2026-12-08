import io
import zipfile

import numpy as np
from PIL import Image, ImageDraw, ImageEnhance, ImageFilter


def product_photo(rng: np.random.Generator, size=(400, 300)) -> Image.Image:
    # A simple stand-in for a product photo: an object on a light
    # background, with texture and a few lines for detail.
    background = tuple(int(v) for v in rng.integers(200, 245, 3))
    image = Image.new("RGB", size, background)
    draw = ImageDraw.Draw(image)

    width, height = size
    colour = tuple(int(v) for v in rng.integers(30, 200, 3))
    left, top = int(width * rng.uniform(0.2, 0.35)), int(height * rng.uniform(0.2, 0.35))
    right, bottom = int(width * rng.uniform(0.65, 0.8)), int(height * rng.uniform(0.65, 0.8))

    if rng.random() < 0.5:
        draw.ellipse((left, top, right, bottom), fill=colour)
    else:
        draw.rounded_rectangle((left, top, right, bottom), radius=20, fill=colour)

    for _ in range(6):
        x1, y1 = int(rng.integers(left, right)), int(rng.integers(top, bottom))
        x2, y2 = int(rng.integers(left, right)), int(rng.integers(top, bottom))
        draw.line((x1, y1, x2, y2), fill=tuple(int(v) for v in rng.integers(0, 255, 3)), width=3)

    noise = rng.normal(0, 6, (height, width, 3))
    pixels = np.clip(np.asarray(image, dtype=float) + noise, 0, 255).astype(np.uint8)
    return Image.fromarray(pixels)


def jpeg_bytes(image: Image.Image) -> bytes:
    buffer = io.BytesIO()
    image.save(buffer, "JPEG", quality=90)
    return buffer.getvalue()


def build_image_zip(path, count=60, seed=4, inject=True, with_csv=True) -> dict:
    # Writes a ZIP of product photos (and a CSV of their details) and
    # returns {row number: planted problem}.
    rng = np.random.default_rng(seed)
    files = {f"photos/img_{i + 1:03d}.jpg": jpeg_bytes(product_photo(rng)) for i in range(count)}
    names = list(files)
    planted = {}

    if inject:
        files[names[4]] = b"this is not really an image"
        planted[5] = "image_unreadable"

        files[names[9]] = jpeg_bytes(product_photo(rng).resize((16, 12)))
        planted[10] = "image_too_small"

        files[names[14]] = jpeg_bytes(product_photo(rng).filter(ImageFilter.GaussianBlur(8)))
        planted[15] = "image_blurry"

        files[names[19]] = jpeg_bytes(ImageEnhance.Brightness(product_photo(rng)).enhance(0.05))
        planted[20] = "image_too_dark"

        files[names[24]] = jpeg_bytes(Image.new("RGB", (400, 300), (128, 128, 128)))
        planted[25] = "image_blank"

        copy = Image.open(io.BytesIO(files[names[2]])).resize((300, 225))
        files[names[29]] = jpeg_bytes(ImageEnhance.Brightness(copy).enhance(1.1))
        planted[30] = "image_near_duplicate"

        stripes = np.zeros((300, 400, 3), dtype=np.uint8)
        stripes[:, :, 1] = (np.sin(np.arange(400) / 3) * 120 + 120).astype(np.uint8)
        stripes[:, :, 0] = rng.integers(0, 60, (300, 400))
        files[names[34]] = jpeg_bytes(Image.fromarray(stripes))
        planted[35] = "image_unusual_content"

    with zipfile.ZipFile(path, "w") as archive:
        for name, data in files.items():
            archive.writestr(name, data)

        if with_csv:
            lines = ["image,label,price"]
            lines += [f"{name.split('/')[-1]},mug,{int(rng.integers(200, 900))}" for name in names]
            if inject:
                lines.append("img_999.jpg,mug,450")
                planted[count + 1] = "image_missing"
            archive.writestr("details.csv", "\n".join(lines) + "\n")

    return planted
