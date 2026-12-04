#!/usr/bin/env python3
"""Generate Midnight Relay launcher icons, adaptive Android icons, boot splash, and Play Store banner."""

import math
import os
from PIL import Image, ImageDraw, ImageFilter, ImageFont

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
BRAND_DIR = os.path.join(ROOT, "godot_project", "assets", "branding")
STORE_DIR = os.path.join(ROOT, "docs", "store_assets")


def load_font(size: int, bold: bool = True) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    candidates = [
        "/System/Library/Fonts/Supplemental/Futura.ttc",
        "/System/Library/Fonts/Supplemental/Arial Bold.ttf" if bold else "/System/Library/Fonts/Supplemental/Arial.ttf",
        "/System/Library/Fonts/HelveticaNeue.ttc",
        "/System/Library/Fonts/Helvetica.ttc",
    ]
    for path in candidates:
        if os.path.exists(path):
            try:
                return ImageFont.truetype(path, size=size)
            except OSError:
                pass
    return ImageFont.load_default()


def make_sky_gradient(w: int, h: int) -> Image.Image:
    """Create coastal Golden Hour -> twilight vertical sky gradient."""
    img = Image.new("RGBA", (w, h))
    px = img.load()
    stops = [
        (0.00, (12, 18, 38)),
        (0.32, (28, 34, 68)),
        (0.56, (108, 48, 88)),
        (0.76, (218, 102, 74)),
        (1.00, (245, 168, 92)),
    ]
    for y in range(h):
        t = y / max(1, h - 1)
        c0, c1 = stops[0], stops[-1]
        for i in range(len(stops) - 1):
            if stops[i][0] <= t <= stops[i + 1][0]:
                c0, c1 = stops[i], stops[i + 1]
                break
        span = max(1e-5, c1[0] - c0[0])
        u = (t - c0[0]) / span
        r = int(c0[1][0] + (c1[1][0] - c0[1][0]) * u)
        g = int(c0[1][1] + (c1[1][1] - c0[1][1]) * u)
        b = int(c0[1][2] + (c1[1][2] - c0[1][2]) * u)
        for x in range(w):
            px[x, y] = (r, g, b, 255)
    return img


def draw_sun_and_palms(canvas: Image.Image, cx: float, cy: float, sun_r: float, horizon_y: float) -> None:
    """Draw retro striped coastal sun + silhouetted palm trees."""
    glow = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
    gd = ImageDraw.Draw(glow)
    gd.ellipse(
        [cx - sun_r * 1.45, cy - sun_r * 1.45, cx + sun_r * 1.45, cy + sun_r * 1.45],
        fill=(255, 148, 86, 85),
    )
    glow = glow.filter(ImageFilter.GaussianBlur(max(4, int(sun_r * 0.25))))
    canvas.alpha_composite(glow)

    sun = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
    sd = ImageDraw.Draw(sun)
    # Two-tone golden-to-coral sun disc clipped to a horizontal horizon band
    sd.ellipse([cx - sun_r, cy - sun_r, cx + sun_r, cy + sun_r], fill=(255, 206, 104, 255))
    lower_band = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
    ld = ImageDraw.Draw(lower_band)
    ld.ellipse([cx - sun_r, cy - sun_r, cx + sun_r, cy + sun_r], fill=(248, 120, 74, 255))
    ld.rectangle([0, 0, canvas.width, cy + sun_r * 0.14], fill=(0, 0, 0, 0))
    sun.alpha_composite(lower_band)
    sd = ImageDraw.Draw(sun)
    # Retro horizontal scanline cutouts across bottom half of sun
    for k in range(4):
        band_y = cy + sun_r * (0.22 + k * 0.18)
        band_h = sun_r * (0.04 + k * 0.025)
        sd.rectangle([cx - sun_r - 2, band_y, cx + sun_r + 2, band_y + band_h], fill=(0, 0, 0, 0))
    # Clip cleanly below horizon
    sd.rectangle([0, horizon_y, canvas.width, canvas.height], fill=(0, 0, 0, 0))
    canvas.alpha_composite(sun)


def draw_palm(draw: ImageDraw.ImageDraw, base_x: float, base_y: float, h: float, lean: float, col=(18, 22, 36, 255)) -> None:
    pts = []
    segs = 8
    for i in range(segs + 1):
        t = i / segs
        x = base_x + lean * (t * t) * h * 0.35
        y = base_y - t * h
        pts.append((x, y))
    for i in range(segs):
        w = max(2, int((1.0 - i / segs) * h * 0.055 + 2))
        draw.line([pts[i], pts[i + 1]], fill=col, width=w)
    top_x, top_y = pts[-1]
    for ang_deg in (-155, -125, -45, -15, 25, 165):
        rad = math.radians(ang_deg)
        frond_len = h * 0.36
        ex = top_x + math.cos(rad) * frond_len
        ey = top_y + math.sin(rad) * frond_len + frond_len * 0.16
        mx = top_x + math.cos(rad) * frond_len * 0.52
        my = top_y + math.sin(rad) * frond_len * 0.42 - h * 0.04
        draw.polygon([(top_x, top_y), (mx, my), (ex, ey), (mx, my + h * 0.06)], fill=col)


def draw_highway_and_ocean(canvas: Image.Image, horizon_y: float, vp_x: float, scale: float) -> None:
    d = ImageDraw.Draw(canvas, "RGBA")
    w, h = canvas.size
    # Deep twilight sea band right below horizon
    d.rectangle([0, horizon_y, w, h], fill=(16, 24, 44, 255))
    # Water shimmer lines near horizon
    for row in range(6):
        yy = horizon_y + (row + 1) * max(3, int(6 * scale))
        span = (130 - row * 16) * scale
        d.line([(vp_x - span, yy), (vp_x + span, yy)], fill=(255, 178, 108, 125 - row * 14), width=max(1, int(2 * scale)))

    # Asphalt highway perspective trapezoid
    road_bot_half = w * 0.56
    road_top_half = 22.0 * scale
    road_poly = [
        (vp_x - road_top_half, horizon_y),
        (vp_x + road_top_half, horizon_y),
        (vp_x + road_bot_half, h),
        (vp_x - road_bot_half, h),
    ]
    d.polygon(road_poly, fill=(24, 28, 42, 255))
    # Glowing cyan edge lines
    d.line([(vp_x - road_top_half, horizon_y), (vp_x - road_bot_half * 0.88, h)], fill=(70, 224, 255, 210), width=max(2, int(3 * scale)))
    d.line([(vp_x + road_top_half, horizon_y), (vp_x + road_bot_half * 0.88, h)], fill=(70, 224, 255, 210), width=max(2, int(3 * scale)))
    # Double amber centerline perspective dashes
    for offset in (-2.5 * scale, 2.5 * scale):
        d.line([(vp_x + offset * 0.4, horizon_y + 4 * scale), (vp_x + offset * 2.2, h)], fill=(246, 188, 72, 220), width=max(1, int(2 * scale)))


def draw_coupe_emblem(canvas: Image.Image, cx: float, cy: float, s: float) -> None:
    """Draw stylized rear-3/4 Crimson Sports Coupe emblem with glowing tail-lights & teal drift streak."""
    layer = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(layer, "RGBA")

    # Cyan/teal neon drift trail behind rear tires
    d.polygon([
        (cx - 125 * s, cy + 44 * s),
        (cx - 52 * s, cy + 32 * s),
        (cx - 48 * s, cy + 42 * s),
        (cx - 138 * s, cy + 62 * s),
    ], fill=(64, 236, 232, 165))
    d.polygon([
        (cx + 38 * s, cy + 36 * s),
        (cx + 128 * s, cy + 56 * s),
        (cx + 114 * s, cy + 66 * s),
        (cx + 34 * s, cy + 45 * s),
    ], fill=(64, 236, 232, 145))

    # Drop shadow under coupe
    d.ellipse([cx - 102 * s, cy + 20 * s, cx + 102 * s, cy + 56 * s], fill=(6, 8, 14, 210))

    # Wide rear wheels
    d.rounded_rectangle([cx - 88 * s, cy + 8 * s, cx - 52 * s, cy + 44 * s], radius=max(2, int(7 * s)), fill=(16, 18, 24, 255))
    d.rounded_rectangle([cx + 52 * s, cy + 8 * s, cx + 88 * s, cy + 44 * s], radius=max(2, int(7 * s)), fill=(16, 18, 24, 255))

    # Sculpted Crimson fastback lower body
    body_poly = [
        (cx - 94 * s, cy + 22 * s),
        (cx - 90 * s, cy - 6 * s),
        (cx - 66 * s, cy - 18 * s),
        (cx + 66 * s, cy - 18 * s),
        (cx + 90 * s, cy - 6 * s),
        (cx + 94 * s, cy + 22 * s),
        (cx + 76 * s, cy + 32 * s),
        (cx - 76 * s, cy + 32 * s),
    ]
    d.polygon(body_poly, fill=(198, 42, 46, 255))
    # Rear bumper dark diffuser
    d.rounded_rectangle([cx - 64 * s, cy + 16 * s, cx + 64 * s, cy + 34 * s], radius=max(2, int(5 * s)), fill=(28, 32, 44, 255))

    # Roof & fastback cabin glass
    roof_poly = [
        (cx - 62 * s, cy - 16 * s),
        (cx - 42 * s, cy - 48 * s),
        (cx + 42 * s, cy - 48 * s),
        (cx + 62 * s, cy - 16 * s),
    ]
    d.polygon(roof_poly, fill=(168, 34, 38, 255))
    glass_poly = [
        (cx - 48 * s, cy - 18 * s),
        (cx - 35 * s, cy - 42 * s),
        (cx + 35 * s, cy - 42 * s),
        (cx + 48 * s, cy - 18 * s),
    ]
    d.polygon(glass_poly, fill=(24, 36, 58, 255))
    # Golden sunset roof highlight strip
    d.line([(cx - 34 * s, cy - 42 * s), (cx + 34 * s, cy - 42 * s)], fill=(255, 198, 128, 210), width=max(2, int(3 * s)))

    # Glowing twin amber-crimson tail light bars + center brake bar
    for sx in (-1, 1):
        lx0 = cx + sx * 44 * s - (26 * s if sx < 0 else 0)
        lx1 = lx0 + 26 * s
        d.rounded_rectangle([lx0, cy - 6 * s, lx1, cy + 6 * s], radius=max(1, int(3 * s)), fill=(255, 86, 52, 255))
        d.rounded_rectangle([lx0 + 4 * s, cy - 3 * s, lx1 - 4 * s, cy + 3 * s], radius=max(1, int(2 * s)), fill=(255, 212, 120, 255))
    d.rectangle([cx - 24 * s, cy - 17 * s, cx + 24 * s, cy - 13 * s], fill=(255, 76, 60, 235))

    # Subtle license plate & dual chrome exhausts
    d.rounded_rectangle([cx - 16 * s, cy + 4 * s, cx + 16 * s, cy + 16 * s], radius=max(1, int(2 * s)), fill=(224, 228, 236, 255))
    for sx in (-1, 1):
        ex_x = cx + sx * 42 * s
        d.ellipse([ex_x - 6 * s, cy + 22 * s, ex_x + 6 * s, cy + 32 * s], fill=(168, 178, 194, 255))

    canvas.alpha_composite(layer)


def build_app_icon() -> None:
    sz = 512
    img = make_sky_gradient(sz, sz)
    horizon_y = 290.0
    draw_sun_and_palms(img, 256.0, 224.0, 124.0, horizon_y)
    draw_highway_and_ocean(img, horizon_y, 256.0, 1.35)
    d = ImageDraw.Draw(img, "RGBA")
    draw_palm(d, 74.0, 294.0, 138.0, -0.55)
    draw_palm(d, 438.0, 294.0, 138.0, 0.55)
    draw_coupe_emblem(img, 256.0, 358.0, 1.32)
    # Crisp rounded-edge dark navy frame accent
    d.rectangle([0, 0, sz - 1, sz - 1], outline=(58, 216, 240, 110), width=6)
    img.save(os.path.join(BRAND_DIR, "app_icon_512.png"))


def build_adaptive_layers() -> None:
    sz = 432
    bg = make_sky_gradient(sz, sz)
    draw_sun_and_palms(bg, 216.0, 186.0, 92.0, 244.0)
    draw_highway_and_ocean(bg, 244.0, 216.0, 1.05)
    d_bg = ImageDraw.Draw(bg, "RGBA")
    draw_palm(d_bg, 76.0, 246.0, 108.0, -0.5)
    draw_palm(d_bg, 356.0, 246.0, 108.0, 0.5)
    bg.save(os.path.join(BRAND_DIR, "android_adaptive_bg.png"))

    # Adaptive FG keeps clean coupe emblem in inner safe circle over adaptive BG sunset
    fg = Image.new("RGBA", (sz, sz), (0, 0, 0, 0))
    draw_coupe_emblem(fg, 216.0, 242.0, 0.94)
    fg.save(os.path.join(BRAND_DIR, "android_adaptive_fg.png"))


def draw_centered_text(draw: ImageDraw.ImageDraw, text: str, cx: float, y: float, font, fill, shadow=(6, 8, 16, 220)) -> None:
    bbox = draw.textbbox((0, 0), text, font=font)
    tw = bbox[2] - bbox[0]
    tx = cx - tw * 0.5
    draw.text((tx + 3, y + 3), text, font=font, fill=shadow)
    draw.text((tx, y), text, font=font, fill=fill)


def build_boot_splash() -> None:
    w, h = 1280, 720
    img = make_sky_gradient(w, h)
    horizon_y = 468.0
    draw_sun_and_palms(img, 640.0, 362.0, 148.0, horizon_y)
    draw_highway_and_ocean(img, horizon_y, 640.0, 1.65)
    d = ImageDraw.Draw(img, "RGBA")
    draw_palm(d, 210.0, 470.0, 205.0, -0.55)
    draw_palm(d, 1070.0, 470.0, 205.0, 0.55)
    draw_coupe_emblem(img, 640.0, 548.0, 1.50)

    title_font = load_font(74, bold=True)
    sub_font = load_font(23, bold=True)
    draw_centered_text(d, "MIDNIGHT RELAY", 640.0, 54.0, title_font, (250, 248, 242, 255))
    draw_centered_text(d, "PACIFIC BAY COASTAL CRUISER  •  MOBILE BETA", 640.0, 140.0, sub_font, (108, 236, 248, 255))
    img.save(os.path.join(BRAND_DIR, "boot_splash.png"))


def build_feature_graphic() -> None:
    w, h = 1024, 500
    img = make_sky_gradient(w, h)
    horizon_y = 310.0
    draw_sun_and_palms(img, 720.0, 228.0, 126.0, horizon_y)
    draw_highway_and_ocean(img, horizon_y, 720.0, 1.25)
    d = ImageDraw.Draw(img, "RGBA")
    draw_palm(d, 492.0, 314.0, 155.0, -0.45)
    draw_palm(d, 938.0, 314.0, 165.0, 0.55)
    draw_coupe_emblem(img, 718.0, 358.0, 1.28)

    # Left dark frosted editorial card for clean Play Store typography
    d.rounded_rectangle([42, 74, 488, 424], radius=24, fill=(10, 16, 30, 214), outline=(72, 228, 255, 165), width=2)
    h1_font = load_font(46, bold=True)
    h2_font = load_font(21, bold=True)
    body_font = load_font(18, bold=False)
    d.text((74, 114), "MIDNIGHT\nRELAY", font=h1_font, fill=(252, 248, 240, 255), spacing=6)
    d.text((74, 236), "COASTAL DRIVING SANCTUARY", font=h2_font, fill=(76, 234, 246, 255))
    d.text((74, 280), "Smooth GT drifting, multi-touch\ncontrols, coastal traffic & on-foot\nPacific Bay exploration.", font=body_font, fill=(214, 224, 238, 245), spacing=6)
    img.save(os.path.join(STORE_DIR, "feature_graphic_1024x500.png"))


def main() -> None:
    os.makedirs(BRAND_DIR, exist_ok=True)
    os.makedirs(STORE_DIR, exist_ok=True)
    build_app_icon()
    build_adaptive_layers()
    build_boot_splash()
    build_feature_graphic()
    print("STORE_ASSETS_GENERATED")


if __name__ == "__main__":
    main()
