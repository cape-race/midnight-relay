#!/usr/bin/env python3
"""Decode AWS Terrarium PNG tiles (z11 Avalon + z12 Greater St. John's Metro),
apply light Gaussian smoothing for bump-free driving hills, and pack into
<scratch>/avalon_dem.npz.
"""

import glob
import math
import os
import re
import numpy as np
from PIL import Image

SCRATCH = os.path.join(os.environ.get("TMPDIR", "/tmp"), "midnight_relay_scratch")
OUT_NPZ = os.path.join(SCRATCH, "avalon_dem.npz")


def decode_tile(path):
    arr = np.asarray(Image.open(path).convert("RGB"), dtype=np.float32)
    h = (arr[:, :, 0] * 256.0 + arr[:, :, 1] + arr[:, :, 2] / 256.0) - 32768.0
    return h


def smooth_binomial(arr, passes=2):
    """Fast separable [1, 4, 6, 4, 1]/16 binomial smooth (preserves ridges, kills steps)."""
    k = np.array([1.0, 4.0, 6.0, 4.0, 1.0], dtype=np.float32) / 16.0
    out = arr.copy()
    for _ in range(passes):
        p = np.pad(out, ((0, 0), (2, 2)), mode="edge")
        out = (p[:, :-4] * k[0] + p[:, 1:-3] * k[1] + p[:, 2:-2] * k[2]
               + p[:, 3:-1] * k[3] + p[:, 4:] * k[4])
        p = np.pad(out, ((2, 2), (0, 0)), mode="edge")
        out = (p[:-4, :] * k[0] + p[1:-3, :] * k[1] + p[2:-2, :] * k[2]
               + p[3:-1, :] * k[3] + p[4:, :] * k[4])
    return out


def stitch(folder, zoom, stride=1, passes=2):
    files = glob.glob(os.path.join(folder, "*_*.png"))
    coords = []
    for fp in files:
        m = re.match(r"(\d+)_(\d+)\.png$", os.path.basename(fp))
        if m:
            coords.append((int(m.group(1)), int(m.group(2)), fp))
    xs = sorted({c[0] for c in coords})
    ys = sorted({c[1] for c in coords})
    x0, x1 = xs[0], xs[-1]
    y0, y1 = ys[0], ys[-1]
    ts = 256 // stride
    full = np.zeros(((y1 - y0 + 1) * ts, (x1 - x0 + 1) * ts), dtype=np.float32)
    for tx, ty, fp in coords:
        tile = decode_tile(fp)
        if stride > 1:
            tile = tile[::stride, ::stride]
        ix = (tx - x0) * ts
        iy = (ty - y0) * ts
        full[iy:iy + ts, ix:ix + ts] = tile
    # Preserve exact sea level at ocean tiles
    sea = full <= 0.35
    sm = smooth_binomial(np.maximum(full, 0.0), passes=passes)
    sm[sea] = 0.0
    return full, sm, np.array([zoom, x0, y0, x1, y1, ts], dtype=np.int32)


def sample_elev(lat, lon, sm, meta):
    zoom, x0, y0, _, _, ts = [int(v) for v in meta]
    n = 2.0 ** zoom
    lr = math.radians(lat)
    xf = ((lon + 180.0) / 360.0 * n - x0) * ts
    yf = ((1.0 - math.asinh(math.tan(lr)) / math.pi) / 2.0 * n - y0) * ts
    ix = int(np.clip(xf, 0, sm.shape[1] - 2))
    iy = int(np.clip(yf, 0, sm.shape[0] - 2))
    fx = max(0.0, min(1.0, xf - ix))
    fy = max(0.0, min(1.0, yf - iy))
    return float(
        sm[iy, ix] * (1 - fx) * (1 - fy)
        + sm[iy, ix + 1] * fx * (1 - fy)
        + sm[iy + 1, ix] * (1 - fx) * fy
        + sm[iy + 1, ix + 1] * fx * fy
    )


def main():
    _, z11_sm, meta11 = stitch(os.path.join(SCRATCH, "terrarium_z11"), 11, stride=2, passes=2)
    _, z12_sm, meta12 = stitch(os.path.join(SCRATCH, "terrarium_z12"), 12, stride=1, passes=3)
    np.savez_compressed(OUT_NPZ, z11=z11_sm, meta11=meta11, z12=z12_sm, meta12=meta12)
    sz = os.path.getsize(OUT_NPZ) / 1024.0
    print(f"Saved {OUT_NPZ} ({sz:.1f} KB) z11={z11_sm.shape} z12={z12_sm.shape}")
    for nm, la, lo in [
        ("Water St spawn", 47.56534, -52.70582),
        ("The Rooms / Duckworth", 47.5665, -52.7105),
        ("Signal Hill Cabot", 47.5701, -52.6819),
        ("Southside Hills", 47.5540, -52.6950),
        ("Quidi Vidi Lake", 47.5810, -52.6880),
        ("Cape Spear", 47.5228, -52.6203),
        ("Ferryland (z11)", 47.0247, -52.8780),
        ("Cape Race (z11)", 46.6580, -53.0730),
    ]:
        e12 = sample_elev(la, lo, z12_sm, meta12) if (47.46 <= la <= 47.76 and -52.95 <= lo <= -52.60) else None
        e11 = sample_elev(la, lo, z11_sm, meta11)
        print(f"  {nm:24s}: z12={f'{e12:.1f}m' if e12 is not None else 'n/a':7s}  z11={e11:.1f}m")


if __name__ == "__main__":
    main()
