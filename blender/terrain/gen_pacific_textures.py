#!/usr/bin/env python3
"""Generate crisp 256x256 Nearest-filtered retro textures + emissive window/neon
masks for Midnight Relay's Pacific Bay Coast (San Francisco / LA hybrid city).

Outputs to godot_project/assets/textures/pacific_bay/ using numpy + PIL.
"""

import os
import numpy as np
from PIL import Image, ImageDraw

ROOT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
OUT_DIR = os.path.join(ROOT_DIR, "godot_project", "assets", "textures", "pacific_bay")


def _rng(seed: int) -> np.random.Generator:
    return np.random.default_rng(seed)


def _save(name: str, rgb: np.ndarray) -> None:
    arr = np.clip(rgb, 0, 255).astype(np.uint8)
    Image.fromarray(arr, mode="RGB").save(os.path.join(OUT_DIR, name))


def _save_pair(base_name: str, rgb: np.ndarray, emit: np.ndarray) -> None:
    _save(base_name + ".png", rgb)
    _save(base_name + "_emit.png", emit)


def make_noise_surface(seed: int, base_rgb: tuple, spread: float, coarse_div: int = 4) -> np.ndarray:
    rng = _rng(seed)
    n_fine = rng.uniform(-spread, spread, (256, 256, 1))
    n_c = rng.uniform(-spread * 1.2, spread * 1.2, (256 // coarse_div, 256 // coarse_div, 1))
    n_c = np.repeat(np.repeat(n_c, coarse_div, axis=0), coarse_div, axis=1)
    img = np.zeros((256, 256, 3), dtype=np.float32)
    img[:, :, 0] = base_rgb[0]
    img[:, :, 1] = base_rgb[1]
    img[:, :, 2] = base_rgb[2]
    return img + n_fine + n_c


def make_downtown_glass() -> None:
    rng = _rng(101)
    rgb = make_noise_surface(101, (38, 62, 86), 5.0)
    emit = np.zeros_like(rgb)
    # Structural mullions every 32px x 32px, recessed dark reflective bays
    for gy in range(0, 256, 32):
        rgb[gy:gy + 5, :] = (165, 174, 186)
        rgb[gy + 5:gy + 7, :] = (76, 86, 98)
    for gx in range(0, 256, 32):
        rgb[:, gx:gx + 4] = (158, 168, 180)

    # Glass panes inside each 32x32 bay
    for row in range(8):
        for col in range(8):
            y0, x0 = row * 32 + 7, col * 32 + 4
            y1, x1 = (row + 1) * 32, (col + 1) * 32
            warm = rng.random()
            if warm < 0.34:
                tint = (232, 206, 134) if rng.random() < 0.7 else (150, 224, 245)
                rgb[y0:y1, x0:x1] = tint
                emit[y0:y1, x0:x1] = (tint[0] * 0.9, tint[1] * 0.85, tint[2] * 0.7)
            else:
                blue_shade = 72 + int(rng.integers(-12, 22))
                rgb[y0:y1, x0:x1] = (34, blue_shade, min(255, blue_shade + 48))
                rgb[y0:y0 + 3, x0:x1] = (70, blue_shade + 35, min(255, blue_shade + 75))
    _save_pair("tex_pb_downtown_glass", rgb, emit)


def make_artdeco() -> None:
    rng = _rng(102)
    rgb = make_noise_surface(102, (214, 194, 160), 6.0)
    emit = np.zeros_like(rgb)
    # Stone ashlar horizontal bands + fluted vertical pilasters
    for gy in range(0, 256, 32):
        rgb[gy:gy + 4, :] = (182, 160, 128)
    for gx in range(0, 256, 32):
        rgb[:, gx:gx + 6] = (228, 212, 180)
        rgb[:, gx + 6:gx + 8] = (158, 136, 108)
    for row in range(8):
        for col in range(8):
            y0, x0 = row * 32 + 7, col * 32 + 10
            y1, x1 = (row + 1) * 32 - 4, (col + 1) * 32 - 5
            rgb[y0 - 2:y1 + 2, x0 - 2:x1 + 2] = (122, 104, 82)
            if rng.random() < 0.42:
                rgb[y0:y1, x0:x1] = (242, 214, 138)
                emit[y0:y1, x0:x1] = (235, 195, 110)
            else:
                rgb[y0:y1, x0:x1] = (52, 68, 86)
    _save_pair("tex_pb_artdeco", rgb, emit)


def make_neon_shop() -> None:
    rng = _rng(103)
    rgb = make_noise_surface(103, (172, 92, 66), 8.0)
    emit = np.zeros_like(rgb)
    # Upper 2/3 brickwork with crisp windows; lower 1/3 vibrant shopfront + neon band!
    for y in range(0, 176, 8):
        rgb[y:y + 1, :] = (130, 68, 48)
    # Shopfront fascia + neon strip at y=164..186
    rgb[164:186, :] = (24, 24, 34)
    # Neon signage panels (cyan / magenta / warm gold)
    neon_cols = [(40, 245, 255), (255, 64, 185), (255, 198, 52)]
    for b in range(4):
        x0 = b * 64 + 6
        x1 = (b + 1) * 64 - 6
        nc = neon_cols[b % len(neon_cols)]
        rgb[168:182, x0:x1] = nc
        emit[168:182, x0:x1] = nc
    # Ground floor illuminated display windows
    rgb[186:256, :] = (40, 42, 48)
    for col in range(4):
        x0, x1 = col * 64 + 8, (col + 1) * 64 - 8
        if col == 2:
            # Doorway with glowing transom
            rgb[196:254, x0 + 6:x1 - 6] = (64, 38, 28)
            rgb[192:204, x0 + 8:x1 - 8] = (255, 224, 145)
            emit[192:204, x0 + 8:x1 - 8] = (220, 180, 95)
        else:
            rgb[192:242, x0:x1] = (252, 226, 154)
            emit[192:242, x0:x1] = (205, 176, 108)
    # Upper story apartment windows
    for row in range(3):
        for col in range(4):
            y0, x0 = row * 52 + 12, col * 64 + 14
            y1, x1 = y0 + 30, x0 + 36
            rgb[y0 - 3:y1 + 3, x0 - 3:x1 + 3] = (232, 226, 212)
            if rng.random() < 0.45:
                rgb[y0:y1, x0:x1] = (246, 215, 130)
                emit[y0:y1, x0:x1] = (210, 170, 90)
            else:
                rgb[y0:y1, x0:x1] = (46, 60, 78)
            rgb[y0 + 14:y0 + 16, x0:x1] = (225, 220, 208)
            rgb[y0:y1, x0 + 17:x0 + 19] = (225, 220, 208)
    _save_pair("tex_pb_neon_shop", rgb, emit)


def make_victorian(name: str, clap_rgb: tuple, trim_rgb: tuple, seed: int) -> None:
    rng = _rng(seed)
    rgb = make_noise_surface(seed, clap_rgb, 5.0)
    emit = np.zeros_like(rgb)
    # Crisp horizontal clapboard siding shadows every 8px
    for y in range(0, 256, 8):
        rgb[y:y + 2, :] = np.maximum(0, rgb[y:y + 2, :] - 24)
    # Ornate white cornice bands
    for band_y in (0, 82, 168):
        rgb[band_y:band_y + 8, :] = trim_rgb
    # Two rows of classic SF bay windows
    for row_y in (18, 102):
        for col_x in (20, 100, 180):
            x0, x1 = col_x, col_x + 54
            y0, y1 = row_y, row_y + 52
            rgb[y0 - 4:y1 + 4, x0 - 4:x1 + 4] = trim_rgb
            lit = rng.random() < 0.48
            pane = (248, 218, 138) if lit else (48, 62, 80)
            rgb[y0:y1, x0:x1] = pane
            if lit:
                emit[y0:y1, x0:x1] = (220, 184, 102)
            # Window muntins & arch header
            rgb[y0 + 25:y0 + 27, x0:x1] = trim_rgb
            rgb[y0:y1, x0 + 26:x0 + 28] = trim_rgb
    # Ground parlor porch door + warm entry light
    rgb[184:256, 28:78] = trim_rgb
    rgb[190:254, 34:72] = (88, 52, 42)
    rgb[194:220, 40:66] = (250, 216, 134)
    emit[194:220, 40:66] = (220, 182, 95)
    for col_x in (110, 184):
        rgb[184:240, col_x - 4:col_x + 54] = trim_rgb
        rgb[188:236, col_x:col_x + 50] = (248, 220, 146)
        emit[188:236, col_x:col_x + 50] = (196, 164, 96)
    _save_pair(name, rgb, emit)


def make_billboard(name: str, bg: tuple, stripe1: tuple, stripe2: tuple, label_main: str, label_sub: str) -> None:
    im = Image.new("RGB", (256, 256), bg)
    dr = ImageDraw.Draw(im)
    dr.rectangle([6, 6, 249, 249], outline=(245, 240, 225), width=6)
    dr.rectangle([14, 14, 241, 90], fill=stripe1)
    dr.polygon([(14, 165), (241, 130), (241, 241), (14, 241)], fill=stripe2)
    dr.ellipse([172, 24, 224, 76], fill=(255, 218, 92))
    dr.text((28, 38), label_main, fill=(255, 255, 255))
    dr.text((28, 122), label_sub, fill=(255, 244, 190))
    rgb = np.array(im, dtype=np.float32)
    emit = rgb * 0.72
    _save_pair(name, rgb, emit)


def make_environments() -> None:
    # Sun-warmed California beach sand
    sand = make_noise_surface(201, (226, 200, 148), 11.0, coarse_div=8)
    _save("tex_pb_sand.png", sand)

    # Coastal California golden-green hills
    hill = make_noise_surface(202, (124, 142, 74), 14.0, coarse_div=8)
    _save("tex_pb_grass_hill.png", hill)

    # Clean warm concrete sidewalk grid
    sw = make_noise_surface(203, (186, 184, 176), 6.0)
    for y in range(0, 256, 32):
        sw[y:y + 2, :] = (138, 136, 130)
    for x in range(0, 256, 64):
        sw[:, x:x + 2] = (144, 142, 136)
    sw[:, 0:16] = (198, 194, 184)
    _save("tex_pb_sidewalk.png", sw)

    # Parking lot tarmac + crisp white stall stripes
    pk = make_noise_surface(204, (54, 58, 66), 7.0)
    for x in (0, 64, 128, 192):
        pk[24:224, x:x + 5] = (232, 234, 228)
    pk[18:24, :] = (235, 210, 82)
    _save("tex_pb_parking.png", pk)

    # International Orange / Golden Gate riveted steel
    red = make_noise_surface(205, (192, 62, 42), 6.0)
    for y in range(0, 256, 32):
        red[y:y + 3, :] = (140, 42, 28)
    for x in range(0, 256, 32):
        red[:, x:x + 3] = (212, 82, 58)
    _save("tex_pb_bridge_red.png", red)

    # Coastal Red-and-White striped lighthouse
    lh = make_noise_surface(206, (242, 238, 230), 4.0)
    lh[64:128, :] = (198, 44, 36)
    lh[176:232, :] = (198, 44, 36)
    _save("tex_pb_lighthouse.png", lh)

    # Weathered Marina pier wood planks
    pier = make_noise_surface(207, (142, 114, 86), 9.0, coarse_div=8)
    for y in range(0, 256, 16):
        pier[y:y + 2, :] = (84, 66, 48)
    _save("tex_pb_pier_wood.png", pier)

    # Palm trunk & fronds
    bark = make_noise_surface(208, (118, 92, 68), 8.0)
    for y in range(0, 256, 18):
        bark[y:y + 4, :] = (82, 62, 44)
    _save("tex_pb_palm_bark.png", bark)

    leaf = make_noise_surface(209, (52, 134, 62), 10.0, coarse_div=8)
    for y in range(0, 256, 16):
        leaf[y:y + 2, :] = (36, 98, 44)
    _save("tex_pb_palm_leaf.png", leaf)


def main() -> None:
    os.makedirs(OUT_DIR, exist_ok=True)
    make_downtown_glass()
    make_artdeco()
    make_neon_shop()
    make_victorian("tex_pb_victorian_coral", (222, 118, 102), (246, 240, 228), 110)
    make_victorian("tex_pb_victorian_teal", (86, 168, 174), (246, 242, 232), 111)
    make_victorian("tex_pb_victorian_yellow", (228, 188, 92), (248, 244, 232), 112)
    make_victorian("tex_pb_victorian_cream", (234, 224, 198), (192, 112, 88), 113)
    make_victorian("tex_pb_victorian_lavender", (156, 142, 198), (246, 242, 236), 114)
    make_billboard("tex_pb_billboard_1", (24, 34, 68), (218, 72, 118), (38, 172, 196), "PACIFIC BAY FM 98.5", "CRUISE ALL NIGHT -> LIGHTHOUSE")
    make_billboard("tex_pb_billboard_2", (36, 24, 52), (235, 128, 48), (64, 120, 186), "SUNSET BOULEVARD", "OCEAN OVERLOOK PARKING AHEAD")
    make_environments()
    files = sorted(os.listdir(OUT_DIR))
    print(f"[pacific_textures] Generated {len(files)} PNG textures -> {OUT_DIR}")


if __name__ == "__main__":
    main()
