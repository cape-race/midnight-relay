#!/usr/bin/env python3
"""Generate crisp early-2000s PS2 / GTA-style retro pixel textures (256x256 PNG)
for Downtown St. John's using pure Python stdlib + numpy.

Writes textures to godot_project/assets/textures/st_johns/ and a contact sheet
to the scratch folder for visual inspection.
"""

import os
import struct
import zlib
import numpy as np

ROOT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
TEX_DIR = os.path.join(ROOT_DIR, "godot_project", "assets", "textures", "st_johns")
CONTACT_PATH = os.path.join(os.environ.get("TMPDIR", "/tmp"), "midnight_relay_scratch", "texture_contact_sheet.png")

W = 256
H = 256


def save_png_rgb(path, arr):
    """Write an HxWx3 uint8 numpy array to PNG (pure stdlib zlib)."""
    h, w, _ = arr.shape
    raw = b"".join(b"\x00" + arr[y].tobytes() for y in range(h))

    def chunk(tag, data):
        crc = zlib.crc32(tag + data) & 0xFFFFFFFF
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", crc)

    ihdr = struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)
    idat = zlib.compress(raw, level=6)
    with open(path, "wb") as f:
        f.write(b"\x89PNG\r\n\x1a\n")
        f.write(chunk(b"IHDR", ihdr))
        f.write(chunk(b"IDAT", idat))
        f.write(chunk(b"IEND", b""))


def rect(img, y0, y1, x0, x1, color):
    img[max(0, y0):min(img.shape[0], y1), max(0, x0):min(img.shape[1], x1)] = color


def hline(img, y, x0, x1, color, thick=1):
    rect(img, y, y + thick, x0, x1, color)


def vline(img, x, y0, y1, color, thick=1):
    rect(img, y0, y1, x, x + thick, color)


def add_grain(img, rng, amp=7):
    noise = rng.integers(-amp, amp + 1, size=(img.shape[0], img.shape[1], 1), dtype=np.int16)
    return np.clip(img.astype(np.int16) + noise, 0, 255).astype(np.uint8)


def _draw_window_2over2(img, y0, x0, w, h, frame_col, glass_col, sill_col, lit=False):
    # Outer white/stone frame
    rect(img, y0, y0 + h, x0, x0 + w, frame_col)
    # Recessed glass pane
    pane = np.array([250, 206, 128], dtype=np.uint8) if lit else np.array(glass_col, dtype=np.uint8)
    rect(img, y0 + 3, y0 + h - 4, x0 + 3, x0 + w - 3, pane)
    if lit:
        # Warm subtle interior blind/highlight
        rect(img, y0 + 3, y0 + 9, x0 + 4, x0 + w - 4, [215, 162, 92])
    else:
        # Retro diagonal sky reflection streak
        for k in range(3, min(w - 6, h - 7)):
            if x0 + k < img.shape[1] and y0 + k < img.shape[0]:
                img[y0 + 3 + k // 2, x0 + 3 + k] = np.clip(pane.astype(np.int16) + 28, 0, 255)
    # Mullions (cross bars)
    hline(img, y0 + h // 2, x0 + 2, x0 + w - 2, frame_col, 2)
    vline(img, x0 + w // 2 - 1, y0 + 2, y0 + h - 2, frame_col, 2)
    # Bottom projecting sill
    rect(img, y0 + h - 3, y0 + h + 2, x0 - 2, x0 + w + 2, sill_col)


def make_asphalt(rng):
    # UV across road width U in [0,1] from left shoulder to right shoulder, V repeats along length
    img = np.full((H, W, 3), [46, 48, 53], dtype=np.uint8)
    # Subtle lane tire wear tracks in both lanes
    xs = np.arange(W, dtype=np.float32)
    u = xs / float(W)
    wear = (
        np.exp(-((u - 0.23) ** 2) / 0.0025)
        + np.exp(-((u - 0.37) ** 2) / 0.0025)
        + np.exp(-((u - 0.63) ** 2) / 0.0025)
        + np.exp(-((u - 0.77) ** 2) / 0.0025)
    )
    img = np.clip(img.astype(np.float32) - wear[None, :, None] * 8.0, 0, 255).astype(np.uint8)
    # Edge curb drainage gutter darkening
    img[:, :8] = np.clip(img[:, :8].astype(np.int16) - 10, 0, 255).astype(np.uint8)
    img[:, -8:] = np.clip(img[:, -8:].astype(np.int16) - 10, 0, 255).astype(np.uint8)
    # Crisp edge white stripes at U ~ 4% & 96%
    rect(img, 0, H, 10, 14, [186, 188, 184])
    rect(img, 0, H, W - 14, W - 10, [186, 188, 184])
    # Center dashed or solid yellow? Keep crisp grain only on asphalt & edge lines so center markings layer cleanly
    # Coarse 2x2 pixel aggregate speckle for authentic 2000s grit
    speck = rng.integers(-9, 10, size=(H // 2, W // 2, 1), dtype=np.int16)
    speck = np.repeat(np.repeat(speck, 2, axis=0), 2, axis=1)
    img = np.clip(img.astype(np.int16) + speck, 0, 255).astype(np.uint8)
    return img


def make_sidewalk(rng):
    # Concrete paving slabs (4x4 tiles, 64 px each)
    img = np.full((H, W, 3), [138, 139, 134], dtype=np.uint8)
    # Curb edge band on U=0..22 (slightly lighter weathered concrete + subtle dark seam)
    for gy in range(0, H, 64):
        hline(img, gy, 0, W, [98, 100, 96], 2)
        hline(img, gy + 2, 0, W, [154, 155, 150], 1)
    for gx in range(0, W, 64):
        vline(img, gx, 0, H, [98, 100, 96], 2)
    # Subtle per-tile tonal variation (real city slabs!)
    for ty in range(4):
        for tx in range(4):
            shift = int(rng.integers(-8, 9))
            tile = img[ty * 64 + 3:(ty + 1) * 64, tx * 64 + 2:(tx + 1) * 64].astype(np.int16) + shift
            img[ty * 64 + 3:(ty + 1) * 64, tx * 64 + 2:(tx + 1) * 64] = np.clip(tile, 0, 255)
    # Curb lip band along left edge (U in 0..18)
    rect(img, 0, H, 0, 16, [120, 121, 118])
    vline(img, 16, 0, H, [86, 88, 84], 2)
    return add_grain(img, rng, 6)


def make_urban_ground(rng):
    # Paved urban courtyard / parking / city block asphalt-concrete stone (NO bright green grass!)
    img = np.full((H, W, 3), [96, 98, 96], dtype=np.uint8)
    for gy in range(0, H, 64):
        hline(img, gy, 0, W, [76, 78, 76], 2)
    for gx in range(0, W, 64):
        vline(img, gx, 0, H, [76, 78, 76], 2)
    speck = rng.integers(-8, 9, size=(H // 2, W // 2, 1), dtype=np.int16)
    speck = np.repeat(np.repeat(speck, 2, axis=0), 2, axis=1)
    img = np.clip(img.astype(np.int16) + speck, 0, 255).astype(np.uint8)
    return img


def make_hillside(rng):
    # Gritty mossy Newfoundland coastal grass + slate flecks
    img = np.full((H, W, 3), [56, 82, 46], dtype=np.uint8)
    # Patches of darker moss and muted heather
    coarse = rng.integers(-14, 15, size=(32, 32, 3), dtype=np.int16)
    coarse[:, :, 2] = coarse[:, :, 2] // 2
    coarse = np.repeat(np.repeat(coarse, 8, axis=0), 8, axis=1)
    img = np.clip(img.astype(np.int16) + coarse, 0, 255).astype(np.uint8)
    # Occasional slate rock flecks
    fine = rng.integers(-7, 8, size=(128, 128, 1), dtype=np.int16)
    fine = np.repeat(np.repeat(fine, 2, axis=0), 2, axis=1)
    img = np.clip(img.astype(np.int16) + fine, 0, 255).astype(np.uint8)
    return img


def make_wharf(rng):
    # Weathered harbor pier timber planks + concrete coping edge
    img = np.full((H, W, 3), [114, 106, 95], dtype=np.uint8)
    for y in range(0, H, 16):
        shade = int(rng.integers(-10, 11))
        rect(img, y, y + 14, 0, W, np.clip(np.array([112, 102, 88]) + shade, 0, 255))
        hline(img, y + 14, 0, W, [68, 62, 54], 2)
    for x in range(0, W, 64):
        vline(img, x, 0, H, [74, 68, 58], 1)
    return add_grain(img, rng, 6)


def make_water(rng):
    # Subtle stylized harbour water chop
    img = np.full((H, W, 3), [22, 66, 92], dtype=np.uint8)
    for y in range(0, H, 8):
        x0 = int(rng.integers(0, W - 28))
        w = int(rng.integers(10, 28))
        hline(img, y, x0, x0 + w, [34, 86, 114], 2)
    return add_grain(img, rng, 4)


def make_roof_slate(rng):
    # Shingled dark charcoal-slate roof + seam rows
    img = np.full((H, W, 3), [52, 56, 62], dtype=np.uint8)
    for y in range(0, H, 16):
        shade = int(rng.integers(-6, 7))
        rect(img, y, y + 15, 0, W, np.clip(np.array([52, 56, 62]) + shade, 0, 255))
        hline(img, y + 15, 0, W, [34, 37, 42], 1)
        offset = 16 if (y // 16) % 2 else 0
        for x in range(offset, W, 32):
            vline(img, x, y, y + 16, [38, 41, 46], 1)
    return add_grain(img, rng, 5)


def make_brick_commercial(rng):
    """4-storey heritage brick commercial facade (V=0 bottom ground floor -> V=1 top cornice).
    Note: PNG row y=0 is TOP of image (V=1 in Blender), row y=255 is BOTTOM (V=0 in Blender)!
    """
    img = np.full((H, W, 3), [146, 72, 54], dtype=np.uint8)
    # Brick courses
    for y in range(0, 192, 8):
        hline(img, y, 0, W, [118, 60, 46], 1)
        off = 8 if (y // 8) % 2 else 0
        for x in range(off, W, 16):
            vline(img, x, y, y + 8, [122, 62, 48], 1)
            if rng.random() < 0.25:
                shift = int(rng.integers(-14, 15))
                rect(img, y + 1, min(192, y + 7), x + 1, min(W, x + 15),
                     np.clip(np.array([146, 72, 54]) + shift, 0, 255))

    # Top decorative parapet cornice (y=0..16, V~0.94..1.0)
    rect(img, 0, 16, 0, W, [186, 174, 154])
    hline(img, 16, 0, W, [92, 80, 68], 3)
    for x in range(0, W, 16):
        rect(img, 8, 15, x + 4, x + 10, [132, 118, 102])

    # 3 upper storeys (row bands centered at y=36, 94, 150), 4 windows across (cols at 18, 82, 146, 210)
    for r_i, wy in enumerate((26, 82, 138)):
        for c_i, wx in enumerate((18, 82, 146, 210)):
            lit = ((r_i * 5 + c_i * 3) % 7 == 0)
            # Stone lintel arch header
            rect(img, wy - 5, wy, wx - 2, wx + 32, [196, 184, 164])
            _draw_window_2over2(img, wy, wx, 28, 38,
                                frame_col=[220, 216, 206],
                                glass_col=[36, 48, 64],
                                sill_col=[192, 180, 160],
                                lit=lit)

    # Belt course above ground storefront (y=186..196)
    rect(img, 186, 196, 0, W, [188, 176, 158])
    hline(img, 196, 0, W, [78, 70, 62], 2)

    # Ground floor heritage storefront (y=196..256): dark granite pillars + warm lit display windows + shop sign
    rect(img, 196, 256, 0, W, [68, 64, 62])
    # Storefront sign band (y=198..209)
    rect(img, 198, 209, 10, W - 10, [36, 52, 46])
    rect(img, 201, 206, 22, 110, [238, 194, 96])
    rect(img, 201, 206, 144, 232, [226, 114, 78])
    # Display glass bays + warm interior + central recessed door
    for bx, bw in ((12, 66), (178, 66)):
        rect(img, 212, 248, bx, bx + bw, [42, 34, 30])
        rect(img, 215, 244, bx + 4, bx + bw - 4, [238, 188, 112])
        # Glazing bar
        vline(img, bx + bw // 2, 214, 245, [48, 40, 34], 2)
    # Central entrance alcove + door (92..164)
    rect(img, 212, 256, 94, 162, [96, 58, 42])
    rect(img, 215, 254, 110, 146, [54, 34, 26])
    rect(img, 218, 236, 116, 140, [230, 178, 96])
    # Concrete base curb kicker
    rect(img, 250, 256, 0, W, [118, 116, 112])
    return add_grain(img, rng, 5)


def make_stone_commercial(rng):
    """Carved Newfoundland limestone / buff sandstone downtown block."""
    img = np.full((H, W, 3), [194, 180, 152], dtype=np.uint8)
    for y in range(0, 194, 16):
        hline(img, y, 0, W, [162, 148, 124], 1)
        off = 16 if (y // 16) % 2 else 0
        for x in range(off, W, 32):
            vline(img, x, y, y + 16, [166, 152, 128], 1)

    rect(img, 0, 14, 0, W, [142, 134, 118])
    hline(img, 14, 0, W, [92, 86, 76], 2)

    for r_i, wy in enumerate((26, 82, 138)):
        for c_i, wx in enumerate((18, 82, 146, 210)):
            lit = ((r_i + c_i * 2) % 6 == 0)
            _draw_window_2over2(img, wy, wx, 28, 38,
                                frame_col=[76, 72, 68],
                                glass_col=[42, 58, 76],
                                sill_col=[146, 136, 116],
                                lit=lit)

    # Belt course + limestone ground arcade
    rect(img, 186, 196, 0, W, [146, 136, 118])
    rect(img, 196, 256, 0, W, [116, 110, 102])
    for bx in (14, 86, 158):
        rect(img, 204, 248, bx, bx + 54, [60, 62, 66])
        lit_bay = (bx == 86)
        rect(img, 208, 244, bx + 4, bx + 50,
             [226, 180, 106] if lit_bay else [44, 62, 80])
    rect(img, 250, 256, 0, W, [104, 102, 98])
    return add_grain(img, rng, 5)


def make_office_tower(rng):
    """Mid-size downtown office curtain-wall tower (Atlantic Place / TD Centre / The Rooms)."""
    img = np.full((H, W, 3), [134, 140, 146], dtype=np.uint8)
    # 5 horizontal glazed curtain bands + concrete spandrels
    band_h = 44
    for floor_i in range(5):
        y0 = floor_i * band_h
        # Concrete floor spandrel
        rect(img, y0, y0 + 14, 0, W, [148, 152, 154])
        hline(img, y0 + 13, 0, W, [98, 102, 106], 2)
        # Glazed ribbon windows separated by vertical mullions
        for gx in range(8, W - 8, 32):
            lit = ((floor_i * 3 + gx // 32) % 9 == 0)
            pane = [242, 202, 132] if lit else [48, 74, 96]
            rect(img, y0 + 15, y0 + band_h - 3, gx, gx + 24, pane)
            if not lit:
                rect(img, y0 + 17, y0 + 24, gx + 2, gx + 14, [72, 104, 128])
    # Ground lobby base (y=220..256)
    rect(img, 220, 256, 0, W, [82, 86, 92])
    rect(img, 226, 252, 18, 96, [236, 194, 118])
    rect(img, 226, 252, 160, 238, [54, 78, 98])
    rect(img, 224, 256, 112, 144, [172, 176, 180])
    rect(img, 228, 254, 116, 140, [68, 92, 112])
    return add_grain(img, rng, 4)


def make_jellybean_clapboard(base_col, trim_col, rng):
    """Authentic Newfoundland Jellybean Row house: crisp painted horizontal clapboard
    siding, white corner trim boards, 2-storey 2-over-2 sash windows, painted door, stone foundation."""
    img = np.full((H, W, 3), base_col, dtype=np.uint8)
    # Horizontal clapboard planks every 6 px with bevel shadow beneath
    for y in range(0, 234, 6):
        hline(img, y + 5, 0, W, np.clip(np.array(base_col, dtype=np.int16) - 24, 0, 255), 1)
        hline(img, y, 0, W, np.clip(np.array(base_col, dtype=np.int16) + 10, 0, 255), 1)

    # White painted vertical corner boards & frieze top trim
    rect(img, 0, 10, 0, W, trim_col)
    rect(img, 0, 236, 0, 10, trim_col)
    rect(img, 0, 236, W - 10, W, trim_col)
    hline(img, 10, 0, W, [160, 160, 156], 2)

    # 2 storeys of windows (row 1: y=26, row 2: y=132 — note row 2 is ground floor above foundation)
    for wx in (28, 92, 164, 212):
        lit_top = ((wx + base_col[0]) % 3 == 0)
        _draw_window_2over2(img, 28, wx, 28, 44, trim_col, [36, 48, 66], trim_col, lit=lit_top)

    # Ground floor: two sash windows + central painted Jellybean front door with transom!
    for wx in (26, 186):
        lit_g = ((wx + base_col[2]) % 2 == 0)
        _draw_window_2over2(img, 140, wx, 34, 52, trim_col, [36, 48, 66], trim_col, lit=lit_g)
    # Front door (x=108..148, y=144..234)
    rect(img, 140, 236, 104, 152, trim_col)
    door_col = np.clip(np.array([base_col[2], base_col[0], base_col[1]]) // 2 + 25, 25, 220)
    rect(img, 154, 234, 110, 146, door_col)
    # Door transom window & brass knob
    rect(img, 143, 151, 110, 146, [238, 198, 120])
    rect(img, 194, 200, 138, 143, [224, 190, 94])

    # Concrete / painted stone basement plinth at bottom (y=234..256)
    rect(img, 234, 256, 0, W, [118, 118, 114])
    hline(img, 234, 0, W, [166, 166, 160], 2)
    return add_grain(img, rng, 5)


def make_awning(rng):
    # Festive striped retro shopfront awning (red/cream stripes + scalloped valance)
    img = np.full((H, W, 3), [228, 220, 202], dtype=np.uint8)
    for x in range(0, W, 32):
        rect(img, 0, H, x, x + 16, [176, 42, 38])
    rect(img, H - 28, H, 0, W, [142, 32, 30])
    for x in range(0, W, 32):
        rect(img, H - 26, H - 6, x + 18, x + 30, [212, 204, 186])
    return add_grain(img, rng, 4)


def make_landmark_stone(rng):
    # Reddish-brown Signal Hill sandstone / church stone blocks
    img = np.full((H, W, 3), [148, 118, 96], dtype=np.uint8)
    for y in range(0, H, 16):
        hline(img, y, 0, W, [108, 86, 70], 2)
        off = 16 if (y // 16) % 2 else 0
        for x in range(off, W, 32):
            vline(img, x, y, y + 16, [112, 88, 72], 1)
            if rng.random() < 0.35:
                s = int(rng.integers(-12, 13))
                rect(img, y + 1, y + 14, x + 1, min(W, x + 31),
                     np.clip(np.array([148, 118, 96]) + s, 0, 255))
    return add_grain(img, rng, 5)


def make_stop_sign(rng):
    # Classic red octagonal STOP sign texture (U,V in 0..1 on octagon / pole)
    img = np.full((H, W, 3), [182, 24, 24], dtype=np.uint8)
    # Crisp white outer border frame
    rect(img, 0, 14, 0, W, [238, 238, 234])
    rect(img, H - 14, H, 0, W, [238, 238, 234])
    rect(img, 0, H, 0, 14, [238, 238, 234])
    rect(img, 0, H, W - 14, W, [238, 238, 234])
    # Bold white pixel-art "STOP" across center band (y=96..160)
    # S: x=34..72, T: x=86..124, O: x=136..174, P: x=186..224
    wh = [244, 244, 240]
    # S
    rect(img, 96, 108, 36, 72, wh); rect(img, 108, 124, 36, 48, wh)
    rect(img, 122, 134, 36, 72, wh); rect(img, 134, 150, 60, 72, wh)
    rect(img, 148, 160, 36, 72, wh)
    # T
    rect(img, 96, 108, 84, 126, wh); rect(img, 108, 160, 99, 111, wh)
    # O
    rect(img, 96, 108, 136, 174, wh); rect(img, 148, 160, 136, 174, wh)
    rect(img, 108, 148, 136, 148, wh); rect(img, 108, 148, 162, 174, wh)
    # P
    rect(img, 96, 160, 186, 198, wh); rect(img, 96, 108, 198, 222, wh)
    rect(img, 122, 134, 198, 222, wh); rect(img, 108, 122, 212, 224, wh)
    return add_grain(img, rng, 4)


def make_traffic_light_face(rng):
    # Signal housing vertical strip: amber-yellow steel housing + 3 recessed circles (Red/Amber/Green)
    img = np.full((H, W, 3), [196, 152, 28], dtype=np.uint8)
    rect(img, 0, H, 0, 14, [42, 42, 44])
    rect(img, 0, H, W - 14, W, [42, 42, 44])
    rect(img, 0, 14, 0, W, [42, 42, 44])
    rect(img, H - 14, H, 0, W, [42, 42, 44])
    yy, xx = np.ogrid[:H, :W]
    for cy, col in ((56, [220, 36, 32]), (128, [232, 164, 24]), (200, [34, 188, 76])):
        d2 = (xx - W // 2) ** 2 + (yy - cy) ** 2
        img[d2 <= 30 ** 2] = [26, 26, 28]
        img[d2 <= 24 ** 2] = col
    return add_grain(img, rng, 3)


def main():
    os.makedirs(TEX_DIR, exist_ok=True)
    os.makedirs(os.path.dirname(CONTACT_PATH), exist_ok=True)
    rng = np.random.default_rng(2002)

    textures = {
        "tex_asphalt.png": make_asphalt(rng),
        "tex_sidewalk.png": make_sidewalk(rng),
        "tex_urban_ground.png": make_urban_ground(rng),
        "tex_hillside.png": make_hillside(rng),
        "tex_wharf.png": make_wharf(rng),
        "tex_water.png": make_water(rng),
        "tex_roof_slate.png": make_roof_slate(rng),
        "tex_facade_brick.png": make_brick_commercial(rng),
        "tex_facade_stone.png": make_stone_commercial(rng),
        "tex_facade_office.png": make_office_tower(rng),
        "tex_jelly_mustard.png": make_jellybean_clapboard([212, 152, 42], [238, 236, 228], rng),
        "tex_jelly_coral.png": make_jellybean_clapboard([194, 64, 54], [238, 236, 228], rng),
        "tex_jelly_teal.png": make_jellybean_clapboard([36, 126, 132], [238, 236, 228], rng),
        "tex_jelly_cobalt.png": make_jellybean_clapboard([46, 82, 158], [238, 236, 228], rng),
        "tex_jelly_mint.png": make_jellybean_clapboard([104, 166, 118], [238, 236, 228], rng),
        "tex_jelly_cream.png": make_jellybean_clapboard([222, 210, 174], [244, 242, 236], rng),
        "tex_awning.png": make_awning(rng),
        "tex_landmark_stone.png": make_landmark_stone(rng),
        "tex_stop_sign.png": make_stop_sign(rng),
        "tex_traffic_light.png": make_traffic_light_face(rng),
    }

    for fname, arr in textures.items():
        save_png_rgb(os.path.join(TEX_DIR, fname), arr)
        if fname.startswith(("tex_facade_", "tex_jelly_")):
            # Soft warm window-only emissive map for dusk/night ambience
            r = arr[:, :, 0].astype(np.int16)
            g = arr[:, :, 1].astype(np.int16)
            b = arr[:, :, 2].astype(np.int16)
            lit_mask = (r >= 210) & (g >= 155) & ((r - b) >= 65)
            emit = np.zeros_like(arr)
            emit[lit_mask] = (arr[lit_mask].astype(np.float32) * 0.65).astype(np.uint8)
            ename = fname.replace(".png", "_emit.png")
            save_png_rgb(os.path.join(TEX_DIR, ename), emit)
        print(f"Saved {fname}")

    # Build a 6x3 contact sheet for fast visual check (128 px thumbnails -> 768x384)
    cols, rows, tw = 6, 3, 128
    sheet = np.full((rows * tw, cols * tw, 3), 24, dtype=np.uint8)
    for idx, (fname, arr) in enumerate(textures.items()):
        r, c = divmod(idx, cols)
        thumb = arr[::2, ::2]  # exact 256->128 nearest downsample
        y0, x0 = r * tw, c * tw
        sheet[y0:y0 + tw, x0:x0 + tw] = thumb
    save_png_rgb(CONTACT_PATH, sheet)
    print(f"Saved contact sheet -> {CONTACT_PATH}")


if __name__ == "__main__":
    main()
