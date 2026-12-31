"""Draw the cover of a window: black everywhere, with holes where the source shows."""
from pathlib import Path
from tempfile import NamedTemporaryFile

from PIL import Image, ImageChops, ImageDraw, ImageFilter

from config import DEFAULT_TEMP_DIR
from tools.engine.windows import WINDOWS

SIZE, FINE = (1080, 1920), 2  # Drawn twice as large, then reduced, for smooth edges.
PAPER = (241, 238, 229)
VERSION = 2  # Raise it when a drawing changes: covers are kept between two renderings.


def rounded_card(size=1000, radius=56):
    """Mask of a square card with round corners. Drawn once."""
    file = DEFAULT_TEMP_DIR / f"rounded_mask_{size}x{size}_r{radius}.png"
    if not file.exists():
        file.parent.mkdir(parents=True, exist_ok=True)
        large = Image.new("L", (size * 4, size * 4), 0)
        ImageDraw.Draw(large).rounded_rectangle((0, 0, size * 4, size * 4), radius=radius * 4, fill=255)
        with NamedTemporaryFile(dir=file.parent, suffix=".png", delete=False) as stream:
            staging = Path(stream.name)
        large.resize((size, size), Image.Resampling.LANCZOS).save(staging, format="PNG")
        staging.replace(file)
    return file.resolve()


def _holes(name):
    """White where the source shows."""
    window = WINDOWS[name]
    picture = Image.new("L", (SIZE[0] * FINE, SIZE[1] * FINE), 0)
    draw = ImageDraw.Draw(picture)

    def big(*values):
        return tuple(value * FINE for value in values)

    if window.outline in ("rounded", "plain", "film"):
        radius = {"rounded": 36, "plain": 0, "film": 4}[window.outline]
        for left, top, width, height in window.panels:
            draw.rounded_rectangle((left * FINE, top * FINE, (left + width) * FINE - 1, (top + height) * FINE - 1), radius * FINE, fill=255)
        return picture.resize(SIZE, Image.Resampling.BOX)
    if window.outline == "circle":
        draw.ellipse(big(80, 500, 1000, 1420), fill=255)
    elif window.outline == "binoculars":
        for middle in (360, 720):
            draw.ellipse(big(middle - 262, 698, middle + 262, 1222), fill=255)
    elif window.outline == "keyhole":
        draw.ellipse(big(212, 431, 868, 1087), fill=255)
        draw.polygon([big(425, 980), big(655, 980), big(775, 1470), big(305, 1470)], fill=255)
    elif window.outline == "arch":
        draw.ellipse(big(262, 520, 818, 1160), fill=255)
        draw.rectangle(big(262, 840, 818, 1390), fill=255)
        draw.polygon([big(262, 1190), big(818, 1190), big(940, 1290), big(940, 1390), big(140, 1390), big(140, 1290)], fill=255)
    picture = picture.filter(ImageFilter.GaussianBlur(13 * FINE)).resize(SIZE, Image.Resampling.LANCZOS)
    if window.outline == "arch":  # The floor disappears slowly.
        fade = Image.new("L", (1, SIZE[1]), 255)
        for y in range(1250, SIZE[1]):
            fade.putpixel((0, y), max(0, 255 - round((y - 1250) * 255 / 150)))
        picture = ImageChops.multiply(picture, fade.resize(SIZE))
    return picture


def cover(name):
    """Return the file of the cover, drawn the first time."""
    file = Path(DEFAULT_TEMP_DIR) / f"{name}_v{VERSION}.png"
    if file.is_file():
        return file.resolve()
    colour = Image.new("RGB", SIZE, "black")
    if WINDOWS[name].outline == "film":
        ImageDraw.Draw(colour).rounded_rectangle((88, 241, 992, 1679), 6, fill=PAPER)
    colour.putalpha(ImageChops.invert(_holes(name)))
    file.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(dir=file.parent, suffix=".png", delete=False) as stream:
        colour.save(stream, "PNG")
    Path(stream.name).replace(file)
    return file.resolve()
