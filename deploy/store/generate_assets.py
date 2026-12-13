"""Generate Google Play / App Store submission assets from canonical branding and snapshots.

Run from the repository root:
    uv run --with pillow --with resvg-py --with pyyaml python deploy/store/generate_assets.py
"""

from __future__ import annotations

import io
from pathlib import Path
from typing import Any

import resvg_py
import yaml
from PIL import Image, ImageDraw, ImageFilter, ImageFont

ROOT = Path(__file__).resolve().parents[2]
STORE_DIR = ROOT / "deploy" / "store"
ANDROID_EN_US = STORE_DIR / "android" / "en-US"
IMAGES_DIR = ANDROID_EN_US / "images"
SCREENSHOTS_DIR = IMAGES_DIR / "phoneScreenshots"
BASELINES_DIR = ROOT / "tests" / "frontend" / "snapshots" / "baselines"

SERIF_BOLD = Path("/usr/share/fonts/truetype/dejavu/DejaVuSerif-Bold.ttf")
SANS_REGULAR = Path("/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf")
SANS_BOLD = Path("/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf")

# Camply "Trailhead Field Guide" palette (from docs/DESIGN.md)
PARCHMENT_CANVAS = (249, 245, 238)
PINE_INK = (19, 38, 42)
BARK_MUTED = (120, 108, 94)
HEARTH_CHARCOAL = (27, 23, 20)
TWILIGHT_CREAM = (242, 237, 229)
MUTED_SAND = (182, 173, 162)
CAMPFIRE_AMBER = (233, 143, 35)
CHARRED_WOOD = (34, 26, 19)
STONE_BORDER = (224, 217, 205)

MAX_TITLE_LEN = 30
MAX_SUBTITLE_LEN = 30
MAX_SHORT_DESC_LEN = 80
MAX_FULL_DESC_LEN = 4000
MAX_KEYWORDS_LEN = 100


def load_font(path: Path, size: int) -> ImageFont.FreeTypeFont:
    """Load a TrueType font at the requested pixel size."""
    return ImageFont.truetype(str(path), size=size)


def render_svg(svg_path: Path, *, width: int) -> Image.Image:
    """Rasterize an SVG file preserving its exact aspect ratio for the given width."""
    svg_text = svg_path.read_text(encoding="utf-8")
    png_bytes = resvg_py.svg_to_bytes(svg_string=svg_text, width=width)
    return Image.open(io.BytesIO(png_bytes)).convert("RGBA")


def sync_text_metadata() -> dict[str, Any]:
    """Validate character limits in metadata.yaml and write Fastlane-compatible .txt files."""
    metadata_path = STORE_DIR / "metadata.yaml"
    data: dict[str, Any] = yaml.safe_load(metadata_path.read_text(encoding="utf-8"))

    title: str = data["app"]["name"].strip()
    short_desc: str = data["descriptions"]["short"].strip()
    full_desc: str = data["descriptions"]["long"].strip()
    subtitle: str = data["app"]["subtitle"].strip()
    keywords: str = data["descriptions"]["keywords"].strip()

    assert len(title) <= MAX_TITLE_LEN, (
        f"App name exceeds {MAX_TITLE_LEN} chars: {len(title)}"
    )
    assert len(subtitle) <= MAX_SUBTITLE_LEN, (
        f"Apple subtitle exceeds {MAX_SUBTITLE_LEN} chars: {len(subtitle)}"
    )
    assert len(short_desc) <= MAX_SHORT_DESC_LEN, (
        f"Short description exceeds {MAX_SHORT_DESC_LEN} chars: {len(short_desc)}"
    )
    assert len(full_desc) <= MAX_FULL_DESC_LEN, (
        f"Long description exceeds {MAX_FULL_DESC_LEN} chars: {len(full_desc)}"
    )
    assert len(keywords) <= MAX_KEYWORDS_LEN, (
        f"Apple keywords exceed {MAX_KEYWORDS_LEN} chars: {len(keywords)}"
    )

    ANDROID_EN_US.mkdir(parents=True, exist_ok=True)
    (ANDROID_EN_US / "title.txt").write_text(f"{title}\n", encoding="utf-8")
    (ANDROID_EN_US / "short_description.txt").write_text(
        f"{short_desc}\n", encoding="utf-8"
    )
    (ANDROID_EN_US / "full_description.txt").write_text(
        f"{full_desc}\n", encoding="utf-8"
    )
    return data


def generate_store_icon() -> None:
    """Generate the 512x512 Google Play store icon from camply-icon.svg."""
    size = 512
    mark = render_svg(
        ROOT / "src/frontend/public/branding/camply-icon.svg",
        width=round(size * 0.86),
    )
    canvas = Image.new("RGBA", (size, size), (255, 255, 255, 255))
    x = (size - mark.width) // 2
    y = (size - mark.height) // 2
    canvas.alpha_composite(mark, (x, y))
    IMAGES_DIR.mkdir(parents=True, exist_ok=True)
    canvas.save(IMAGES_DIR / "icon.png", optimize=True)


def generate_feature_graphic() -> None:
    """Generate the 1024x512 Google Play feature graphic using Swiftcurrent Lake & camply mark."""
    width, height = 1024, 512
    hero = Image.open(
        ROOT / "src/frontend/public/images/swiftcurrent-lake-1920.webp"
    ).convert("RGBA")

    # Center-crop hero to 2:1 aspect ratio
    target_ratio = width / height
    src_ratio = hero.width / hero.height
    if src_ratio > target_ratio:
        new_w = round(hero.height * target_ratio)
        left = (hero.width - new_w) // 2
        hero = hero.crop((left, 0, left + new_w, hero.height))
    else:
        new_h = round(hero.width / target_ratio)
        top = round((hero.height - new_h) * 0.42)
        hero = hero.crop((0, top, hero.width, top + new_h))
    hero = hero.resize((width, height), Image.Resampling.LANCZOS)

    # Dark pine-ink vertical gradient scrim for crisp contrast
    scrim = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    scrim_draw = ImageDraw.Draw(scrim)
    for y in range(height):
        alpha = int(155 + 45 * (y / height))
        scrim_draw.line([(0, y), (width, y)], fill=(15, 28, 30, alpha))
    canvas = Image.alpha_composite(hero, scrim)

    # Horizontal dark-mode camply logo centered near top-middle
    logo = render_svg(
        ROOT / "src/frontend/public/branding/camply-horizontal-dark.svg",
        width=490,
    )
    logo_x = (width - logo.width) // 2
    logo_y = 84
    canvas.alpha_composite(logo, (logo_x, logo_y))

    draw = ImageDraw.Draw(canvas)

    # Tagline
    tagline_font = load_font(SERIF_BOLD, 38)
    tagline = "Find campsites at sold-out campgrounds"
    bbox = draw.textbbox((0, 0), tagline, font=tagline_font)
    tw = bbox[2] - bbox[0]
    tagline_y = logo_y + logo.height + 34
    draw.text(
        ((width - tw) // 2, tagline_y), tagline, font=tagline_font, fill=TWILIGHT_CREAM
    )

    # Campfire Amber pill badge
    pill_font = load_font(SANS_BOLD, 21)
    pill_text = "Free & Open Source  ·  25+ Booking Providers"
    pb = draw.textbbox((0, 0), pill_text, font=pill_font)
    pw, ph = pb[2] - pb[0], pb[3] - pb[1]
    pad_x, pad_y = 26, 12
    pill_w = pw + pad_x * 2
    pill_h = ph + pad_y * 2
    pill_x = (width - pill_w) // 2
    pill_y = tagline_y + 72
    draw.rounded_rectangle(
        (pill_x, pill_y, pill_x + pill_w, pill_y + pill_h),
        radius=pill_h // 2,
        fill=CAMPFIRE_AMBER,
    )
    draw.text(
        (pill_x + pad_x, pill_y + pad_y - pb[1]),
        pill_text,
        font=pill_font,
        fill=CHARRED_WOOD,
    )

    IMAGES_DIR.mkdir(parents=True, exist_ok=True)
    canvas.convert("RGB").save(IMAGES_DIR / "featureGraphic.png", optimize=True)


def make_rounded_mask(width: int, height: int, radius: int) -> Image.Image:
    """Create a 4x supersampled antialiased rounded-rectangle alpha mask."""
    scale = 4
    mask = Image.new("L", (width * scale, height * scale), 0)
    draw = ImageDraw.Draw(mask)
    draw.rounded_rectangle(
        (0, 0, width * scale - 1, height * scale - 1),
        radius=radius * scale,
        fill=255,
    )
    return mask.resize((width, height), Image.Resampling.LANCZOS)


def _prepare_screen(
    source_name: str, *, screen_w: int, screen_h: int, inner_radius: int, crop_top: int
) -> Image.Image:
    """Crop, scale, and mask a mobile snapshot for the phone frame."""
    src = Image.open(BASELINES_DIR / source_name).convert("RGBA")
    if crop_top > 0:
        src = src.crop((0, crop_top, src.width, src.height))
    resized_h = round(src.height * (screen_w / src.width))
    src_resized = src.resize((screen_w, resized_h), Image.Resampling.LANCZOS)

    fill_pixel = src_resized.getpixel((0, src_resized.height - 1))
    screen = Image.new("RGBA", (screen_w, screen_h), fill_pixel)
    if src_resized.height >= screen_h:
        screen.paste(src_resized.crop((0, 0, screen_w, screen_h)), (0, 0))
    else:
        screen.paste(src_resized, (0, 0))
    screen.putalpha(make_rounded_mask(screen_w, screen_h, inner_radius))
    return screen


def generate_phone_screenshot(
    *,
    source_name: str,
    output_name: str,
    headline: str,
    subheadline: str,
    dark: bool = False,
    crop_top: int = 0,
) -> None:
    """Frame a mobile snapshot inside a 1080x1920 (9:16) store listing card."""
    canvas_w, canvas_h = 1080, 1920
    bg_color = HEARTH_CHARCOAL if dark else PARCHMENT_CANVAS
    title_color = TWILIGHT_CREAM if dark else PINE_INK
    sub_color = MUTED_SAND if dark else BARK_MUTED
    bezel_color = (48, 43, 39) if dark else (28, 34, 36)

    canvas = Image.new("RGBA", (canvas_w, canvas_h), (*bg_color, 255))
    draw = ImageDraw.Draw(canvas)

    # Top accent bar in Campfire Amber
    bar_w, bar_h = 84, 8
    draw.rounded_rectangle(
        ((canvas_w - bar_w) // 2, 76, (canvas_w + bar_w) // 2, 76 + bar_h),
        radius=4,
        fill=CAMPFIRE_AMBER,
    )

    # Headline & subheadline
    h_font = load_font(SERIF_BOLD, 56)
    hb = draw.textbbox((0, 0), headline, font=h_font)
    draw.text(
        ((canvas_w - (hb[2] - hb[0])) // 2, 114),
        headline,
        font=h_font,
        fill=title_color,
    )

    s_font = load_font(SANS_REGULAR, 34)
    sb = draw.textbbox((0, 0), subheadline, font=s_font)
    draw.text(
        ((canvas_w - (sb[2] - sb[0])) // 2, 196),
        subheadline,
        font=s_font,
        fill=sub_color,
    )

    # Phone frame geometry
    frame_w, frame_h, frame_y, bezel, outer_radius = 840, 1580, 286, 18, 56
    frame_x = (canvas_w - frame_w) // 2

    # Soft drop shadow behind phone frame
    shadow = Image.new("RGBA", (canvas_w, canvas_h), (0, 0, 0, 0))
    ImageDraw.Draw(shadow).rounded_rectangle(
        (frame_x, frame_y + 18, frame_x + frame_w, frame_y + frame_h + 18),
        radius=outer_radius,
        fill=(0, 0, 0, 90 if dark else 48),
    )
    canvas = Image.alpha_composite(
        canvas, shadow.filter(ImageFilter.GaussianBlur(radius=28))
    )

    # Phone outer bezel
    bezel_layer = Image.new("RGBA", (canvas_w, canvas_h), (0, 0, 0, 0))
    ImageDraw.Draw(bezel_layer).rounded_rectangle(
        (frame_x, frame_y, frame_x + frame_w, frame_y + frame_h),
        radius=outer_radius,
        fill=(*bezel_color, 255),
        outline=(75, 68, 62, 255) if dark else (*STONE_BORDER, 255),
        width=2,
    )
    canvas = Image.alpha_composite(canvas, bezel_layer)

    screen = _prepare_screen(
        source_name,
        screen_w=frame_w - bezel * 2,
        screen_h=frame_h - bezel * 2,
        inner_radius=outer_radius - bezel + 4,
        crop_top=crop_top,
    )
    canvas.alpha_composite(screen, (frame_x + bezel, frame_y + bezel))

    SCREENSHOTS_DIR.mkdir(parents=True, exist_ok=True)
    canvas.convert("RGB").save(SCREENSHOTS_DIR / output_name, optimize=True)


def main() -> None:
    """Sync metadata text files and generate all store graphics."""
    sync_text_metadata()
    generate_store_icon()
    generate_feature_graphic()

    screenshots = [
        (
            "dashboard-mobile-light.png",
            "01-my-scans.png",
            "Track sold-out campgrounds",
            "Monitor active scans and spot openings fast",
            False,
            0,
        ),
        (
            "scan-detail-mobile-light.png",
            "02-availability-calendar.png",
            "See every open night",
            "Interactive calendar with direct provider links",
            False,
            510,
        ),
        (
            "scan-detail-grid-mobile-dark.png",
            "03-sites-grid-dark.png",
            "Compare sites at a glance",
            "Filter by RV length, electric hookups & ADA access",
            True,
            520,
        ),
        (
            "scan-form-dialog-mobile-light.png",
            "04-create-scan.png",
            "Match your exact trip",
            "Choose dates, stay length & weekend nights",
            False,
            0,
        ),
        (
            "providers-mobile-light.png",
            "05-providers.png",
            "25+ booking providers",
            "Recreation.gov, ReserveAmerica & state parks",
            False,
            0,
        ),
    ]
    for src_name, out_name, headline, subheadline, dark, crop_top in screenshots:
        generate_phone_screenshot(
            source_name=src_name,
            output_name=out_name,
            headline=headline,
            subheadline=subheadline,
            dark=dark,
            crop_top=crop_top,
        )

    print("Generated all store submission metadata and assets in deploy/store/!")


if __name__ == "__main__":
    main()
