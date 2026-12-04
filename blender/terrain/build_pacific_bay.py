#!/usr/bin/env python3
"""Build Midnight Relay's handcrafted vibrant San Francisco / LA coastal hybrid city:
"Pacific Bay Coast" — complete with:
  - Rolling coastal terrain: Golden beach + Pacific Ocean + SF Victorian Hills + Cliff Headland
  - Connected closed road graph (ZERO dead-end cliffs): Ocean Blvd, Neon Downtown,
    Victorian Hill / Painted Ladies, Vermilion Red Suspension Bay Bridge, and Point Pacific Lighthouse Loop
  - Road-conformal terrain, beveled sidewalks, intersection pads, and 4 Scenic Parking Turnouts
  - Palm trees, pine/cypress hills, glowing billboards, neon awnings, traffic light poles, stop signs,
    harbour pier, sailboats, static parked cars, and Point Pacific Lighthouse
  - Outputs:
      godot_project/assets/models/pacific_bay/pacific_bay.glb
      godot_project/data/pacific_bay/road_graph.json
  - Verification EEVEE renders -> scratch/pb_overview.png, pb_downtown.png, pb_lighthouse.png
"""

import argparse
import json
import math
import os
import random
import sys
import time

import bpy
import bmesh
from mathutils import Vector

ROOT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
SCRATCH = os.path.join(os.environ.get("TMPDIR", "/tmp"), "midnight_relay_scratch")
TEX_PB = os.path.join(ROOT_DIR, "godot_project", "assets", "textures", "pacific_bay")
TEX_SJ = os.path.join(ROOT_DIR, "godot_project", "assets", "textures", "st_johns")
OUT_GLB = os.path.join(ROOT_DIR, "godot_project", "assets", "models", "pacific_bay", "pacific_bay.glb")
OUT_GRAPH = os.path.join(ROOT_DIR, "godot_project", "data", "pacific_bay", "road_graph.json")

ALL_MAT_SPECS = [
    ("Mat_PB_Sand", (0.86, 0.77, 0.56)),
    ("Mat_PB_GrassHill", (0.42, 0.52, 0.25)),
    ("Mat_PB_UrbanPlaza", (0.44, 0.44, 0.43)),
    ("Mat_PB_Asphalt4L", (0.17, 0.18, 0.20)),
    ("Mat_PB_Asphalt2L", (0.19, 0.20, 0.22)),
    ("Mat_PB_AsphaltPad", (0.17, 0.18, 0.20)),
    ("Mat_PB_Sidewalk", (0.72, 0.71, 0.68)),
    ("Mat_PB_Parking", (0.21, 0.23, 0.26)),
    ("Mat_PB_Ocean", (0.06, 0.23, 0.34)),
    ("Mat_PB_BridgeRed", (0.75, 0.24, 0.16)),
    ("Mat_PB_DowntownGlass", (0.18, 0.31, 0.44)),
    ("Mat_PB_ArtDeco", (0.82, 0.74, 0.60)),
    ("Mat_PB_NeonShop", (0.66, 0.34, 0.25)),
    ("Mat_PB_VictorianCoral", (0.86, 0.46, 0.40)),
    ("Mat_PB_VictorianTeal", (0.34, 0.65, 0.67)),
    ("Mat_PB_VictorianYellow", (0.88, 0.73, 0.36)),
    ("Mat_PB_VictorianCream", (0.90, 0.86, 0.76)),
    ("Mat_PB_VictorianLavender", (0.60, 0.55, 0.76)),
    ("Mat_PB_RoofSlate", (0.22, 0.23, 0.26)),
    ("Mat_PB_Awning", (0.74, 0.20, 0.18)),
    ("Mat_PB_Billboard1", (0.90, 0.30, 0.48)),
    ("Mat_PB_Billboard2", (0.92, 0.52, 0.20)),
    ("Mat_PB_Lighthouse", (0.92, 0.90, 0.86)),
    ("Mat_PB_PierWood", (0.55, 0.44, 0.33)),
    ("Mat_PB_PalmBark", (0.46, 0.36, 0.27)),
    ("Mat_PB_PalmLeaf", (0.20, 0.52, 0.24)),
    ("Mat_PB_PineFoliage", (0.12, 0.30, 0.15)),
    ("Mat_PB_StopSign", (0.78, 0.12, 0.12)),
    ("Mat_PB_TrafficLight", (0.82, 0.62, 0.14)),
    ("Mat_PB_LampGlow", (1.0, 0.82, 0.46)),
    ("Mat_PB_CarCrimson", (0.74, 0.18, 0.18)),
    ("Mat_PB_CarTeal", (0.16, 0.56, 0.60)),
    ("Mat_PB_CarCream", (0.88, 0.85, 0.76)),
    ("Mat_PB_CarNavy", (0.16, 0.24, 0.44)),
    ("Mat_PB_WoodTrim", (0.88, 0.85, 0.80)),
]

VICTORIAN_MATS = [
    "Mat_PB_VictorianCoral",
    "Mat_PB_VictorianTeal",
    "Mat_PB_VictorianYellow",
    "Mat_PB_VictorianCream",
    "Mat_PB_VictorianLavender",
]


def parse_args():
    argv = sys.argv
    argv = argv[argv.index("--") + 1:] if "--" in argv else []
    p = argparse.ArgumentParser()
    p.add_argument("--skip-renders", action="store_true")
    return p.parse_args(argv)


def clamp(v, lo, hi):
    return lo if v < lo else hi if v > hi else v


def smoothstep(t):
    t = clamp(t, 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


def lerp(a, b, t):
    return a + (b - a) * t


def g2b(x_g, z_g):
    """Godot (x, z) -> Blender (x_b, y_b)."""
    return x_g, -z_g


def seg_dist_sq_2d(px, pz, ax, az, bx, bz):
    vx, vz = bx - ax, bz - az
    wx, wz = px - ax, pz - az
    c2 = vx * vx + vz * vz
    if c2 < 1e-10:
        return wx * wx + wz * wz
    t = clamp((wx * vx + wz * vz) / c2, 0.0, 1.0)
    return (px - (ax + t * vx)) ** 2 + (pz - (az + t * vz)) ** 2


# ---------------------------------------------------------------------------
# Coastal Pacific Bay Heightfield (Godot XZ -> Height Y)
# ---------------------------------------------------------------------------
def raw_height_xz(x, z):
    # South ocean beach transition along z ~ +230..+320
    # East bay inlet carved cleanly under Bay Bridge (x > 665, -880 < z < +420)
    # West-North open ocean beyond headland (x < -880 or z < -1190)

    # 1. Base downtown flat shelf + gentle north slope (8m -> 18m)
    base = 7.5 + clamp((-z + 200.0) / 700.0, 0.0, 1.0) * 8.0

    # 2. SF Victorian Hill hump centered near (-600, -140), peaking around +52m
    d_vic = math.hypot((x + 610.0) / 260.0, (z + 140.0) / 270.0)
    base += 42.0 * math.exp(-d_vic * d_vic * 1.15)

    # 3. Point Pacific Headland ridge along northern peninsula (z ~ -960..-1120)
    d_head = math.hypot((x - 160.0) / 960.0, (z + 1000.0) / 230.0)
    base += 38.0 * math.exp(-d_head * d_head * 1.1)

    # 4. Point Pacific Lighthouse cliff bluff near (990, -1010)
    d_lh = math.hypot((x - 990.0) / 210.0, (z + 1005.0) / 185.0)
    base += 36.0 * math.exp(-d_lh * d_lh * 1.25)

    # Subtle coastal terrain undulation away from flat downtown core
    undul = 2.2 * math.sin(x * 0.011) * math.cos(z * 0.013)
    if -280.0 <= x <= 620.0 and -450.0 <= z <= 220.0:
        undul *= 0.15
    base += undul

    # 5. Beach drop along south coastline (z > 225)
    if z > 222.0:
        t_south = smoothstep((z - 222.0) / 88.0)
        base = lerp(base, -4.5, t_south)

    # 6. East bay inlet / channel (under Bay Bridge x > 665, z > -860)
    if x > 655.0 and z > -880.0:
        # Shore transition
        tx = smoothstep((x - 655.0) / 48.0)
        tz = smoothstep((z + 880.0) / 85.0)
        base = lerp(base, -5.0, tx * tz)

    # 7. Far North / West Atlantic/Pacific edge drop
    if x < -845.0:
        base = lerp(base, -5.0, smoothstep((-845.0 - x) / 95.0))
    if z < -1140.0:
        base = lerp(base, -5.0, smoothstep((-1140.0 - z) / 110.0))
    if x > 1245.0:
        base = lerp(base, -5.0, smoothstep((x - 1245.0) / 100.0))

    return base


PARK_BAYS = [
    (190.0, 232.0, 22.0, 12.0),    # Sunset Beach Turnout (south of Ocean Blvd)
    (666.0, -135.0, 14.0, 26.0),   # Marina Boardwalk Pier (east of Embarcadero)
    (-536.0, -135.0, 13.0, 20.0),  # Painted Ladies Hilltop Vista (east of Castro Crest)
    (1015.0, -1045.0, 20.0, 13.0), # Point Pacific Lighthouse Overlook
]


class PacificTerrain:
    def __init__(self, x0=-1200.0, x1=1550.0, z0=-1380.0, z1=620.0, N=168):
        self.x0, self.x1 = x0, x1
        self.z0, self.z1 = z0, z1
        self.N = N
        self.dx = (x1 - x0) / N
        self.dz = (z1 - z0) / N
        self.road_grid = {}
        self.park_pads = []
        self.cell = 30.0
        self.grid_y = []

    def build_road_conformal_field(self, segments, park_bays=PARK_BAYS):
        # First assign smoothed road heights to each polyline vertex (skip elevated bridges!)
        for seg in segments:
            pts = seg["pts_xz"]
            if seg["is_bridge"]:
                # Bridge rises cleanly between shore endpoints -> +28m hump
                y_start = max(6.0, raw_height_xz(pts[0][0], pts[0][1]))
                y_end = max(6.0, raw_height_xz(pts[-1][0], pts[-1][1]))
                ys = []
                n = len(pts)
                for i in range(n):
                    t = i / max(1, n - 1)
                    deck = lerp(y_start, y_end, t) + 18.0 * math.sin(math.pi * t) ** 1.15
                    ys.append(deck)
                seg["pts_y"] = ys
                continue

            raw_ys = [max(4.8, raw_height_xz(px, pz)) for px, pz in pts]
            sm = list(raw_ys)
            for _ in range(3):
                nxt = list(sm)
                for k in range(1, len(sm) - 1):
                    nxt[k] = 0.25 * sm[k - 1] + 0.5 * sm[k] + 0.25 * sm[k + 1]
                sm = nxt
            seg["pts_y"] = sm

        # Pin intersection node Y to shared smooth elevation so every junction matches identically!
        node_ys = {}
        for seg in segments:
            node_ys.setdefault(seg["start_node"], []).append(seg["pts_y"][0])
            node_ys.setdefault(seg["end_node"], []).append(seg["pts_y"][-1])
        node_avg = {nid: sum(vs) / len(vs) for nid, vs in node_ys.items()}

        for seg in segments:
            ys = seg["pts_y"]
            ys[0] = node_avg[seg["start_node"]]
            ys[-1] = node_avg[seg["end_node"]]
            # Re-blend interior slightly so approaches match junction cleanly
            n = len(ys)
            if not seg["is_bridge"] and n >= 3:
                for i in range(1, n - 1):
                    t = i / (n - 1)
                    ys[i] = lerp(ys[i], lerp(ys[0], ys[-1], t), 0.12)
            seg["pts_3d"] = [[round(pts_i[0], 3), round(ys[i], 3), round(pts_i[1], 3)] for i, pts_i in enumerate(seg["pts_xz"])]

            if seg["is_bridge"]:
                continue
            pts = seg["pts_xz"]
            for i in range(len(pts) - 1):
                ax, az = pts[i]
                bx, bz = pts[i + 1]
                rec = (ax, az, ys[i], bx, bz, ys[i + 1])
                gx0 = int(math.floor((min(ax, bx) - 52.0) / self.cell))
                gx1 = int(math.floor((max(ax, bx) + 52.0) / self.cell))
                gz0 = int(math.floor((min(az, bz) - 52.0) / self.cell))
                gz1 = int(math.floor((max(az, bz) + 52.0) / self.cell))
                for gx in range(gx0, gx1 + 1):
                    for gz in range(gz0, gz1 + 1):
                        self.road_grid.setdefault((gx, gz), []).append(rec)

        # Precompute level elevations for coastal parking turnouts before sampling grid
        self.park_pads = []
        for pcx, pcz, phw, phd in park_bays:
            flat_y, _ = self._sample_road_dem(pcx, pcz)
            self.park_pads.append((pcx, pcz, phw, phd, flat_y))

        # Sample final exact surface grid
        self.grid_y = [
            [self._sample_field(self.x0 + i * self.dx, self.z0 + j * self.dz) for i in range(self.N + 1)]
            for j in range(self.N + 1)
        ]

    def _sample_road_dem(self, x, z):
        y_dem = raw_height_xz(x, z)
        gx, gz = int(math.floor(x / self.cell)), int(math.floor(z / self.cell))
        cands = []
        for ox in (-1, 0, 1):
            for oz in (-1, 0, 1):
                cands.extend(self.road_grid.get((gx + ox, gz + oz), ()))
        if not cands:
            return y_dem, 1e9
        wsum, ysum, min_d2 = 0.0, 0.0, 1e9
        for ax, az, ay, bx, bz, by in cands:
            vx, vz = bx - ax, bz - az
            c2 = vx * vx + vz * vz
            t = clamp(((x - ax) * vx + (z - az) * vz) / c2, 0.0, 1.0) if c2 > 1e-8 else 0.0
            cx, cz = ax + t * vx, az + t * vz
            d2 = (x - cx) ** 2 + (z - cz) ** 2
            if d2 < 2400.0:
                if d2 < min_d2:
                    min_d2 = d2
                w = 1.0 / (d2 + 8.0)
                wsum += w
                ysum += w * (ay + t * (by - ay))
        if wsum <= 0.0:
            return y_dem, 1e9
        y_road = ysum / wsum
        blend = 1.0 - smoothstep((math.sqrt(min_d2) - 14.0) / 35.0)
        return lerp(y_dem, y_road, blend), min_d2

    def _sample_field(self, x, z):
        y, min_d2 = self._sample_road_dem(x, z)
        road_protect = smoothstep((math.sqrt(min_d2) - 6.8) / 2.2) if min_d2 < 900.0 else 1.0
        for pcx, pcz, phw, phd, flat_y in self.park_pads:
            dx = max(0.0, abs(x - pcx) - (phw + 18.0))
            dz = max(0.0, abs(z - pcz) - (phd + 14.0))
            d = math.hypot(dx, dz)
            if d < 24.0:
                pad_w = (1.0 - smoothstep(d / 24.0)) * road_protect
                y = lerp(y, flat_y - 0.16, pad_w)
        return y

    def y_at(self, x, z):
        """Exact barycentric ground height matching exported PacificTerrain-col mesh triangles."""
        fx = (x - self.x0) / self.dx
        fz = (z - self.z0) / self.dz
        i = clamp(int(math.floor(fx)), 0, self.N - 1)
        j = clamp(int(math.floor(fz)), 0, self.N - 1)
        u = clamp(fx - i, 0.0, 1.0)
        v = clamp(fz - j, 0.0, 1.0)
        y00 = self.grid_y[j][i]
        y10 = self.grid_y[j][i + 1]
        y11 = self.grid_y[j + 1][i + 1]
        y01 = self.grid_y[j + 1][i]
        if u >= v:
            return y00 * (1.0 - u) + y10 * (u - v) + y11 * v
        return y00 * (1.0 - v) + y11 * u + y01 * (v - u)


# ---------------------------------------------------------------------------
# Road Network Definition (SF / LA Coastal Closed Network)
# ---------------------------------------------------------------------------
def build_road_network():
    nodes = {}
    segments = []

    def add_node(x, z, signal=False):
        nid = len(nodes)
        nodes[nid] = {"id": nid, "xz": (float(x), float(z)), "has_signal": signal}
        return nid

    def add_seg(n0, n1, name, width=11.0, lanes=2, speed=55.0, mid_pts=None, is_bridge=False):
        sid = len(segments)
        p0 = nodes[n0]["xz"]
        p1 = nodes[n1]["xz"]
        raw = [p0] + (mid_pts if mid_pts else []) + [p1]
        # Subdivide nicely every ~16m so curves and hill slopes drape smoothly!
        pts_xz = [raw[0]]
        for i in range(1, len(raw)):
            ax, az = raw[i - 1]
            bx, bz = raw[i]
            d = math.hypot(bx - ax, bz - az)
            steps = max(1, int(math.ceil(d / 16.0)))
            for k in range(1, steps + 1):
                t = k / steps
                pts_xz.append((lerp(ax, bx, t), lerp(az, bz, t)))
        segments.append({
            "id": sid, "name": name, "start_node": n0, "end_node": n1,
            "width": float(width), "lanes": int(lanes), "speed_limit_kmh": float(speed),
            "one_way": False, "is_bridge": is_bridge, "pts_xz": pts_xz,
        })
        return sid

    # Urban & Hill Grid nodes:
    # X cols: x=-800 (Coastal Bluff), x=-560 (Castro Crest), x=-280 (Van Ness), x=+40 (Montgomery), x=+360 (Financial), x=+640 (Embarcadero)
    # Z rows: z=+210 (Ocean Blvd), z=-20 (Sunset Ave), z=-250 (Market Blvd), z=-480 (Bayview Foothill)
    xs = [-800.0, -560.0, -280.0, 40.0, 360.0, 640.0]
    zs = [210.0, -20.0, -250.0, -480.0]
    grid = {}
    for ix, xv in enumerate(xs):
        for iz, zv in enumerate(zs):
            # Downtown avenues get live traffic lights!
            sig = (ix in (2, 3, 4, 5) and iz in (0, 1, 2)) and not (ix == 2 and iz == 2)
            grid[(ix, iz)] = add_node(xv, zv, signal=sig)

    ew_names = {0: ("Ocean Boulevard", 14.0, 4, 70.0), 1: ("Sunset Avenue", 12.0, 2, 50.0),
                2: ("Market Boulevard", 12.0, 4, 55.0), 3: ("Bayview Foothill Drive", 11.0, 2, 60.0)}
    ns_names = {0: ("Pacific Bluff Road", 10.5, 2, 60.0), 1: ("Castro Crest Drive", 10.5, 2, 50.0),
                2: ("Van Ness Avenue", 12.0, 4, 55.0), 3: ("Montgomery Street", 11.5, 2, 50.0),
                4: ("Financial Way", 11.5, 2, 50.0), 5: ("Embarcadero Drive", 13.5, 4, 60.0)}

    for iz in range(len(zs)):
        nm, w, ln, sp = ew_names[iz]
        for ix in range(len(xs) - 1):
            nm_seg = nm if ix >= 2 or iz == 0 else (nm if iz == 3 else "Painted Ladies Lane" if ix == 1 else "Pacific Heights Road")
            w_seg = w if (ix >= 2 or iz == 0) else 10.5
            ln_seg = ln if (ix >= 2 or iz == 0) else 2
            add_seg(grid[(ix, iz)], grid[(ix + 1, iz)], nm_seg, w_seg, ln_seg, sp)

    for ix in range(len(xs)):
        nm, w, ln, sp = ns_names[ix]
        for iz in range(len(zs) - 1):
            add_seg(grid[(ix, iz)], grid[(ix, iz + 1)], nm, w, ln, sp)

    # Bay Bridge South Approach -> Bridge -> North Point Pacific Headland!
    n_bridge_s = grid[(5, 3)]  # (640, -480)
    n_bridge_ramp_s = add_node(705.0, -565.0)
    n_bridge_n = add_node(1035.0, -900.0)
    n_lighthouse_e = add_node(1135.0, -1010.0)
    n_lighthouse_n = add_node(985.0, -1095.0)
    n_headland_mid = add_node(460.0, -1035.0)
    n_headland_west = add_node(-160.0, -975.0)
    n_headland_nw = add_node(-640.0, -820.0)
    n_headland_sw = grid[(0, 3)]  # (-800, -480)
    n_hill_conn = grid[(2, 3)]    # (-280, -480)

    add_seg(n_bridge_s, n_bridge_ramp_s, "Bay Bridge Approach", 13.5, 4, 65.0)
    # Iconic Curved Suspension Bridge!
    bridge_mids = []
    for k in range(1, 9):
        t = k / 9.0
        mx = lerp(705.0, 1035.0, t) - 22.0 * math.sin(math.pi * t)
        mz = lerp(-565.0, -900.0, t) + 22.0 * math.sin(math.pi * t)
        bridge_mids.append((mx, mz))
    add_seg(n_bridge_ramp_s, n_bridge_n, "Pacific Bay Bridge", 13.6, 4, 80.0, mid_pts=bridge_mids, is_bridge=True)

    # Point Pacific Lighthouse Scenic Cliff Loop
    add_seg(n_bridge_n, n_lighthouse_e, "Point Pacific Causeway", 11.0, 2, 60.0, mid_pts=[(1110.0, -945.0)])
    add_seg(n_lighthouse_e, n_lighthouse_n, "Lighthouse Bluff Point", 10.5, 2, 50.0, mid_pts=[(1080.0, -1080.0)])
    add_seg(n_lighthouse_n, n_headland_mid, "Headland Cliff Highway", 11.5, 2, 65.0, mid_pts=[(740.0, -1085.0)])
    add_seg(n_headland_mid, n_headland_west, "Golden Coast Highway", 11.5, 2, 70.0, mid_pts=[(160.0, -1010.0)])
    add_seg(n_headland_west, n_headland_nw, "Marin Crest Overlook", 11.5, 2, 65.0, mid_pts=[(-420.0, -935.0)])
    add_seg(n_headland_nw, n_headland_sw, "Pacific Cliff Descent", 11.0, 2, 60.0, mid_pts=[(-765.0, -670.0)])
    # Cross link from Golden Coast Highway straight down to Downtown Foothill!
    add_seg(n_headland_west, n_hill_conn, "Presidio Tunnel Parkway", 11.5, 2, 65.0, mid_pts=[(-225.0, -725.0)])

    landmarks = [
        {
            "id": "sunset_beach",
            "name": "Sunset Beach Turnout",
            "category": "beach",
            "node_id": grid[(3, 0)],
            "park_xz": [190.0, 232.0],
            "description": "Sun-kissed beachfront turnout off Ocean Boulevard.",
        },
        {
            "id": "marina_pier",
            "name": "Marina Boardwalk Pier",
            "category": "marina",
            "node_id": grid[(5, 1)],
            "park_xz": [666.0, -135.0],
            "description": "Wooden waterfront boardwalk, sailboats & harbourfront plaza.",
        },
        {
            "id": "painted_ladies",
            "name": "Painted Ladies Hilltop Vista",
            "category": "overlook",
            "node_id": grid[(1, 1)],
            "park_xz": [-536.0, -135.0],
            "description": "Steep Victorian pastel hill overlooking Downtown & Bay Bridge.",
        },
        {
            "id": "bay_bridge",
            "name": "Pacific Bay Bridge Span",
            "category": "bridge",
            "node_id": n_bridge_ramp_s,
            "park_xz": [640.0, -480.0],
            "description": "Twin-tower vermilion suspension crossing high above the inlet.",
        },
        {
            "id": "lighthouse",
            "name": "Point Pacific Lighthouse",
            "category": "lighthouse",
            "node_id": n_lighthouse_n,
            "park_xz": [1015.0, -1045.0],
            "description": "Dramatic headland bluff beacon & coastal overlook parking.",
        },
        {
            "id": "neon_downtown",
            "name": "Sunset Strip & Neon Core",
            "category": "downtown",
            "node_id": grid[(3, 1)],
            "park_xz": [40.0, -20.0],
            "description": "Skyscrapers, glowing awnings, busy traffic intersections & shops.",
        },
    ]
    return nodes, segments, landmarks


# ---------------------------------------------------------------------------
# Blender Mesh & Scene Construction
# ---------------------------------------------------------------------------
def build_shared_mats():
    mats = {}
    for name, col in ALL_MAT_SPECS:
        m = bpy.data.materials.new(name)
        m.use_nodes = True
        bsdf = m.node_tree.nodes.get("Principled BSDF")
        if bsdf:
            bsdf.inputs["Base Color"].default_value = (*col, 1.0)
            bsdf.inputs["Roughness"].default_value = 0.85
        m.diffuse_color = (*col, 1.0)
        mats[name] = m
    return mats


def set_face_uvs(face, uv_l, uvs):
    for lp, uv in zip(face.loops, uvs):
        lp[uv_l].uv = uv


def finalize_mesh(name, bm, face_mats, materials, enforce_up=False):
    if not bm.faces:
        bm.free()
        return None, 0
    bmesh.ops.dissolve_degenerate(bm, dist=1e-4, edges=bm.edges)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    for f, mi in face_mats:
        if f.is_valid:
            f.material_index = mi
    bmesh.ops.triangulate(bm, faces=bm.faces[:])
    bm.normal_update()
    if enforce_up:
        flip = [f for f in bm.faces if f.normal.z < -0.001]
        if flip:
            bmesh.ops.reverse_faces(bm, faces=flip)
        bm.normal_update()
    me = bpy.data.meshes.new(name + "_mesh")
    bm.to_mesh(me)
    bm.free()
    for m in materials:
        me.materials.append(m)
    me.validate(clean_customdata=True)
    me.update()
    obj = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(obj)
    me.calc_loop_triangles()
    return obj, len(me.loop_triangles)


def _perp_xz(pts):
    out = []
    n = len(pts)
    for i in range(n):
        if i == 0:
            dx, dz = pts[1][0] - pts[0][0], pts[1][1] - pts[0][1]
        elif i == n - 1:
            dx, dz = pts[-1][0] - pts[-2][0], pts[-1][1] - pts[-2][1]
        else:
            dx, dz = pts[i + 1][0] - pts[i - 1][0], pts[i + 1][1] - pts[i - 1][1]
        ln = math.hypot(dx, dz) or 1.0
        # Normal perpendicular to (dx, dz) in XZ: (-dz/ln, dx/ln)
        out.append((-dz / ln, dx / ln))
    return out


def build_pacific_bay(skip_renders=False):
    t0 = time.time()
    os.makedirs(os.path.dirname(OUT_GLB), exist_ok=True)
    os.makedirs(os.path.dirname(OUT_GRAPH), exist_ok=True)

    for col in (bpy.data.objects, bpy.data.collections, bpy.data.materials,
                bpy.data.meshes, bpy.data.lights, bpy.data.cameras,
                bpy.data.worlds, bpy.data.images):
        for it in list(col):
            try:
                col.remove(it)
            except Exception:
                pass

    nodes, segments, landmarks = build_road_network()
    terr = PacificTerrain()
    terr.build_road_conformal_field(segments)
    for n in nodes.values():
        nx, nz = n["xz"]
        n["pos_3d"] = [round(nx, 3), round(terr.y_at(nx, nz), 3), round(nz, 3)]
    for lm in landmarks:
        px, pz = lm["park_xz"]
        lm["pos"] = nodes[lm["node_id"]]["pos_3d"]
        lm["park_pos"] = [round(px, 3), round(terr.y_at(px, pz) + 0.08, 3), round(pz, 3)]

    mats = build_shared_mats()
    stats = {}

    # 1. PacificTerrain-col (Sand Beach / Urban Core Plaza / Coastal Hills)
    bm = bmesh.new()
    uv_l = bm.loops.layers.uv.new("UVMap")
    fm = []
    N = terr.N
    t_mats = [mats["Mat_PB_Sand"], mats["Mat_PB_GrassHill"], mats["Mat_PB_UrbanPlaza"]]
    verts = [[None] * (N + 1) for _ in range(N + 1)]
    for j in range(N + 1):
        fz = terr.z0 + j * terr.dz
        for i in range(N + 1):
            fx = terr.x0 + i * terr.dx
            bx, by = g2b(fx, fz)
            verts[j][i] = bm.verts.new((bx, by, terr.grid_y[j][i]))
    sc_t = 1.0 / 16.0
    for j in range(N):
        for i in range(N):
            v00, v10, v11, v01 = verts[j][i], verts[j][i + 1], verts[j + 1][i + 1], verts[j + 1][i]
            for tri in ((v00, v10, v11), (v00, v11, v01)):
                if max(v.co.z for v in tri) <= 0.15:
                    continue
                mx = (tri[0].co.x + tri[1].co.x + tri[2].co.x) / 3.0
                mz = -(tri[0].co.y + tri[1].co.y + tri[2].co.y) / 3.0
                my = (tri[0].co.z + tri[1].co.z + tri[2].co.z) / 3.0
                if mz >= 200.0 and my < 10.5:
                    mi = 0  # Sand beach!
                elif -320.0 <= mx <= 660.0 and -500.0 <= mz <= 220.0 and my < 24.0:
                    mi = 2  # Urban Downtown plaza concrete!
                else:
                    mi = 1  # Lush green California hills!
                f = bm.faces.new(tri)
                set_face_uvs(f, uv_l, [(v.co.x * sc_t, v.co.y * sc_t) for v in tri])
                fm.append((f, mi))
    _, stats["PacificTerrain-col"] = finalize_mesh("PacificTerrain-col", bm, fm, t_mats, enforce_up=True)

    # 2. PacificRoads-col (UV.x = distance m along road, UV.y = 0..1 across width -> crisp shader paint!)
    r_mats = [mats["Mat_PB_Asphalt4L"], mats["Mat_PB_Asphalt2L"], mats["Mat_PB_AsphaltPad"]]
    bm = bmesh.new()
    uv_l = bm.loops.layers.uv.new("UVMap")
    fm = []
    WING = 0.70
    for seg in segments:
        if seg["is_bridge"]:
            continue
        pts = seg["pts_xz"]
        ys = seg["pts_y"]
        hw = seg["width"] * 0.5
        nrm = _perp_xz(pts)
        cum = [0.0]
        for k in range(1, len(pts)):
            cum.append(cum[-1] + math.hypot(pts[k][0] - pts[k - 1][0], pts[k][1] - pts[k - 1][1]))
        mi = 0 if seg["lanes"] >= 4 else 1
        lw, lt, rt, rw = [], [], [], []
        for k, ((px, pz), (nx, nz)) in enumerate(zip(pts, nrm)):
            lx, lz = px + nx * hw, pz + nz * hw
            rx, rz = px - nx * hw, pz - nz * hw
            wx0, wz0 = px + nx * (hw + WING), pz + nz * (hw + WING)
            wx1, wz1 = px - nx * (hw + WING), pz - nz * (hw + WING)
            # Lift roads slightly above sloped hill facets so terrain triangles never poke through
            prio = 0.014 if seg["lanes"] >= 4 else 0.0
            lt.append(bm.verts.new((*g2b(lx, lz), terr.y_at(lx, lz) + 0.068 + prio)))
            rt.append(bm.verts.new((*g2b(rx, rz), terr.y_at(rx, rz) + 0.068 + prio)))
            lw.append(bm.verts.new((*g2b(wx0, wz0), terr.y_at(wx0, wz0) - 0.04)))
            rw.append(bm.verts.new((*g2b(wx1, wz1), terr.y_at(wx1, wz1) - 0.04)))
        for k in range(len(pts) - 1):
            u0, u1 = cum[k], cum[k + 1]
            # Top carriageway: UV.x = meters, UV.y = 0..1 across width
            f = bm.faces.new((lt[k], rt[k], rt[k + 1], lt[k + 1]))
            set_face_uvs(f, uv_l, [(u0, 0.0), (u0, 1.0), (u1, 1.0), (u1, 0.0)])
            fm.append((f, mi))
            # Wing skirts angled softly down to terrain
            fl = bm.faces.new((lw[k], lt[k], lt[k + 1], lw[k + 1]))
            set_face_uvs(fl, uv_l, [(u0, 0.12), (u0, 0.16), (u1, 0.16), (u1, 0.12)])
            fm.append((fl, 2))
            fr = bm.faces.new((rt[k], rw[k], rw[k + 1], rt[k + 1]))
            set_face_uvs(fr, uv_l, [(u0, 0.84), (u0, 0.88), (u1, 0.88), (u1, 0.84)])
            fm.append((fr, 2))

    # Clean asphalt intersection pads so corners look clean & seamless
    for nid, n in nodes.items():
        nx, nz = n["xz"]
        pad_r = 7.8
        cv = bm.verts.new((*g2b(nx, nz), terr.y_at(nx, nz) + 0.088))
        rv, ev = [], []
        for k in range(8):
            ang = 2.0 * math.pi * k / 8
            px, pz = nx + math.cos(ang) * pad_r, nz + math.sin(ang) * pad_r
            ex, ez = nx + math.cos(ang) * (pad_r + 0.7), nz + math.sin(ang) * (pad_r + 0.7)
            rv.append(bm.verts.new((*g2b(px, pz), terr.y_at(px, pz) + 0.088)))
            ev.append(bm.verts.new((*g2b(ex, ez), terr.y_at(ex, ez) - 0.02)))
        for k in range(8):
            kn = (k + 1) % 8
            fp = bm.faces.new((cv, rv[k], rv[kn]))
            set_face_uvs(fp, uv_l, [(0.5, 0.25), (0.6, 0.25), (0.5, 0.35)])
            fm.append((fp, 2))
            fe = bm.faces.new((rv[k], ev[k], ev[kn], rv[kn]))
            set_face_uvs(fe, uv_l, [(0.4, 0.2), (0.6, 0.2), (0.6, 0.35), (0.4, 0.35)])
            fm.append((fe, 2))
    _, stats["PacificRoads-col"] = finalize_mesh("PacificRoads-col", bm, fm, r_mats, enforce_up=True)

    # 3. PacificBridge-col (Elevated Vermilion Suspension Bay Bridge!)
    b_mats = [mats["Mat_PB_BridgeRed"], mats["Mat_PB_Asphalt4L"], mats["Mat_PB_LampGlow"]]
    bm = bmesh.new()
    uv_l = bm.loops.layers.uv.new("UVMap")
    fm = []
    for seg in segments:
        if not seg["is_bridge"]:
            continue
        pts = seg["pts_xz"]
        ys = seg["pts_y"]
        hw = seg["width"] * 0.5
        nrm = _perp_xz(pts)
        cum = [0.0]
        for k in range(1, len(pts)):
            cum.append(cum[-1] + math.hypot(pts[k][0] - pts[k - 1][0], pts[k][1] - pts[k - 1][1]))
        lt, rt, ld, rd = [], [], [], []
        lrail_in, lrail_out, rrail_in, rrail_out = [], [], [], []
        for (px, pz), py, (nx, nz) in zip(pts, ys, nrm):
            lx, lz = px + nx * hw, pz + nz * hw
            rx, rz = px - nx * hw, pz - nz * hw
            lt.append(bm.verts.new((*g2b(lx, lz), py + 0.04)))
            rt.append(bm.verts.new((*g2b(rx, rz), py + 0.04)))
            ld.append(bm.verts.new((*g2b(lx + nx * 0.7, lz + nz * 0.7), py - 1.4)))
            rd.append(bm.verts.new((*g2b(rx - nx * 0.7, rz - nz * 0.7), py - 1.4)))
            lrail_in.append(bm.verts.new((*g2b(lx + nx * 0.1, lz + nz * 0.1), py + 1.15)))
            lrail_out.append(bm.verts.new((*g2b(lx + nx * 0.65, lz + nz * 0.65), py + 1.15)))
            rrail_in.append(bm.verts.new((*g2b(rx - nx * 0.1, rz - nz * 0.1), py + 1.15)))
            rrail_out.append(bm.verts.new((*g2b(rx - nx * 0.65, rz - nz * 0.65), py + 1.15)))
        for k in range(len(pts) - 1):
            u0, u1 = cum[k], cum[k + 1]
            # Asphalt deck
            fa = bm.faces.new((lt[k], rt[k], rt[k + 1], lt[k + 1]))
            set_face_uvs(fa, uv_l, [(u0, 0.0), (u0, 1.0), (u1, 1.0), (u1, 0.0)])
            fm.append((fa, 1))
            # Underside girder + red railings
            fm.append((bm.faces.new((ld[k], rd[k], rd[k + 1], ld[k + 1])), 0))
            for q in ((ld[k], ld[k + 1], lrail_out[k + 1], lrail_out[k]),
                      (lrail_out[k], lrail_out[k + 1], lrail_in[k + 1], lrail_in[k]),
                      (lrail_in[k], lrail_in[k + 1], lt[k + 1], lt[k]),
                      (rd[k + 1], rd[k], rrail_out[k], rrail_out[k + 1]),
                      (rrail_out[k + 1], rrail_out[k], rrail_in[k], rrail_in[k + 1]),
                      (rrail_in[k + 1], rrail_in[k], rt[k], rt[k + 1])):
                fr = bm.faces.new(q)
                set_face_uvs(fr, uv_l, [(0, 0), (2, 0), (2, 1), (0, 1)])
                fm.append((fr, 0))

        # Twin Art-Deco Red Steel Suspension Towers + Parabolic Cables + Suspenders
        def add_bridge_box(cx_b, cy_b, z0, z1, hx, hy, mi):
            bb = [bm.verts.new((cx_b - hx, cy_b - hy, z0)), bm.verts.new((cx_b + hx, cy_b - hy, z0)),
                  bm.verts.new((cx_b + hx, cy_b + hy, z0)), bm.verts.new((cx_b - hx, cy_b + hy, z0))]
            tt = [bm.verts.new((cx_b - hx, cy_b - hy, z1)), bm.verts.new((cx_b + hx, cy_b - hy, z1)),
                  bm.verts.new((cx_b + hx, cy_b + hy, z1)), bm.verts.new((cx_b - hx, cy_b + hy, z1))]
            fm.append((bm.faces.new((bb[3], bb[2], bb[1], bb[0])), mi))
            fm.append((bm.faces.new((tt[0], tt[1], tt[2], tt[3])), mi))
            for m_k in range(4):
                mn = (m_k + 1) % 4
                sf = bm.faces.new((bb[m_k], bb[mn], tt[mn], tt[m_k]))
                set_face_uvs(sf, uv_l, [(0, 0), (1, 0), (1, 4), (0, 4)])
                fm.append((sf, mi))

        tower_idxs = [int(len(pts) * 0.34), int(len(pts) * 0.68)]
        tower_top_z = []
        for idx_t in tower_idxs:
            px, pz = pts[idx_t]
            py = ys[idx_t]
            nx, nz = nrm[idx_t]
            th = py + 58.0
            tower_top_z.append((idx_t, th))
            for sgn in (-1.0, 1.0):
                tx, tz = px + nx * (hw + 1.2) * sgn, pz + nz * (hw + 1.2) * sgn
                bx, by = g2b(tx, tz)
                add_bridge_box(bx, by, -6.0, th, 1.45, 1.45, 0)
                add_bridge_box(bx, by, th, th + 1.6, 0.5, 0.5, 2)  # Aviation beacon
            # Cross-bracing portal struts
            for z_bar in (py + 16.0, py + 34.0, th - 2.2):
                add_bridge_box(*g2b(px, pz), z_bar - 1.1, z_bar + 1.1,
                               (hw + 1.2) * abs(nx) + 1.0, (hw + 1.2) * abs(nz) + 1.0, 0)

        # Catenary Suspension Cables & Vertical Suspender Hangers on both sides
        t_start_i, t_end_i = 0, len(pts) - 1
        i_a, h_a = tower_top_z[0]
        i_b, h_b = tower_top_z[1]
        for sgn in (-1.0, 1.0):
            # Span sections: (0..i_a), (i_a..i_b), (i_b..end)
            for s0, s1, z0_c, z1_c, sag in ((0, i_a, ys[0] + 1.2, h_a, 6.0),
                                            (i_a, i_b, h_a, h_b, 26.0),
                                            (i_b, t_end_i, h_b, ys[-1] + 1.2, 6.0)):
                cable_pts = []
                for kk in range(s0, s1 + 1):
                    u = (kk - s0) / max(1, s1 - s0)
                    px, pz = pts[kk]
                    nx, nz = nrm[kk]
                    cx, cz = px + nx * (hw + 1.0) * sgn, pz + nz * (hw + 1.0) * sgn
                    cz_el = lerp(z0_c, z1_c, u) - sag * math.sin(math.pi * u) * (1.0 if s0 == i_a else 0.35)
                    cable_pts.append((cx, cz, cz_el, ys[kk] + 1.1))
                for kk in range(len(cable_pts) - 1):
                    ax, az, ay_c, ay_d = cable_pts[kk]
                    bx, bz, by_c, _ = cable_pts[kk + 1]
                    abx, aby = g2b(ax, az)
                    bbx, bby = g2b(bx, bz)
                    # Bold visible main suspension cable + every vertical suspender rod
                    v0 = bm.verts.new((abx - 0.34, aby - 0.34, ay_c))
                    v1 = bm.verts.new((abx + 0.34, aby + 0.34, ay_c))
                    v2 = bm.verts.new((bbx + 0.34, bby + 0.34, by_c))
                    v3 = bm.verts.new((bbx - 0.34, bby - 0.34, by_c))
                    fm.append((bm.faces.new((v0, v1, v2, v3)), 0))
                    if ay_c > ay_d + 1.2:
                        s0v = bm.verts.new((abx - 0.12, aby, ay_d))
                        s1v = bm.verts.new((abx + 0.12, aby, ay_d))
                        s2v = bm.verts.new((abx + 0.12, aby, ay_c))
                        s3v = bm.verts.new((abx - 0.12, aby, ay_c))
                        fm.append((bm.faces.new((s0v, s1v, s2v, s3v)), 0))
    _, stats["PacificBridge-col"] = finalize_mesh("PacificBridge-col", bm, fm, b_mats, enforce_up=False)

    # 4. PacificSidewalks-col (Beveled sidewalks skipping intersections & parking mouths + Scenic Parking Lots!)
    bm = bmesh.new()
    uv_l = bm.loops.layers.uv.new("UVMap")
    fm = []
    park_bays = PARK_BAYS

    def in_node_or_park(px, pz):
        for n in nodes.values():
            nx, nz = n["xz"]
            if math.hypot(px - nx, pz - nz) < 12.0:
                return True
        for pcx, pcz, phw, phd in park_bays:
            if abs(px - pcx) < phw + 3.0 and abs(pz - pcz) < phd + 3.0:
                return True
        return False

    def hits_road(px, pz, own_sid):
        for seg in segments:
            if seg["id"] == own_sid or seg["is_bridge"]:
                continue
            pts = seg["pts_xz"]
            hw = seg["width"] * 0.5 + 0.6
            for k in range(len(pts) - 1):
                if seg_dist_sq_2d(px, pz, pts[k][0], pts[k][1], pts[k + 1][0], pts[k + 1][1]) < hw * hw:
                    return True
        return False

    for seg in segments:
        if seg["is_bridge"] or seg["name"].endswith("Causeway") or seg["name"].endswith("Parkway"):
            continue
        pts = seg["pts_xz"]
        hw = seg["width"] * 0.5
        nrm = _perp_xz(pts)
        cum = [0.0]
        for k in range(1, len(pts)):
            cum.append(cum[-1] + math.hypot(pts[k][0] - pts[k - 1][0], pts[k][1] - pts[k - 1][1]))
        for sgn in (1.0, -1.0):
            for k in range(len(pts) - 1):
                x0s, z0s = pts[k]
                x1s, z1s = pts[k + 1]
                nx0, nz0 = nrm[k][0] * sgn, nrm[k][1] * sgn
                nx1, nz1 = nrm[k + 1][0] * sgn, nrm[k + 1][1] * sgn
                mx = 0.5 * (x0s + x1s) + 0.5 * (nx0 + nx1) * (hw + 1.5)
                mz = 0.5 * (z0s + z1s) + 0.5 * (nz0 + nz1) * (hw + 1.5)
                if in_node_or_park(mx, mz) or hits_road(mx, mz, seg["id"]):
                    continue

                def ptv(px, pz, nx, nz, off, dy):
                    ax, az = px + nx * off, pz + nz * off
                    return bm.verts.new((*g2b(ax, az), terr.y_at(ax, az) + dy))

                a0, a1 = ptv(x0s, z0s, nx0, nz0, hw, 0.030), ptv(x1s, z1s, nx1, nz1, hw, 0.030)
                b0, b1 = ptv(x0s, z0s, nx0, nz0, hw + 0.50, 0.095), ptv(x1s, z1s, nx1, nz1, hw + 0.50, 0.095)
                c0, c1 = ptv(x0s, z0s, nx0, nz0, hw + 3.2, 0.015), ptv(x1s, z1s, nx1, nz1, hw + 3.2, 0.015)
                v0, v1 = cum[k] / 4.2, cum[k + 1] / 4.2
                fc = bm.faces.new((a0, a1, b1, b0))
                set_face_uvs(fc, uv_l, [(0, v0), (0, v1), (0.08, v1), (0.08, v0)])
                fm.append((fc, 0))
                fs = bm.faces.new((b0, b1, c1, c0))
                set_face_uvs(fs, uv_l, [(0.08, v0), (0.08, v1), (0.98, v1), (0.98, v0)])
                fm.append((fs, 0))

    # Scenic Parking Lots (flush tarmac aprons + crisp white painted stalls!)
    for pcx, pcz, phw, phd in park_bays:
        N_p = 4
        pv = [[None] * (N_p + 1) for _ in range(N_p + 1)]
        for jj in range(N_p + 1):
            pz = pcz - phd + 2.0 * phd * jj / N_p
            for ii in range(N_p + 1):
                px = pcx - phw + 2.0 * phw * ii / N_p
                pv[jj][ii] = bm.verts.new((*g2b(px, pz), terr.y_at(px, pz) + 0.092))
        for jj in range(N_p):
            for ii in range(N_p):
                fp = bm.faces.new((pv[jj][ii], pv[jj][ii + 1], pv[jj + 1][ii + 1], pv[jj + 1][ii]))
                if phw >= phd:
                    u0, u1 = ii * 2.0 / N_p, (ii + 1) * 2.0 / N_p
                    v0, v1 = jj / float(N_p), (jj + 1) / float(N_p)
                    set_face_uvs(fp, uv_l, [(u0, v0), (u1, v0), (u1, v1), (u0, v1)])
                else:
                    # Swap axes for north-south marina / hillside lots so stalls face street cleanly
                    u0, u1 = jj * 2.0 / N_p, (jj + 1) * 2.0 / N_p
                    v0, v1 = ii / float(N_p), (ii + 1) / float(N_p)
                    set_face_uvs(fp, uv_l, [(u0, v0), (u0, v1), (u1, v1), (u1, v0)])
                fm.append((fp, 1))
    _, stats["PacificSidewalks-col"] = finalize_mesh("PacificSidewalks-col", bm, fm, [mats["Mat_PB_Sidewalk"], mats["Mat_PB_Parking"]], enforce_up=True)

    # 5. PacificBuildings-col (Neon Downtown Towers, Art Deco, Sunset Strip Shops, Painted Ladies Victorians!)
    bld_names = [
        "Mat_PB_DowntownGlass", "Mat_PB_ArtDeco", "Mat_PB_NeonShop",
        "Mat_PB_RoofSlate", "Mat_PB_Awning", "Mat_PB_WoodTrim", "Mat_PB_LampGlow",
    ] + VICTORIAN_MATS
    bld_mats = [mats[n] for n in bld_names]
    bi = {n: k for k, n in enumerate(bld_names)}
    bm = bmesh.new()
    uv_l = bm.loops.layers.uv.new("UVMap")
    fm = []
    building_boxes_minimap = []
    rng = random.Random(2026)

    def add_bldg_prism(cx_g, cz_g, rx, rz, y0, y1, wall_mi, top_mi, tile_w=10.0, full_h=True):
        ring_xz = [(cx_g - rx, cz_g - rz), (cx_g + rx, cz_g - rz),
                   (cx_g + rx, cz_g + rz), (cx_g - rx, cz_g + rz)]
        bot = [bm.verts.new((*g2b(px, pz), y0)) for px, pz in ring_xz]
        top = [bm.verts.new((*g2b(px, pz), y1)) for px, pz in ring_xz]
        h = max(0.2, y1 - y0)
        for ii in range(4):
            jj = (ii + 1) % 4
            el = math.hypot(ring_xz[jj][0] - ring_xz[ii][0], ring_xz[jj][1] - ring_xz[ii][1])
            ur = float(max(1, round(el / tile_w)))
            vt = 1.0 if full_h else clamp(h / 4.5, 0.25, 2.5)
            f = bm.faces.new((bot[ii], bot[jj], top[jj], top[ii]))
            set_face_uvs(f, uv_l, [(0, 0), (ur, 0), (ur, vt), (0, vt)])
            fm.append((f, wall_mi))
        if top_mi is not None:
            ft = bm.faces.new(tuple(top))
            set_face_uvs(ft, uv_l, [(px * 0.1, pz * 0.1) for px, pz in ring_xz])
            fm.append((ft, top_mi))
        return top

    def near_road_or_park(cx_g, cz_g, pad):
        for pcx, pcz, phw, phd in park_bays:
            if abs(cx_g - pcx) < phw + pad and abs(cz_g - pcz) < phd + pad:
                return True
        for seg in segments:
            pts = seg["pts_xz"]
            hw = seg["width"] * 0.5 + pad
            for k in range(len(pts) - 1):
                if seg_dist_sq_2d(cx_g, cz_g, pts[k][0], pts[k][1], pts[k + 1][0], pts[k + 1][1]) < hw * hw:
                    return True
        return False

    # Place dense GTA street-hugging blocks across Downtown grid
    for bxi, bx_c in enumerate((-120.0, 200.0, 500.0)):
        for bzi, bz_c in enumerate((95.0, -135.0, -365.0)):
            # 5x3 street-fronting buildings around each block leaving cozy inner courtyards!
            for sub_x in (-2, -1, 0, 1, 2):
                for sub_z in (-1, 0, 1):
                    px = bx_c + sub_x * 52.0 + rng.uniform(-3.5, 3.5)
                    pz = bz_c + sub_z * 68.0 + rng.uniform(-3.0, 3.0)
                    rx = rng.uniform(17.0, 23.0)
                    rz = rng.uniform(22.0, 29.0)
                    if near_road_or_park(px, pz, max(rx, rz) + 4.0):
                        continue
                    gy = terr.y_at(px, pz)
                    is_core_tower = (bzi >= 1 and bxi >= 1) and (abs(sub_x) <= 1) and rng.random() < 0.72
                    if is_core_tower:
                        h1 = rng.uniform(36.0, 62.0)
                        mi_w = bi["Mat_PB_DowntownGlass"] if rng.random() < 0.58 else bi["Mat_PB_ArtDeco"]
                        add_bldg_prism(px, pz, rx, rz, gy - 2.0, gy + h1, mi_w, bi["Mat_PB_RoofSlate"], tile_w=12.0, full_h=True)
                        h2 = rng.uniform(12.0, 26.0)
                        add_bldg_prism(px, pz, rx * 0.65, rz * 0.65, gy + h1, gy + h1 + h2, mi_w, bi["Mat_PB_RoofSlate"], tile_w=10.0, full_h=True)
                        add_bldg_prism(px, pz, rx * 0.25, rz * 0.25, gy + h1 + h2, gy + h1 + h2 + 6.0, bi["Mat_PB_ArtDeco"], bi["Mat_PB_LampGlow"], tile_w=6.0, full_h=False)
                    else:
                        h1 = rng.uniform(11.0, 23.0)
                        add_bldg_prism(px, pz, rx, rz, gy - 2.0, gy + h1, bi["Mat_PB_NeonShop"], bi["Mat_PB_RoofSlate"], tile_w=10.5, full_h=True)
                        if sub_z != 0:
                            aw_z = pz + (rz + 1.0) if sub_z > 0 else pz - (rz + 1.0)
                            add_bldg_prism(px, aw_z, rx * 0.85, 1.35, gy + 3.4, gy + 3.9, bi["Mat_PB_Awning"], bi["Mat_PB_Awning"], tile_w=3.2, full_h=False)
                    building_boxes_minimap.append([round(px, 1), round(pz, 1), round(rx, 1), round(rz, 1)])

    # Dense iconic Painted Ladies Victorian Rowhouses climbing Castro Crest (-560) & Pacific Bluff (-800)!
    for row_x in (-526.0, -594.0, -678.0, -766.0):
        for vi in range(-15, 11):
            pz = -40.0 + vi * 26.0
            px = row_x + rng.uniform(-1.5, 1.5)
            rx = rng.uniform(8.2, 10.2)
            rz = rng.uniform(9.2, 11.2)
            if near_road_or_park(px, pz, max(rx, rz) + 3.5):
                continue
            gy = terr.y_at(px, pz)
            h1 = rng.uniform(8.8, 12.2)
            v_mat = bi[VICTORIAN_MATS[abs(vi + int(abs(row_x))) % len(VICTORIAN_MATS)]]
            # Stone plinth + colorful clapboard body
            add_bldg_prism(px, pz, rx, rz, gy - 2.5, gy + 0.6, bi["Mat_PB_WoodTrim"], None, tile_w=5.0, full_h=False)
            top = add_bldg_prism(px, pz, rx, rz, gy + 0.6, gy + 0.6 + h1, v_mat, None, tile_w=7.5, full_h=True)
            # Crisp gabled Victorian roof crest
            r0 = bm.verts.new((*g2b(px, pz - rz * 0.92), gy + 0.6 + h1 + 2.6))
            r1 = bm.verts.new((*g2b(px, pz + rz * 0.92), gy + 0.6 + h1 + 2.6))
            # top verts order around loop: (0=-x,-z), (1=+x,-z), (2=+x,+z), (3=-x,+z)
            for rf in ((top[0], top[1], r0), (top[2], top[3], r1)):
                fr = bm.faces.new(rf)
                set_face_uvs(fr, uv_l, [(0.3, 0.3), (0.7, 0.3), (0.5, 0.7)])
                fm.append((fr, v_mat))
            for q in ((top[1], top[2], r1, r0), (top[3], top[0], r0, r1)):
                fr = bm.faces.new(q)
                set_face_uvs(fr, uv_l, [(0, 0), (2, 0), (2, 2), (0, 2)])
                fm.append((fr, bi["Mat_PB_RoofSlate"]))
            building_boxes_minimap.append([round(px, 1), round(pz, 1), round(rx, 1), round(rz, 1)])

    _, stats["PacificBuildings-col"] = finalize_mesh("PacificBuildings-col", bm, fm, bld_mats, enforce_up=False)

    # 6. PacificProps (Marina Pier, Lighthouse, Palms, Pines, Billboards, Stop Signs, Traffic Poles, Parked Cars, Boats!)
    p_names = [
        "Mat_PB_PierWood", "Mat_PB_Lighthouse", "Mat_PB_RoofSlate", "Mat_PB_LampGlow",
        "Mat_PB_PalmBark", "Mat_PB_PalmLeaf", "Mat_PB_PineFoliage",
        "Mat_PB_Billboard1", "Mat_PB_Billboard2", "Mat_PB_StopSign", "Mat_PB_TrafficLight",
        "Mat_PB_CarCrimson", "Mat_PB_CarTeal", "Mat_PB_CarCream", "Mat_PB_CarNavy",
        "Mat_PB_WoodTrim", "Mat_PB_VictorianCream", "Mat_PB_BridgeRed",
    ]
    p_mats = [mats[n] for n in p_names]
    pi = {n: k for k, n in enumerate(p_names)}
    bm = bmesh.new()
    uv_l = bm.loops.layers.uv.new("UVMap")
    fm = []

    def add_prop_box(cx_g, cz_g, y0, y1, hx, hz, mi, uv_scale=1.0):
        bx, by = g2b(cx_g, cz_g)
        bb = [bm.verts.new((bx - hx, by - hz, y0)), bm.verts.new((bx + hx, by - hz, y0)),
              bm.verts.new((bx + hx, by + hz, y0)), bm.verts.new((bx - hx, by + hz, y0))]
        tt = [bm.verts.new((bx - hx, by - hz, y1)), bm.verts.new((bx + hx, by - hz, y1)),
              bm.verts.new((bx + hx, by + hz, y1)), bm.verts.new((bx - hx, by + hz, y1))]
        fm.append((bm.faces.new((bb[3], bb[2], bb[1], bb[0])), mi))
        ft = bm.faces.new((tt[0], tt[1], tt[2], tt[3]))
        set_face_uvs(ft, uv_l, [(0, 0), (uv_scale, 0), (uv_scale, uv_scale), (0, uv_scale)])
        fm.append((ft, mi))
        for k in range(4):
            kn = (k + 1) % 4
            sf = bm.faces.new((bb[k], bb[kn], tt[kn], tt[k]))
            set_face_uvs(sf, uv_l, [(0, 0), (uv_scale, 0), (uv_scale, uv_scale), (0, uv_scale)])
            fm.append((sf, mi))

    def add_oriented_quad_g(cx_g, cz_g, y0, y1, width, fx, fz, mi):
        # Right vector perpendicular to forward (fx, fz) in XZ
        rx, rz = -fz, fx
        hw = width * 0.5
        p0 = g2b(cx_g - rx * hw, cz_g - rz * hw)
        p1 = g2b(cx_g + rx * hw, cz_g + rz * hw)
        v0 = bm.verts.new((p0[0], p0[1], y0))
        v1 = bm.verts.new((p1[0], p1[1], y0))
        v2 = bm.verts.new((p1[0], p1[1], y1))
        v3 = bm.verts.new((p0[0], p0[1], y1))
        fq = bm.faces.new((v0, v1, v2, v3))
        set_face_uvs(fq, uv_l, [(0, 0), (1, 0), (1, 1), (0, 1)])
        fm.append((fq, mi))

    # A. Marina Boardwalk Pier stretching out east into Pacific Bay beside Marina Turnout!
    add_prop_box(735.0, -135.0, 2.4, 3.0, 62.0, 8.5, pi["Mat_PB_PierWood"], uv_scale=8.0)
    # Pier Pilings + Cozy Seafood Diner Boathouse at pier tip
    for px_p in range(695, 795, 18):
        add_prop_box(px_p, -142.5, -3.5, 3.8, 0.35, 0.35, pi["Mat_PB_PalmBark"])
        add_prop_box(px_p, -127.5, -3.5, 3.8, 0.35, 0.35, pi["Mat_PB_PalmBark"])
    add_prop_box(782.0, -135.0, 3.0, 8.5, 7.5, 5.5, pi["Mat_PB_VictorianCream"])
    add_prop_box(782.0, -135.0, 8.5, 9.8, 8.2, 6.2, pi["Mat_PB_BridgeRed"])
    # Sailboats gently anchored near pier
    for sbx, sbz, cmi in ((755.0, -68.0, pi["Mat_PB_CarCream"]), (825.0, -185.0, pi["Mat_PB_CarTeal"]), (790.0, 45.0, pi["Mat_PB_CarCrimson"])):
        add_prop_box(sbx, sbz, -0.3, 1.4, 2.2, 5.5, cmi)
        add_prop_box(sbx, sbz, 1.4, 11.5, 0.14, 0.14, pi["Mat_PB_WoodTrim"])
        add_oriented_quad_g(sbx + 0.2, sbz, 2.8, 10.6, 3.8, 1.0, 0.2, pi["Mat_PB_WoodTrim"])

    # B. Point Pacific Cliffside Lighthouse! (Iconic coastal focal landmark!)
    lhx, lhz = 982.0, -1018.0
    lhy = terr.y_at(lhx, lhz)
    add_prop_box(lhx, lhz, lhy - 4.0, lhy + 2.2, 5.2, 5.2, pi["Mat_PB_WoodTrim"])
    # Tapered octo/box tower in red-and-white horizontal stripes
    add_prop_box(lhx, lhz, lhy + 2.2, lhy + 22.0, 2.6, 2.6, pi["Mat_PB_Lighthouse"], uv_scale=1.0)
    add_prop_box(lhx, lhz, lhy + 22.0, lhy + 23.2, 3.1, 3.1, pi["Mat_PB_RoofSlate"])
    add_prop_box(lhx, lhz, lhy + 23.2, lhy + 26.8, 1.9, 1.9, pi["Mat_PB_LampGlow"])
    add_prop_box(lhx, lhz, lhy + 26.8, lhy + 29.2, 2.4, 2.4, pi["Mat_PB_BridgeRed"])
    add_prop_box(lhx, lhz, lhy + 29.2, lhy + 31.2, 1.1, 1.1, pi["Mat_PB_BridgeRed"])

    # C. Iconic Palm Trees along Ocean Boulevard & Marina Beachfront!
    def add_palm(px, pz, h):
        py = terr.y_at(px, pz)
        lean_x = rng.uniform(-0.8, 0.8)
        lean_z = rng.uniform(-0.8, 0.8)
        # Two-segment curved trunk
        mid_x, mid_z = px + lean_x * 0.4, pz + lean_z * 0.4
        top_x, top_z = px + lean_x, pz + lean_z
        add_prop_box(mid_x, mid_z, py - 0.5, py + h * 0.55, 0.24, 0.24, pi["Mat_PB_PalmBark"])
        add_prop_box(top_x, top_z, py + h * 0.52, py + h, 0.20, 0.20, pi["Mat_PB_PalmBark"])
        # 5 Fanned Palm Fronds (diamond leaf quads)
        tz = py + h
        tx_b, ty_b = g2b(top_x, top_z)
        vc = bm.verts.new((tx_b, ty_b, tz + 0.15))
        for k in range(5):
            ang = 2.0 * math.pi * k / 5.0 + rng.uniform(-0.2, 0.2)
            dx, dy = math.cos(ang), math.sin(ang)
            nx, ny = -dy, dx
            fl = 3.2
            fw = 0.85
            p_mid = bm.verts.new((tx_b + dx * fl * 0.55, ty_b + dy * fl * 0.55, tz + 0.55))
            p_l = bm.verts.new((tx_b + dx * fl * 0.5 + nx * fw, ty_b + dy * fl * 0.5 + ny * fw, tz + 0.05))
            p_r = bm.verts.new((tx_b + dx * fl * 0.5 - nx * fw, ty_b + dy * fl * 0.5 - ny * fw, tz + 0.05))
            p_tip = bm.verts.new((tx_b + dx * fl, ty_b + dy * fl, tz - 0.75))
            for q in ((vc, p_l, p_tip, p_mid), (vc, p_mid, p_tip, p_r)):
                fq = bm.faces.new(q)
                set_face_uvs(fq, uv_l, [(0, 0), (1, 0), (1, 1), (0, 1)])
                fm.append((fq, pi["Mat_PB_PalmLeaf"]))

    for x_p in range(-760, 620, 42):
        if not near_road_or_park(x_p, 224.0, 2.5):
            add_palm(x_p + rng.uniform(-3.0, 3.0), 224.5, rng.uniform(7.5, 10.5))
        if not near_road_or_park(x_p, 195.0, 2.5):
            add_palm(x_p + rng.uniform(-3.0, 3.0), 194.5, rng.uniform(7.5, 10.2))
    # Extra beach & Marina palms
    for bpx in range(-640, 600, 68):
        add_palm(bpx + rng.uniform(-6.0, 6.0), rng.uniform(242.0, 256.0), rng.uniform(6.8, 9.8))
    for mpz in range(-440, 180, 48):
        if not near_road_or_park(654.5, mpz, 2.5):
            add_palm(654.5, mpz, rng.uniform(7.5, 10.2))

    # D. Cypress/Pine trees along coastal hills & headland
    for _ in range(95):
        tx = rng.uniform(-780.0, 1080.0)
        tz = rng.uniform(-1120.0, -520.0)
        if terr.y_at(tx, tz) < 8.0 or near_road_or_park(tx, tz, 9.0):
            continue
        ty = terr.y_at(tx, tz)
        add_prop_box(tx, tz, ty - 0.5, ty + 2.2, 0.25, 0.25, pi["Mat_PB_PalmBark"])
        bx, by = g2b(tx, tz)
        rc = rng.uniform(2.2, 3.1)
        h_c = rng.uniform(6.5, 9.5)
        c_pts = [bm.verts.new((bx - rc, by - rc, ty + 1.8)), bm.verts.new((bx + rc, by - rc, ty + 1.8)),
                 bm.verts.new((bx + rc, by + rc, ty + 1.8)), bm.verts.new((bx - rc, by + rc, ty + 1.8))]
        ap = bm.verts.new((bx, by, ty + 1.8 + h_c))
        for k in range(4):
            fm.append((bm.faces.new((c_pts[k], c_pts[(k + 1) % 4], ap)), pi["Mat_PB_PineFoliage"]))

    # E. Glowing Billboards along Ocean Blvd, Downtown & Bay Bridge Approach
    bb_locs = [
        (-180.0, 193.0, 0.0, 1.0, pi["Mat_PB_Billboard1"]),
        (240.0, 193.0, 0.0, 1.0, pi["Mat_PB_Billboard2"]),
        (490.0, -35.0, -0.4, 0.9, pi["Mat_PB_Billboard1"]),
        (625.0, -455.0, -0.5, 0.85, pi["Mat_PB_Billboard2"]),
        (140.0, -265.0, 0.0, 1.0, pi["Mat_PB_Billboard1"]),
    ]
    for bbx, bbz, fdx, fdz, bmi in bb_locs:
        bby = terr.y_at(bbx, bbz)
        add_prop_box(bbx, bbz, bby - 0.5, bby + 6.5, 0.22, 0.22, pi["Mat_PB_RoofSlate"])
        add_oriented_quad_g(bbx, bbz, bby + 5.8, bby + 10.6, 8.8, fdx, fdz, bmi)

    # F. Static Parked Cars & Streetlamps at Parking Turnouts!
    def add_local_box(cx_g, cz_g, y0, y1, f_c, r_c, hl, hw, fdx, fdz, mi):
        """Place axis-aligned box rotated into car forward (fdx, fdz) / right (rdx, rdz)."""
        rdx, rdz = fdz, -fdx
        px_g = cx_g + fdx * f_c + rdx * r_c
        pz_g = cz_g + fdz * f_c + rdz * r_c
        corners = [
            (-hl, -hw), (hl, -hw), (hl, hw), (-hl, hw),
        ]
        bb, tt = [], []
        for dl, dw in corners:
            gx = px_g + fdx * dl + rdx * dw
            gz = pz_g + fdz * dl + rdz * dw
            bx, by = g2b(gx, gz)
            bb.append(bm.verts.new((bx, by, y0)))
            tt.append(bm.verts.new((bx, by, y1)))
        fm.append((bm.faces.new((bb[3], bb[2], bb[1], bb[0])), mi))
        fm.append((bm.faces.new((tt[0], tt[1], tt[2], tt[3])), mi))
        for k in range(4):
            kn = (k + 1) % 4
            fm.append((bm.faces.new((bb[k], bb[kn], tt[kn], tt[k])), mi))

    def add_sculpted_parked_car(cx_g, cz_g, ground_y, fdx, fdz, paint_mi):
        """Contoured retro cruiser sitting flush at ground_y."""
        rdx, rdz = fdz, -fdx
        dark_mi = pi["Mat_PB_RoofSlate"]
        rim_mi = pi["Mat_PB_WoodTrim"]
        head_mi = pi["Mat_PB_LampGlow"]
        tail_mi = pi["Mat_PB_StopSign"]

        def vtx(f_c, r_c, y_v):
            gx = cx_g + fdx * f_c + rdx * r_c
            gz = cz_g + fdz * f_c + rdz * r_c
            return bm.verts.new((*g2b(gx, gz), y_v))

        # Sculpted tapered hull slices: (f_pos, hw_bot, hw_belt, y_bot, y_belt)
        hull_slices = [
            (-2.02, 0.76, 0.74, ground_y + 0.28, ground_y + 0.82),
            (-1.25, 0.86, 0.86, ground_y + 0.24, ground_y + 0.86),
            (0.92, 0.86, 0.86, ground_y + 0.24, ground_y + 0.83),
            (2.02, 0.74, 0.70, ground_y + 0.28, ground_y + 0.58),
        ]
        rings = [[vtx(fp, -wb, yb), vtx(fp, wb, yb), vtx(fp, wt, yt), vtx(fp, -wt, yt)] for fp, wb, wt, yb, yt in hull_slices]
        for i in range(len(rings) - 1):
            for s in range(4):
                sn = (s + 1) % 4
                fm.append((bm.faces.new((rings[i][s], rings[i][sn], rings[i + 1][sn], rings[i + 1][s])), paint_mi))
        fm.append((bm.faces.new(tuple(rings[0][::-1])), paint_mi))
        fm.append((bm.faces.new(tuple(rings[-1])), paint_mi))

        # Tapered greenhouse with raked front & rear glass
        cab_slices = [
            (-1.22, 0.76, 0.62, ground_y + 0.83, ground_y + 1.32),
            (-0.62, 0.78, 0.65, ground_y + 0.84, ground_y + 1.35),
            (0.32, 0.78, 0.64, ground_y + 0.84, ground_y + 1.34),
            (0.88, 0.76, 0.60, ground_y + 0.81, ground_y + 1.24),
        ]
        c_rings = [[vtx(fp, -wb, yb), vtx(fp, wb, yb), vtx(fp, wt, yt), vtx(fp, -wt, yt)] for fp, wb, wt, yb, yt in cab_slices]
        for i in range(len(c_rings) - 1):
            c0, c1 = c_rings[i], c_rings[i + 1]
            fm.append((bm.faces.new((c0[0], c0[1], c1[1], c1[0])), dark_mi))
            fm.append((bm.faces.new((c0[1], c0[2], c1[2], c1[1])), dark_mi))
            fm.append((bm.faces.new((c0[2], c0[3], c1[3], c1[2])), paint_mi))
            fm.append((bm.faces.new((c0[3], c0[0], c1[0], c1[3])), dark_mi))
        fm.append((bm.faces.new(tuple(c_rings[0][::-1])), dark_mi))
        fm.append((bm.faces.new(tuple(c_rings[-1])), dark_mi))

        # Bumpers, mirrors, headlights, taillights, 4 tires + wheel hubs
        add_local_box(cx_g, cz_g, ground_y + 0.19, ground_y + 0.37, 2.04, 0.0, 0.08, 0.86, fdx, fdz, dark_mi)
        add_local_box(cx_g, cz_g, ground_y + 0.21, ground_y + 0.39, -2.04, 0.0, 0.08, 0.86, fdx, fdz, dark_mi)
        for sd in (-1.0, 1.0):
            add_local_box(cx_g, cz_g, ground_y + 0.86, ground_y + 0.96, 0.56, sd * 0.90, 0.06, 0.08, fdx, fdz, paint_mi)
            add_local_box(cx_g, cz_g, ground_y + 0.48, ground_y + 0.62, 2.03, sd * 0.56, 0.04, 0.17, fdx, fdz, head_mi)
            add_local_box(cx_g, cz_g, ground_y + 0.54, ground_y + 0.68, -2.03, sd * 0.56, 0.04, 0.19, fdx, fdz, tail_mi)
            for ax in (-1.26, 1.28):
                add_local_box(cx_g, cz_g, ground_y, ground_y + 0.58, ax, sd * 0.80, 0.29, 0.11, fdx, fdz, dark_mi)
                add_local_box(cx_g, cz_g, ground_y + 0.14, ground_y + 0.44, ax, sd * 0.90, 0.15, 0.02, fdx, fdz, rim_mi)

    car_mats = [pi["Mat_PB_CarCrimson"], pi["Mat_PB_CarTeal"], pi["Mat_PB_CarCream"], pi["Mat_PB_CarNavy"]]
    for idx_bay, (pcx, pcz, phw, phd) in enumerate(park_bays):
        # Place 2 sculpted parked cars neatly in stalls, leaving open bay spots for player!
        for slot in (-1, 1):
            cx_c = pcx + slot * 6.0 if phw > phd else pcx + 2.5
            cz_c = pcz + 2.0 if phw > phd else pcz + slot * 6.5
            cy_c = terr.y_at(cx_c, cz_c) + 0.092
            cm = car_mats[(idx_bay + (slot + 1)) % len(car_mats)]
            if phw > phd:
                add_sculpted_parked_car(cx_c, cz_c, cy_c, 0.0, -1.0, cm)
            else:
                add_sculpted_parked_car(cx_c, cz_c, cy_c, -1.0, 0.0, cm)
        # Streetlamp illuminating each parking overlook!
        ly = terr.y_at(pcx, pcz)
        add_prop_box(pcx, pcz, ly - 0.2, ly + 5.2, 0.12, 0.12, pi["Mat_PB_RoofSlate"])
        add_prop_box(pcx, pcz, ly + 5.2, ly + 5.65, 0.35, 0.35, pi["Mat_PB_LampGlow"])

    # G. Live-Ready Traffic Light Cantilevers + Stop Signs + Urban Streetlamps
    signals_manifest = []
    for nid, n in nodes.items():
        nx, nz = n["xz"]
        ny = terr.y_at(nx, nz)
        if n["has_signal"]:
            # Place signal pole at NE corner looking back along West/South approach!
            px, pz = nx + 7.2, nz - 7.2
            py = terr.y_at(px, pz)
            add_prop_box(px, pz, py - 0.3, py + 5.6, 0.14, 0.14, pi["Mat_PB_RoofSlate"])
            # Arm stretching west over roadway toward (nx + 1.6, nz - 7.2)
            add_prop_box(nx + 4.2, nz - 7.2, py + 5.25, py + 5.50, 3.1, 0.12, pi["Mat_PB_RoofSlate"])
            lx, lz = nx + 1.8, nz - 7.2
            add_oriented_quad_g(lx, lz, py + 4.25, py + 5.25, 0.48, 0.0, 1.0, pi["Mat_PB_TrafficLight"])
            signals_manifest.append({
                "node_id": nid,
                "pos": [round(lx, 2), round(py + 4.75, 2), round(lz, 2)],
                "yaw_rad": 0.0,
            })
        elif abs(nx) <= 820.0 and -520.0 <= nz <= 240.0:
            # Stop sign at non-signalized hill/urban corners
            sx, sz = nx + 6.4, nz + 6.4
            sy = terr.y_at(sx, sz)
            add_prop_box(sx, sz, sy - 0.2, sy + 2.45, 0.06, 0.06, pi["Mat_PB_RoofSlate"])
            add_oriented_quad_g(sx, sz, sy + 2.1, sy + 2.85, 0.78, -1.0, 0.0, pi["Mat_PB_StopSign"])

    _, stats["PacificProps"] = finalize_mesh("PacificProps", bm, fm, p_mats, enforce_up=False)

    # 7. PacificOcean (20km x 20km water plane at Y=0)
    bm = bmesh.new()
    uv_l = bm.loops.layers.uv.new("UVMap")
    H = 10000.0
    o0 = bm.verts.new((-H, -H, 0.0))
    o1 = bm.verts.new((H, -H, 0.0))
    o2 = bm.verts.new((H, H, 0.0))
    o3 = bm.verts.new((-H, H, 0.0))
    fo = bm.faces.new((o0, o1, o2, o3))
    set_face_uvs(fo, uv_l, [(0, 0), (150, 0), (150, 150), (0, 150)])
    _, stats["PacificOcean"] = finalize_mesh("PacificOcean", bm, [(fo, 0)], [mats["Mat_PB_Ocean"]], enforce_up=True)

    bpy.ops.export_scene.gltf(
        filepath=OUT_GLB, export_format="GLB", export_yup=True,
        export_apply=True, export_materials="EXPORT",
    )
    total_tris = sum(stats.values())
    print(f"[pacific_bay] Exported GLB -> {OUT_GLB} ({os.path.getsize(OUT_GLB)/1024:.1f} KB, {total_tris} tris) in {time.time()-t0:.1f}s")
    print(f"  mesh tris: {stats}")

    # Export road_graph.json (right-hand eastbound spawn on Ocean Blvd facing East +PI/2!)
    spawn_x, spawn_z = -60.0, 213.5
    spawn_y = terr.y_at(spawn_x, spawn_z) + 0.08
    graph_out = {
        "spawn": {
            "street": "Ocean Boulevard",
            "pos": [round(spawn_x, 3), round(spawn_y, 3), round(spawn_z, 3)],
            "yaw_rad": round(math.pi * 0.5, 5),
        },
        "lighthouse": {
            "pos": [round(lhx, 2), round(lhy + 25.0, 2), round(lhz, 2)],
            "beam_height": round(lhy + 25.0, 2),
        },
        "nodes": {str(nid): {"id": nid, "pos": n["pos_3d"], "has_signal": n["has_signal"]} for nid, n in nodes.items()},
        "segments": [
            {
                "id": s["id"], "name": s["name"], "start_node": s["start_node"],
                "end_node": s["end_node"], "width": s["width"], "lanes": s["lanes"],
                "speed_limit_kmh": s["speed_limit_kmh"], "one_way": s["one_way"],
                "is_bridge": s["is_bridge"], "points": s["pts_3d"],
            }
            for s in segments
        ],
        "signals": signals_manifest,
        "landmarks": landmarks,
        "minimap": {
            "bounds": [-920.0, -1180.0, 1260.0, 320.0],
            "coast_polys": [
                # Land landmass rough silhouette polygon in Godot XZ for minimap rendering!
                [[-840.0, 230.0], [655.0, 230.0], [665.0, -485.0], [720.0, -560.0],
                 [1005.0, -865.0], [1165.0, -985.0], [1165.0, -1120.0], [-820.0, -1135.0],
                 [-860.0, -520.0]]
            ],
            "building_boxes": building_boxes_minimap,
        },
    }
    with open(OUT_GRAPH, "w", encoding="utf-8") as f:
        json.dump(graph_out, f, separators=(",", ":"))
    print(f"[pacific_bay] Exported graph -> {OUT_GRAPH} (nodes={len(nodes)} segs={len(segments)} sigs={len(signals_manifest)} bld_boxes={len(building_boxes_minimap)})")

    if not skip_renders:
        _render_verification(terr)


def _render_verification(terr):
    # Attach real textures for clean Blender EEVEE visual inspection
    tex_map = {
        "Mat_PB_Sand": ("pacific_bay", "tex_pb_sand.png"),
        "Mat_PB_GrassHill": ("pacific_bay", "tex_pb_grass_hill.png"),
        "Mat_PB_Sidewalk": ("pacific_bay", "tex_pb_sidewalk.png"),
        "Mat_PB_Parking": ("pacific_bay", "tex_pb_parking.png"),
        "Mat_PB_BridgeRed": ("pacific_bay", "tex_pb_bridge_red.png"),
        "Mat_PB_DowntownGlass": ("pacific_bay", "tex_pb_downtown_glass.png"),
        "Mat_PB_ArtDeco": ("pacific_bay", "tex_pb_artdeco.png"),
        "Mat_PB_NeonShop": ("pacific_bay", "tex_pb_neon_shop.png"),
        "Mat_PB_VictorianCoral": ("pacific_bay", "tex_pb_victorian_coral.png"),
        "Mat_PB_VictorianTeal": ("pacific_bay", "tex_pb_victorian_teal.png"),
        "Mat_PB_VictorianYellow": ("pacific_bay", "tex_pb_victorian_yellow.png"),
        "Mat_PB_VictorianCream": ("pacific_bay", "tex_pb_victorian_cream.png"),
        "Mat_PB_VictorianLavender": ("pacific_bay", "tex_pb_victorian_lavender.png"),
        "Mat_PB_Billboard1": ("pacific_bay", "tex_pb_billboard_1.png"),
        "Mat_PB_Billboard2": ("pacific_bay", "tex_pb_billboard_2.png"),
        "Mat_PB_Lighthouse": ("pacific_bay", "tex_pb_lighthouse.png"),
        "Mat_PB_PierWood": ("pacific_bay", "tex_pb_pier_wood.png"),
        "Mat_PB_PalmBark": ("pacific_bay", "tex_pb_palm_bark.png"),
        "Mat_PB_PalmLeaf": ("pacific_bay", "tex_pb_palm_leaf.png"),
        "Mat_PB_Asphalt4L": ("st_johns", "tex_asphalt.png"),
        "Mat_PB_Asphalt2L": ("st_johns", "tex_asphalt.png"),
        "Mat_PB_AsphaltPad": ("st_johns", "tex_asphalt.png"),
        "Mat_PB_Awning": ("st_johns", "tex_awning.png"),
        "Mat_PB_RoofSlate": ("st_johns", "tex_roof_slate.png"),
        "Mat_PB_StopSign": ("st_johns", "tex_stop_sign.png"),
        "Mat_PB_TrafficLight": ("st_johns", "tex_traffic_light.png"),
        "Mat_PB_Ocean": ("st_johns", "tex_water.png"),
    }
    for mat in bpy.data.materials:
        clean = mat.name.split(".")[0]
        if clean in tex_map:
            sub, fn = tex_map[clean]
            p = os.path.join(TEX_PB if sub == "pacific_bay" else TEX_SJ, fn)
            if os.path.isfile(p):
                nt = mat.node_tree
                bsdf = nt.nodes.get("Principled BSDF")
                if bsdf:
                    tx = nt.nodes.new("ShaderNodeTexImage")
                    tx.image = bpy.data.images.load(p, check_existing=True)
                    tx.interpolation = "Closest"
                    nt.links.new(tx.outputs["Color"], bsdf.inputs["Base Color"])

    scene = bpy.context.scene
    world = bpy.data.worlds.new("PacificSky")
    scene.world = world
    world.use_nodes = True
    bg = world.node_tree.nodes.get("Background")
    if bg:
        bg.inputs["Color"].default_value = (0.88, 0.64, 0.50, 1.0)
        bg.inputs["Strength"].default_value = 0.90
    sdata = bpy.data.lights.new("Sun", "SUN")
    sdata.energy = 3.4
    sdata.color = (1.0, 0.88, 0.72)
    sun = bpy.data.objects.new("Sun", sdata)
    scene.collection.objects.link(sun)
    sun.rotation_euler = (math.radians(52), math.radians(15), math.radians(-42))

    scene.render.engine = "BLENDER_EEVEE"
    scene.eevee.taa_render_samples = 16
    scene.render.resolution_x = 960
    scene.render.resolution_y = 540
    cam_d = bpy.data.cameras.new("Cam")
    cam = bpy.data.objects.new("Cam", cam_d)
    scene.collection.objects.link(cam)
    scene.camera = cam

    def aim_g(cam_xz_y, tgt_xz_y, lens=24.0):
        cam_d.lens = lens
        cloc = (*g2b(cam_xz_y[0], cam_xz_y[2]), cam_xz_y[1])
        tloc = (*g2b(tgt_xz_y[0], tgt_xz_y[2]), tgt_xz_y[1])
        cam.location = Vector(cloc)
        cam.rotation_euler = (Vector(tloc) - Vector(cloc)).to_track_quat("-Z", "Y").to_euler()

    # Shot 1: Overview from SF Victorian Hill looking across Downtown + Marina + Bay Bridge + Lighthouse!
    aim_g((-680.0, 175.0, 120.0), (420.0, 20.0, -450.0), lens=20.0)
    scene.render.filepath = os.path.join(SCRATCH, "pb_overview.png")
    bpy.ops.render.render(write_still=True)

    # Shot 2: Ocean Blvd spawn view looking East past Palm Trees, Neon Downtown & Marina
    y_sp = terr.y_at(-60.0, 213.5)
    aim_g((-72.0, y_sp + 2.6, 213.5), (120.0, y_sp + 14.0, 145.0), lens=24.0)
    scene.render.filepath = os.path.join(SCRATCH, "pb_downtown.png")
    bpy.ops.render.render(write_still=True)

    # Shot 3: Point Pacific Lighthouse + Cliffside Parking Turnout + Bay Bridge in distance!
    y_lh = terr.y_at(1030.0, -1045.0)
    aim_g((1055.0, y_lh + 18.0, -1075.0), (880.0, y_lh + 6.0, -820.0), lens=22.0)
    scene.render.filepath = os.path.join(SCRATCH, "pb_lighthouse.png")
    bpy.ops.render.render(write_still=True)


def main():
    args = parse_args()
    build_pacific_bay(skip_renders=args.skip_renders)
    print("PACIFIC_BAY_DONE")


if __name__ == "__main__":
    main()
