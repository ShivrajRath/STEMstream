#!/usr/bin/env python3
"""Generate STEMStream TV launcher icons, TV banner and store artwork.

Everything is drawn locally with Pillow, so the artwork is reproducible without
a design tool. Run from anywhere:

    python3 android-tv/tools/make_artwork.py

Requires Pillow (`python3 -m pip install --user pillow`).
"""

from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

ROOT = Path(__file__).resolve().parents[1]
RES = ROOT / "app" / "src" / "main" / "res"
ARTWORK = ROOT / "artwork"

INK = (8, 9, 10, 255)
WHITE = (255, 255, 255, 255)
ACCENT = (255, 45, 85, 255)
VIOLET = (167, 139, 250, 255)

FONT_BOLD = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
FONT_CONDENSED_BOLD = "/usr/share/fonts/truetype/dejavu/DejaVuSansCondensed-Bold.ttf"
FONT_REGULAR = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"


def font(path: str, size: int) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(path, max(1, size))


def soft_glow(
    size: int,
    color: tuple[int, int, int, int],
    strength: float = 0.55,
) -> Image.Image:
    """A round glow that fades to zero at every edge of its canvas.

    `Image.radial_gradient` is square and only reaches zero alpha at its
    corners, so compositing one leaves straight seams where the square ends.
    A blurred filled circle clipped at the canvas edge did the same. The mask
    here is a radial falloff computed at low resolution and scaled up, so the
    glow reaches zero before the edge and never leaves a seam.
    """
    base = 256
    mask = Image.new("L", (base, base), 0)
    pixels = mask.load()
    center = (base - 1) / 2
    for y in range(base):
        for x in range(base):
            distance = ((x - center) ** 2 + (y - center) ** 2) ** 0.5 / center
            if distance < 1:
                pixels[x, y] = int(255 * (1 - distance) ** 2.2)
    mask = mask.resize((size, size), Image.Resampling.BICUBIC)
    layer = Image.new("RGBA", (size, size), color)
    layer.putalpha(mask.point(lambda value: int(value * strength)))
    return layer


def composite(
    image: Image.Image,
    layer: Image.Image,
    x: int,
    y: int,
) -> None:
    """Alpha-composite `layer` onto `image` at (x, y), clipping at the edges."""
    source_x = max(0, -x)
    source_y = max(0, -y)
    target_x = max(0, x)
    target_y = max(0, y)
    width = min(layer.width - source_x, image.width - target_x)
    height = min(layer.height - source_y, image.height - target_y)
    if width <= 0 or height <= 0:
        return
    crop = layer.crop((source_x, source_y, source_x + width, source_y + height))
    image.alpha_composite(crop, (target_x, target_y))


def atom_mark(
    size: int,
    tint: tuple[int, int, int, int] = WHITE,
    accent: tuple[int, int, int, int] = ACCENT,
) -> Image.Image:
    """The three-orbit atom mark on a transparent square canvas.

    The orbits are deliberately heavy: at a 48 px launcher size a hairline ring
    turns into grey mush, which is what made the old icon read as a blob.
    """
    canvas = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    center = size / 2
    oval_w = size * 0.82
    oval_h = size * 0.32
    stroke = max(3, round(size * 0.038))
    box = (
        center - oval_w / 2,
        center - oval_h / 2,
        center + oval_w / 2,
        center + oval_h / 2,
    )

    for angle in (0, 60, 120):
        layer = Image.new("RGBA", (size, size), (0, 0, 0, 0))
        draw = ImageDraw.Draw(layer)
        draw.ellipse(box, outline=tint, width=stroke)
        rotated = layer.rotate(angle, resample=Image.Resampling.BICUBIC, center=(center, center))
        canvas = Image.alpha_composite(canvas, rotated)

    draw = ImageDraw.Draw(canvas)
    # A dark disc behind the nucleus keeps it readable where the orbits cross.
    halo = size * 0.125
    draw.ellipse((center - halo, center - halo, center + halo, center + halo), fill=INK)

    dot = size * 0.095
    draw.ellipse((center - dot, center - dot, center + dot, center + dot), fill=accent)
    highlight = dot * 0.34
    draw.ellipse(
        (
            center - dot * 0.32 - highlight,
            center - dot * 0.32 - highlight,
            center - dot * 0.32 + highlight,
            center - dot * 0.32 + highlight,
        ),
        fill=(255, 255, 255, 190),
    )
    return canvas


def icon(size: int, round_icon: bool = False) -> Image.Image:
    """A dark rounded tile with a warm glow and a bold atom mark.

    The legacy launcher icon is masked to a rounded square so it reads as a
    deliberate tile on Fire TV rather than a raw square of bitmap.
    """
    scale = 4
    big = size * scale
    image = Image.new("RGBA", (big, big), INK)

    glow = soft_glow(int(big * 2.2), ACCENT, 0.46)
    composite(image, glow, int(-big * 0.85), int(-big * 0.55))

    mark = atom_mark(int(big * 0.66))
    composite(image, mark, (big - mark.width) // 2, (big - mark.height) // 2)

    mask = Image.new("L", (big, big), 0)
    if round_icon:
        ImageDraw.Draw(mask).ellipse((0, 0, big - 1, big - 1), fill=255)
    else:
        ImageDraw.Draw(mask).rounded_rectangle(
            (0, 0, big - 1, big - 1),
            radius=int(big * 0.22),
            fill=255,
        )
    image.putalpha(mask)
    return image.resize((size, size), Image.Resampling.LANCZOS)


def fitted_text(
    draw: ImageDraw.ImageDraw,
    text: str,
    path: str,
    size: int,
    limit: float,
    minimum: int = 10,
) -> tuple[ImageFont.FreeTypeFont, int]:
    """Shrink a font until `text` fits inside `limit` pixels."""
    while size > minimum:
        candidate = font(path, size)
        if draw.textlength(text, font=candidate) <= limit:
            return candidate, size
        size -= 1
    return font(path, minimum), minimum


def rectangular_icon(width: int = 640, height: int = 360) -> Image.Image:
    """A full-bleed 16:9 tile for Fire TV's launcher and the TV banner.

    Fire OS shows a sideloaded app's icon inside a 16:9 launcher tile. A square
    icon leaves grey bars at the sides, so the launcher icon is a wide tile
    with the atom mark and the title, the same shape as the tile itself.
    """
    scale = 4
    w, h = width * scale, height * scale
    image = Image.new("RGBA", (w, h), INK)

    # Wide, soft glows: warm red behind the mark, violet toward the right.
    glow = soft_glow(int(h * 2.6), ACCENT, 0.50)
    composite(image, glow, int(w * 0.18 - h * 1.3), int(h * 0.50 - h * 1.3))
    composite(image, soft_glow(int(h * 2.2), VIOLET, 0.18), int(w * 0.78 - h * 1.1), int(h * 0.30 - h * 1.1))

    mark_size = int(h * 0.34)
    mark = atom_mark(mark_size)
    mark_x = int(w * 0.045)
    composite(image, mark, mark_x, (h - mark.height) // 2)

    draw = ImageDraw.Draw(image)
    title_x = mark_x + mark_size + int(w * 0.030)
    limit = int(w * 0.955) - title_x

    # Fit "STEMStream" and its accent "TV" on one line, then centre the title
    # and tagline as one block so nothing sits on the mark.
    title = "STEMStream"
    size = int(h * 0.28)
    while size > 10:
        title_font = font(FONT_CONDENSED_BOLD, size)
        gap = int(size * 0.16)
        total = draw.textlength(title, font=title_font) + gap + draw.textlength("TV", font=title_font)
        if total <= limit:
            break
        size -= 1

    tagline = "Feed your curiosity."
    tag_font, _ = fitted_text(draw, tagline, FONT_REGULAR, int(h * 0.088), limit)

    title_bbox = draw.textbbox((0, 0), title, font=title_font)
    tag_bbox = draw.textbbox((0, 0), tagline, font=tag_font)
    title_h = title_bbox[3] - title_bbox[1]
    tag_h = tag_bbox[3] - tag_bbox[1]
    block_gap = int(h * 0.055)
    top = (h - (title_h + block_gap + tag_h)) // 2 - title_bbox[1]

    title_w = draw.textlength(title, font=title_font)
    draw.text((title_x, top), title, font=title_font, fill=WHITE)
    draw.text((title_x + title_w + gap, top), "TV", font=title_font, fill=ACCENT)
    draw.text(
        (title_x, top + title_bbox[1] + title_h + block_gap - tag_bbox[1]),
        tagline,
        font=tag_font,
        fill=(255, 255, 255, 175),
    )

    return image.resize((width, height), Image.Resampling.LANCZOS)


def feature_graphic(width: int = 1024, height: int = 500) -> Image.Image:
    """Google Play feature graphic / Fire TV promo art."""
    scale = 2
    w, h = width * scale, height * scale
    image = Image.new("RGBA", (w, h), INK)

    composite(image, soft_glow(int(h * 2.6), ACCENT, 0.44), int(-h * 1.05), int(-h * 0.85))
    composite(image, soft_glow(int(h * 2.2), VIOLET, 0.24), int(w * 0.64 - h * 1.1), int(-h * 0.82))

    draw = ImageDraw.Draw(image)
    draw.line(
        (int(w * 0.06), int(h * 0.2), int(w * 0.06), int(h * 0.8)),
        fill=(255, 255, 255, 38),
        width=3,
    )

    mark_size = int(h * 0.40)
    mark = atom_mark(mark_size)
    composite(image, mark, int(w * 0.09), (h - mark.height) // 2)

    title_x = int(w * 0.32)
    right_limit = w * 0.94 - title_x
    title_font, title_px = fitted_text(draw, "STEMStream", FONT_BOLD, int(h * 0.175), right_limit * 0.85)
    accent_font, _ = fitted_text(draw, "TV", FONT_BOLD, title_px, right_limit * 0.15)

    title = "STEMStream"
    title_w = draw.textlength(title, font=title_font)
    title_y = int(h * 0.28)
    draw.text((title_x, title_y), title, font=title_font, fill=WHITE)
    draw.text((title_x + title_w + int(w * 0.008), title_y), "TV", font=accent_font, fill=ACCENT)

    tagline_font, _ = fitted_text(draw, "Feed your curiosity.", FONT_REGULAR, int(h * 0.060), right_limit)
    draw.text(
        (title_x, int(h * 0.515)),
        "Feed your curiosity.",
        font=tagline_font,
        fill=(255, 255, 255, 172),
    )

    meta = "749 hand-picked videos  ·  7 disciplines  ·  no ads"
    meta_font, _ = fitted_text(draw, meta, FONT_REGULAR, int(h * 0.040), right_limit)
    draw.text((title_x, int(h * 0.625)), meta, font=meta_font, fill=(255, 255, 255, 120))

    return image.resize((width, height), Image.Resampling.LANCZOS).convert("RGB")


def save(image: Image.Image, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    image.save(path, optimize=True)
    print(f"wrote {path.relative_to(ROOT)}")


def main() -> None:
    densities = {
        "mdpi": 48,
        "hdpi": 72,
        "xhdpi": 96,
        "xxhdpi": 144,
        "xxxhdpi": 192,
    }

    # Square launcher icons: Fire OS 6 rejects a non-square android:icon and
    # draws the broken-image placeholder in the sideloaded app tile. Android TV
    # and Amazon Appstore listings use the rectangular banner below.
    for density, size in densities.items():
        save(icon(size), RES / f"mipmap-{density}" / "ic_launcher.png")

    save(rectangular_icon(320, 180), RES / "drawable-nodpi" / "tv_banner.png")

    save(icon(512), ARTWORK / "play-store-icon-512.png")
    save(rectangular_icon(320, 180), ARTWORK / "tv-banner-320x180.png")
    save(feature_graphic(), ARTWORK / "play-feature-graphic-1024x500.png")


if __name__ == "__main__":
    main()
