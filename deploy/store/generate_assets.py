"""Generate Google Play / App Store submission assets from canonical branding and snapshots.

Run from the repository root:
    uv run --with pillow --with resvg-py --with pyyaml --with fonttools --with brotli \
        python deploy/store/generate_assets.py
"""

from __future__ import annotations

import io
from functools import lru_cache
from pathlib import Path
from typing import Any

import resvg_py
import yaml
from fontTools.ttLib import TTFont
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[2]
STORE_DIR = ROOT / "deploy" / "store"
ANDROID_EN_US = STORE_DIR / "android" / "en-US"
IMAGES_DIR = ANDROID_EN_US / "images"
SCREENSHOTS_DIR = IMAGES_DIR / "phoneScreenshots"
BASELINES_DIR = ROOT / "tests" / "frontend" / "snapshots" / "baselines"

BITTER_WOFF2 = ROOT / "src" / "frontend" / "fonts" / "bitter-latin.woff2"
SOURCE_SANS_WOFF2 = ROOT / "src" / "frontend" / "fonts" / "source-sans-3-latin.woff2"

# Camply "Trailhead Field Guide" palette (from docs/DESIGN.md)
PARCHMENT_CANVAS = (249, 245, 238)
PINE_INK = (19, 38, 42)
BARK_MUTED = (120, 108, 94)
HEARTH_CHARCOAL = (27, 23, 20)
TWILIGHT_CREAM = (242, 237, 229)
MUTED_SAND = (182, 173, 162)
CAMPFIRE_AMBER = (233, 143, 35)
STONE_BORDER = (224, 217, 205)

MAX_TITLE_LEN = 30
MAX_SUBTITLE_LEN = 30
MAX_SHORT_DESC_LEN = 80
MAX_FULL_DESC_LEN = 4000
MAX_KEYWORDS_LEN = 100


@lru_cache(maxsize=4)
def _woff2_to_ttf_bytes(path: Path) -> bytes:
    """Decode a bundled WOFF2 variable font into raw TTF bytes in memory."""
    tt = TTFont(path)
    tt.flavor = None
    buf = io.BytesIO()
    tt.save(buf)
    return buf.getvalue()


def load_font(path: Path, *, size: int, weight: int) -> ImageFont.FreeTypeFont:
    """Load a bundled Camply variable font at the requested pixel size and weight."""
    font = ImageFont.truetype(io.BytesIO(_woff2_to_ttf_bytes(path)), size=size)
    font.set_variation_by_axes([weight])
    return font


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
    """Generate the 1024x512 Google Play feature graphic in Camply's Trailhead Field Guide palette."""
    width, height = 1024, 512
    canvas = Image.new("RGBA", (width, height), (*PINE_INK, 255))
    draw = ImageDraw.Draw(canvas)

    # Left-aligned editorial typography using Camply's bundled Bitter + Source Sans 3
    left_x = 76
    headline_font = load_font(BITTER_WOFF2, size=60, weight=700)
    sub_font = load_font(SOURCE_SANS_WOFF2, size=24, weight=400)
    line_height = 70

    # Reuse the homepage headline treatment: "Find Campsites at [Sold-Out] Campgrounds"
    top_y = 112
    draw.text(
        (left_x, top_y), "Find Campsites", font=headline_font, fill=TWILIGHT_CREAM
    )

    line2_y = top_y + line_height
    prefix = "at "
    prefix_w = draw.textlength(prefix, font=headline_font)
    draw.text((left_x, line2_y), prefix, font=headline_font, fill=TWILIGHT_CREAM)
    draw.text(
        (left_x + prefix_w, line2_y),
        "Sold-Out",
        font=headline_font,
        fill=CAMPFIRE_AMBER,
    )

    line3_y = line2_y + line_height
    draw.text((left_x, line3_y), "Campgrounds", font=headline_font, fill=TWILIGHT_CREAM)

    # Subline directly from README / Home copy
    sub_y = line3_y + line_height + 24
    draw.text(
        (left_x, sub_y),
        "camply, the campsite finder. Free and open source.",
        font=sub_font,
        fill=(214, 210, 202),
    )

    # Right column: crisp camply-icon-dark.svg mark
    mark = render_svg(
        ROOT / "src/frontend/public/branding/camply-icon-dark.svg",
        width=364,
    )
    mark_x = width - mark.width - 68
    mark_y = (height - mark.height) // 2
    canvas.alpha_composite(mark, (mark_x, mark_y))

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


def _wrap_text(
    draw: ImageDraw.ImageDraw,
    text: str,
    *,
    font: ImageFont.FreeTypeFont,
    max_width: int,
) -> list[str]:
    """Wrap prose to fit cleanly within max_width pixels."""
    words = text.split()
    lines: list[str] = []
    current = ""
    for word in words:
        candidate = f"{current} {word}".strip()
        if draw.textlength(candidate, font=font) <= max_width or not current:
            current = candidate
        else:
            lines.append(current)
            current = word
    if current:
        lines.append(current)
    return lines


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
    bezel_color = (42, 37, 33) if dark else (24, 34, 36)
    border_color = (72, 65, 58, 255) if dark else (*STONE_BORDER, 255)

    canvas = Image.new("RGBA", (canvas_w, canvas_h), (*bg_color, 255))
    draw = ImageDraw.Draw(canvas)

    frame_w, frame_h, bezel, outer_radius = 860, 1520, 16, 52
    frame_x = (canvas_w - frame_w) // 2

    # Left-aligned Bitter + Source Sans 3 header aligned with the phone frame
    h_font = load_font(BITTER_WOFF2, size=54, weight=700)
    s_font = load_font(SOURCE_SANS_WOFF2, size=31, weight=400)

    head_y = 96
    draw.text((frame_x, head_y), headline, font=h_font, fill=title_color)

    sub_lines = _wrap_text(draw, subheadline, font=s_font, max_width=frame_w)
    sub_y = head_y + 74
    for idx, line in enumerate(sub_lines):
        draw.text((frame_x, sub_y + idx * 42), line, font=s_font, fill=sub_color)

    frame_y = sub_y + len(sub_lines) * 42 + 44

    # Clean border-before-shadow device frame (no ghost shadow stacking)
    bezel_layer = Image.new("RGBA", (canvas_w, canvas_h), (0, 0, 0, 0))
    ImageDraw.Draw(bezel_layer).rounded_rectangle(
        (frame_x, frame_y, frame_x + frame_w, frame_y + frame_h),
        radius=outer_radius,
        fill=(*bezel_color, 255),
        outline=border_color,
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
            "Monitor sold-out campgrounds",
            "camply checks for cancellations and alerts you when sites open.",
            False,
            0,
        ),
        (
            "scan-detail-mobile-light.png",
            "02-availability-calendar.png",
            "Book with the campground",
            "See which sites and nights opened up, then reserve on the provider's site.",
            False,
            510,
        ),
        (
            "scan-detail-grid-mobile-dark.png",
            "03-sites-grid-dark.png",
            "See open sites at a glance",
            "Filter for electric hookups, accessibility, or RV length.",
            True,
            520,
        ),
        (
            "scan-form-dialog-mobile-light.png",
            "04-create-scan.png",
            "Scan for the nights you can go",
            "Watch one campground or several in a recreation area with a minimum stay.",
            False,
            0,
        ),
        (
            "providers-mobile-light.png",
            "05-providers.png",
            "Free and open source",
            "Search Recreation.gov, ReserveAmerica, and 25+ park systems—always free.",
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
