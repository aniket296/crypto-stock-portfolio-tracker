"""Programmatic multi-resolution icon generator for Cryptocurrency & Stock Portfolio Local Tracker.

Draws a Deep Midnight-Indigo (#0A0E1A) rounded privacy-shield emblem with
Electric Emerald (#10B981) and Warm Amber (#F59E0B) financial candlesticks
and saves multi-resolution sizes (16, 32, 48, 256) to assets/app_icon.ico.
"""

from __future__ import annotations

from pathlib import Path
from PIL import Image, ImageDraw


BG_INDIGO = (10, 14, 26, 255)        # #0A0E1A
PANEL_INDIGO = (19, 26, 46, 255)     # #131A2E
BORDER_BLUE = (35, 48, 82, 255)      # #233052
EMERALD = (16, 185, 129, 255)        # #10B981
AMBER = (245, 158, 11, 255)          # #F59E0B
PERIWINKLE = (96, 165, 250, 255)     # #60A5FA
ROSE = (244, 63, 94, 255)            # #F43F5E
WHITE_SOFT = (248, 250, 252, 255)    # #F8FAFC


def render_icon(size: int = 256) -> Image.Image:
    """Render a crisp anti-aliased icon at the given square resolution."""
    scale = 4
    canvas_size = size * scale
    img = Image.new("RGBA", (canvas_size, canvas_size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    pad = int(canvas_size * 0.05)
    radius = int(canvas_size * 0.22)

    # Outer Midnight-Indigo rounded square background
    draw.rounded_rectangle(
        [pad, pad, canvas_size - pad, canvas_size - pad],
        radius=radius,
        fill=BG_INDIGO,
        outline=BORDER_BLUE,
        width=max(2, int(canvas_size * 0.025)),
    )

    # Subtle inner privacy shield polygon
    cx = canvas_size // 2
    shield_top = int(canvas_size * 0.14)
    shield_mid = int(canvas_size * 0.56)
    shield_bot = int(canvas_size * 0.88)
    shield_left = int(canvas_size * 0.18)
    shield_right = int(canvas_size * 0.82)

    shield_pts = [
        (cx, shield_top),
        (shield_right, int(canvas_size * 0.23)),
        (shield_right, shield_mid),
        (cx, shield_bot),
        (shield_left, shield_mid),
        (shield_left, int(canvas_size * 0.23)),
    ]
    draw.polygon(shield_pts, fill=PANEL_INDIGO)
    draw.line(
        shield_pts + [shield_pts[0]],
        fill=PERIWINKLE,
        width=max(2, int(canvas_size * 0.018)),
        joint="curve",
    )

    # Draw 4 financial candlesticks inside the shield (Amber crypto + Emerald bullish equities)
    candles = [
        # (x_frac, wick_top, body_top, body_bot, wick_bot, color)
        (0.32, 0.44, 0.50, 0.65, 0.72, AMBER),
        (0.44, 0.37, 0.43, 0.59, 0.66, EMERALD),
        (0.56, 0.34, 0.41, 0.52, 0.60, AMBER),
        (0.68, 0.27, 0.33, 0.54, 0.62, EMERALD),
    ]
    body_half_w = int(canvas_size * 0.040)
    wick_w = max(2, int(canvas_size * 0.014))

    for x_f, wt_f, bt_f, bb_f, wb_f, color in candles:
        x = int(canvas_size * x_f)
        draw.line(
            [(x, int(canvas_size * wt_f)), (x, int(canvas_size * wb_f))],
            fill=color,
            width=wick_w,
        )
        draw.rounded_rectangle(
            [
                x - body_half_w,
                int(canvas_size * bt_f),
                x + body_half_w,
                int(canvas_size * bb_f),
            ],
            radius=max(2, int(canvas_size * 0.012)),
            fill=color,
        )

    # Ascending trend accent line across the candlesticks
    trend_pts = [
        (int(canvas_size * 0.28), int(canvas_size * 0.68)),
        (int(canvas_size * 0.44), int(canvas_size * 0.53)),
        (int(canvas_size * 0.56), int(canvas_size * 0.47)),
        (int(canvas_size * 0.72), int(canvas_size * 0.30)),
    ]
    draw.line(
        trend_pts,
        fill=WHITE_SOFT,
        width=max(2, int(canvas_size * 0.018)),
        joint="curve",
    )

    # Bright emerald highlight dot at peak
    px, py = trend_pts[-1]
    dot_r = max(3, int(canvas_size * 0.028))
    draw.ellipse(
        [px - dot_r, py - dot_r, px + dot_r, py + dot_r],
        fill=EMERALD,
        outline=WHITE_SOFT,
        width=max(1, int(canvas_size * 0.008)),
    )

    return img.resize((size, size), Image.Resampling.LANCZOS)


def generate_icon(output_path: Path | None = None) -> Path:
    """Generate assets/app_icon.ico containing 16, 32, 48, and 256px layers."""
    if output_path is None:
        project_root = Path(__file__).resolve().parent.parent
        output_path = project_root / "assets" / "app_icon.ico"

    output_path.parent.mkdir(parents=True, exist_ok=True)
    sizes = [16, 32, 48, 256]
    base = render_icon(256)
    base.save(
        output_path,
        format="ICO",
        sizes=[(s, s) for s in sizes],
    )
    return output_path


if __name__ == "__main__":
    saved = generate_icon()
    print(f"Generated icon at: {saved} ({saved.stat().st_size} bytes)")
