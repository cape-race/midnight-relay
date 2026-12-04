#!/usr/bin/env python3
"""Build complete Terrarium-DEM-backed Greater St. John's (1:1) + Avalon Peninsula
(smoothly scaled coastal loop) streamed 3D world chunks, with:
  - Real Terrarium elevation (Signal Hill 128m, Southside Hills 203m, The Rooms 57m)
  - Harbour + Narrows open-water carve + coastal minimum elevation floor (>= 2.5m)
  - Conformal zero-lip roads, gentle ~8 deg beveled sidewalks, and urban blocks
  - Spaced crosswalks (>= 65m), real OSM Stop signs, and Traffic Light signals
  - GTA textured buildings + landmarks (Basilica, The Rooms, Churches, Cabot Tower,
    Cape Spear, Ferryland & Cape Race lighthouses, Harbour ships & Quidi Vidi Lake)
  - Compact textureless-material .glb chunks + manifest.json for Godot streaming

Run via Blender 3.6 headless:
  blender --background --gpu-backend opengl --python blender/terrain/build_avalon_world.py
"""

import argparse
import json
import math
import os
import sys
import time

import bpy
import bmesh
import numpy as np
from mathutils import Vector

TERRAIN_DIR = os.path.dirname(os.path.abspath(__file__))
ROOT_DIR = os.path.abspath(os.path.join(TERRAIN_DIR, "..", ".."))
SCRATCH = os.path.join(os.environ.get("TMPDIR", "/tmp"), "midnight_relay_scratch")
TEX_DIR = os.path.join(ROOT_DIR, "godot_project", "assets", "textures", "st_johns")
METRO_JSON = os.path.join(SCRATCH, "avalon_metro_osm.json")
AVALON_JSON = os.path.join(SCRATCH, "avalon_peninsula_osm.json")
DEM_NPZ = os.path.join(SCRATCH, "avalon_dem.npz")

CHUNK_OUT_DIR = os.path.join(ROOT_DIR, "godot_project", "assets", "models", "avalon")
MANIFEST_OUT = os.path.join(ROOT_DIR, "godot_project", "data", "avalon_chunks", "manifest.json")
DEFAULT_META = os.path.join(TERRAIN_DIR, "st_johns_meta.json")

LAT0 = 47.5655
LON0 = -52.7070
K_LON = math.cos(math.radians(LAT0)) * 111320.0
K_LAT = 110574.0

METRO_R = 14500.0      # 1:1 true meters inside Greater St. John's + Cape Spear + Petty Harbour + Portugal Cove
OUTER_SCALE = 0.24     # smooth radial compression beyond 14.5 km across Avalon Peninsula

CHUNK_SIZE = 2000.0
HALF_OFFSET = 1000.0   # Chunk (0,0) spans [-1000, +1000] x [-1000, +1000] around Downtown Water St!

ROAD_WIDTH = {
    "motorway": 12.0, "trunk": 11.6, "primary": 11.0,
    "secondary": 10.0, "tertiary": 9.0,
    "motorway_link": 8.0, "trunk_link": 8.0, "primary_link": 8.0, "secondary_link": 7.8,
    "residential": 7.6, "unclassified": 7.6, "living_street": 7.2, "service": 5.6,
}
ROAD_PRIO = {
    "motorway": 0.012, "trunk": 0.012, "primary": 0.010,
    "secondary": 0.008, "tertiary": 0.006,
    "motorway_link": 0.006, "trunk_link": 0.006, "primary_link": 0.005, "secondary_link": 0.004,
    "residential": 0.003, "unclassified": 0.002, "living_street": 0.002, "service": 0.000,
}
ARTERY = {"motorway", "trunk", "primary", "secondary", "tertiary"}
MAIN_AVS = {
    "Water Street", "Duckworth Street", "Harbour Drive", "Gower Street",
    "Queen's Road", "George Street", "Signal Hill Road", "Pitts Memorial Drive",
    "Outer Ring Road", "Trans-Canada Highway", "Southern Shore Highway",
    "Prince Philip Drive", "Portugal Cove Road", "Topsail Road", "Kenmount Road",
}
AWNING_STREETS = {"Water Street", "Duckworth Street", "George Street"}

JELLY_MATS = [
    "Mat_Jelly_Mustard", "Mat_Jelly_Coral", "Mat_Jelly_Teal",
    "Mat_Jelly_Cobalt", "Mat_Jelly_Mint", "Mat_Jelly_Cream",
]

ALL_MAT_SPECS = [
    ("Mat_Asphalt", (0.17, 0.18, 0.20)),
    ("Mat_Sidewalk", (0.54, 0.54, 0.52)),
    ("Mat_UrbanGround", (0.37, 0.38, 0.37)),
    ("Mat_Hillside", (0.20, 0.30, 0.17)),
    ("Mat_Wharf", (0.45, 0.41, 0.36)),
    ("Mat_Water", (0.07, 0.22, 0.32)),
    ("Mat_RoofSlate", (0.19, 0.20, 0.22)),
    ("Mat_BrickCommercial", (0.56, 0.28, 0.21)),
    ("Mat_StoneCommercial", (0.74, 0.69, 0.58)),
    ("Mat_OfficeTower", (0.48, 0.52, 0.56)),
    ("Mat_Awning", (0.72, 0.20, 0.18)),
    ("Mat_LandmarkStone", (0.58, 0.47, 0.39)),
    ("Mat_StopSign", (0.72, 0.10, 0.10)),
    ("Mat_TrafficLight", (0.78, 0.60, 0.12)),
    ("Mat_Jelly_Mustard", (0.82, 0.60, 0.16)),
    ("Mat_Jelly_Coral", (0.76, 0.25, 0.21)),
    ("Mat_Jelly_Teal", (0.14, 0.49, 0.51)),
    ("Mat_Jelly_Cobalt", (0.18, 0.32, 0.62)),
    ("Mat_Jelly_Mint", (0.41, 0.65, 0.46)),
    ("Mat_Jelly_Cream", (0.87, 0.82, 0.68)),
    ("Mat_RoadYellow", (0.82, 0.66, 0.14)),
    ("Mat_RoadWhite", (0.86, 0.87, 0.84)),
    ("Mat_CopperSpire", (0.24, 0.52, 0.44)),
    ("Mat_PineFoliage", (0.10, 0.24, 0.13)),
    ("Mat_LampGlow", (1.0, 0.76, 0.36)),
]

# St. John's Harbour & The Narrows center channel waypoints (lat, lon) so water stays clear
NARROWS_CHANNEL_LL = [
    (47.5555, -52.7115),
    (47.5605, -52.7025),
    (47.5642, -52.6945),
    (47.5668, -52.6850),
    (47.5682, -52.6750),
    (47.5695, -52.6640),
]

# Historic Lighthouses (name, lat, lon, scale)
LIGHTHOUSES = [
    ("Cape Spear Lighthouse", 47.5228, -52.6203, 1.3),
    ("Fort Amherst Lighthouse", 47.5637, -52.6798, 1.0),
    ("Ferryland Head Lighthouse", 47.0226, -52.8548, 1.3),
    ("Cape Race Lighthouse", 46.6581, -53.0728, 1.4),
]


def parse_args():
    argv = sys.argv
    argv = argv[argv.index("--") + 1:] if "--" in argv else []
    p = argparse.ArgumentParser()
    p.add_argument("--skip-renders", action="store_true")
    p.add_argument("--max-chunks", type=int, default=0, help="0=all populated chunks")
    p.add_argument("--core-only", action="store_true", help="Rebuild backdrop + 3x3 inner metro chunks only, keeping outer manifest")
    return p.parse_args(argv)


def clamp(v, lo, hi):
    return lo if v < lo else hi if v > hi else v


def smoothstep(t):
    t = clamp(t, 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


def lerp(a, b, t):
    return a + (b - a) * t


def project_world(lon, lat):
    """Map (lon, lat) -> Blender meters (x_b, y_b): 1:1 inside 14.5 km Metro,
    smoothly compressed to 0.24x radial scale across the outer Avalon Peninsula."""
    rx = (lon - LON0) * K_LON
    ry = (lat - LAT0) * K_LAT
    r = math.hypot(rx, ry)
    if r <= METRO_R or r < 1e-6:
        return rx, ry
    rg = METRO_R + (r - METRO_R) * OUTER_SCALE
    s = rg / r
    return rx * s, ry * s


def project_inv(x_b, y_b):
    """Exact inverse of project_world(lon, lat) -> (lat, lon)."""
    rg = math.hypot(x_b, y_b)
    if rg <= METRO_R or rg < 1e-6:
        rx, ry = x_b, y_b
    else:
        r = METRO_R + (rg - METRO_R) / OUTER_SCALE
        s = r / rg
        rx, ry = x_b * s, y_b * s
    return LAT0 + ry / K_LAT, LON0 + rx / K_LON


def seg_dist_sq(px, py, ax, ay, bx, by):
    vx, vy = bx - ax, by - ay
    wx, wy = px - ax, py - ay
    c2 = vx * vx + vy * vy
    if c2 < 1e-10:
        return wx * wx + wy * wy
    t = clamp((wx * vx + wy * vy) / c2, 0.0, 1.0)
    return (px - (ax + t * vx)) ** 2 + (py - (ay + t * vy)) ** 2


# ---------------------------------------------------------------------------
# DEM + Road-Conformal Elevation Model
# ---------------------------------------------------------------------------
class AvalonTerrain:
    def __init__(self, dem_npz_path):
        npz = np.load(dem_npz_path)
        self.z11 = npz["z11"]
        self.meta11 = [int(v) for v in npz["meta11"]]
        self.z12 = npz["z12"]
        self.meta12 = [int(v) for v in npz["meta12"]]
        self.narrows_pts = [project_world(lo, la) for la, lo in NARROWS_CHANNEL_LL]
        self.road_grid = {}
        self.cell = 28.0

    def _sample_grid(self, lat, lon, arr, meta):
        zoom, x0, y0, _, _, ts = meta
        n = 2.0 ** zoom
        lr = math.radians(max(-85.0, min(85.0, lat)))
        xf = ((lon + 180.0) / 360.0 * n - x0) * ts
        yf = ((1.0 - math.asinh(math.tan(lr)) / math.pi) / 2.0 * n - y0) * ts
        h, w = arr.shape
        if xf < 0 or xf >= w - 1 or yf < 0 or yf >= h - 1:
            return None
        ix = int(xf)
        iy = int(yf)
        fx = xf - ix
        fy = yf - iy
        return float(
            arr[iy, ix] * (1.0 - fx) * (1.0 - fy)
            + arr[iy, ix + 1] * fx * (1.0 - fy)
            + arr[iy + 1, ix] * (1.0 - fx) * fy
            + arr[iy + 1, ix + 1] * fx * fy
        )

    def raw_dem_ll(self, lat, lon):
        v12 = self._sample_grid(lat, lon, self.z12, self.meta12)
        if v12 is not None:
            return v12
        v11 = self._sample_grid(lat, lon, self.z11, self.meta11)
        return v11 if v11 is not None else 0.0

    def raw_dem_xy(self, x_b, y_b):
        lat, lon = project_inv(x_b, y_b)
        return self.raw_dem_ll(lat, lon)

    def register_roads_elevation(self, roads):
        """Compute clean smoothed elevations (>= 2.5m dry floor, cliff-bleed resistant)
        on all road vertices and index into a 28m spatial hash so Terrain chunks
        conform seamlessly with ZERO road-edge lips."""
        for r in roads:
            pts = r["pts"]
            raw_z = []
            for i, (x, y) in enumerate(pts):
                z0 = self.raw_dem_xy(x, y)
                # Resist 30m DEM cliff bleed on coastal roads (Southside Rd / Harbour Dr)
                if len(pts) >= 2:
                    if i == 0:
                        dx, dy = pts[1][0] - x, pts[1][1] - y
                    elif i == len(pts) - 1:
                        dx, dy = x - pts[-2][0], y - pts[-2][1]
                    else:
                        dx, dy = pts[i + 1][0] - pts[i - 1][0], pts[i + 1][1] - pts[i - 1][1]
                    ln = math.hypot(dx, dy) or 1.0
                    nx, ny = -dy / ln, dx / ln
                    zp = self.raw_dem_xy(x + nx * 26.0, y + ny * 26.0)
                    zm = self.raw_dem_xy(x - nx * 26.0, y - ny * 26.0)
                    # Blend slightly toward lower terrace edge if cliff bleed > 18m
                    low = min(z0, max(2.4, min(zp, zm) + 2.0))
                    if z0 - low > 16.0:
                        z0 = lerp(z0, low, 0.72)
                raw_z.append(max(2.5, z0))

            # 2-pass smoothing along road polyline
            sm = list(raw_z)
            for _ in range(2):
                nxt = list(sm)
                for k in range(1, len(sm) - 1):
                    nxt[k] = 0.25 * sm[k - 1] + 0.5 * sm[k] + 0.25 * sm[k + 1]
                sm = nxt
            r["zs"] = sm

            # Register segments into spatial grid
            for i in range(len(pts) - 1):
                ax, ay = pts[i]
                bx, by = pts[i + 1]
                az, bz = sm[i], sm[i + 1]
                rec = (ax, ay, az, bx, by, bz)
                gx0 = int(math.floor((min(ax, bx) - 55.0) / self.cell))
                gx1 = int(math.floor((max(ax, bx) + 55.0) / self.cell))
                gy0 = int(math.floor((min(ay, by) - 55.0) / self.cell))
                gy1 = int(math.floor((max(ay, by) + 55.0) / self.cell))
                for gx in range(gx0, gx1 + 1):
                    for gy in range(gy0, gy1 + 1):
                        self.road_grid.setdefault((gx, gy), []).append(rec)

    def _narrows_dist(self, x, y):
        best = 1e9
        for i in range(len(self.narrows_pts) - 1):
            ax, ay = self.narrows_pts[i]
            bx, by = self.narrows_pts[i + 1]
            d2 = seg_dist_sq(x, y, ax, ay, bx, by)
            if d2 < best:
                best = d2
        return math.sqrt(best)

    def ground_z(self, x, y):
        """Continuous road-conformal world elevation field across all chunks."""
        z_dem = self.raw_dem_xy(x, y)
        # Keep Narrows harbour channel clear water (-2.2m) away from road decks
        nd = self._narrows_dist(x, y)
        if nd < 105.0:
            t_ch = smoothstep((105.0 - nd) / 55.0)
            z_dem = lerp(z_dem, -2.2, t_ch)

        gx = int(math.floor(x / self.cell))
        gy = int(math.floor(y / self.cell))
        cands = []
        for ox in (-1, 0, 1):
            for oy in (-1, 0, 1):
                cands.extend(self.road_grid.get((gx + ox, gy + oy), ()))
        if not cands:
            return z_dem

        wsum = 0.0
        zsum = 0.0
        min_d2 = 1e9
        for ax, ay, az, bx, by, bz in cands:
            vx, vy = bx - ax, by - ay
            c2 = vx * vx + vy * vy
            t = clamp(((x - ax) * vx + (y - ay) * vy) / c2, 0.0, 1.0) if c2 > 1e-8 else 0.0
            cx, cy = ax + t * vx, ay + t * vy
            d2 = (x - cx) ** 2 + (y - cy) ** 2
            if d2 < 2500.0:  # within 50 m
                if d2 < min_d2:
                    min_d2 = d2
                w = 1.0 / (d2 + 8.0)
                wsum += w
                zsum += w * (az + t * (bz - az))
        if wsum <= 0.0:
            return z_dem
        z_road = zsum / wsum
        dist = math.sqrt(min_d2)
        blend = 1.0 - smoothstep((dist - 14.0) / 36.0)
        return lerp(z_dem, z_road, blend)


class ChunkSurface:
    """Exact triangulated ground mesh per 2km x 2km chunk with matching edge
    vertices across chunks and exact barycentric height lookup."""

    def __init__(self, x0, x1, y0, y1, terr, N=28):
        self.x0, self.x1 = x0, x1
        self.y0, self.y1 = y0, y1
        self.N = N
        self.dx = (x1 - x0) / N
        self.dy = (y1 - y0) / N
        self.grid_z = [
            [terr.ground_z(x0 + i * self.dx, y0 + j * self.dy) for i in range(N + 1)]
            for j in range(N + 1)
        ]

    def surface_z(self, x, y):
        fx = (x - self.x0) / self.dx
        fy = (y - self.y0) / self.dy
        i = clamp(int(math.floor(fx)), 0, self.N - 1)
        j = clamp(int(math.floor(fy)), 0, self.N - 1)
        u = clamp(fx - i, 0.0, 1.0)
        v = clamp(fy - j, 0.0, 1.0)
        z00 = self.grid_z[j][i]
        z10 = self.grid_z[j][i + 1]
        z11 = self.grid_z[j + 1][i + 1]
        z01 = self.grid_z[j + 1][i]
        if u >= v:
            return z00 * (1.0 - u) + z10 * (u - v) + z11 * v
        return z00 * (1.0 - v) + z11 * u + z01 * (v - u)


# ---------------------------------------------------------------------------
# Blender Geometry Utilities
# ---------------------------------------------------------------------------
def build_shared_blender_mats():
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


def set_face_uvs(face, uv_layer, uvs):
    for loop, uv in zip(face.loops, uvs):
        loop[uv_layer].uv = uv


def finalize_uv_mesh(name, bm, face_mat_list, materials, enforce_up=False):
    if len(bm.faces) == 0:
        bm.free()
        return None, 0
    bmesh.ops.dissolve_degenerate(bm, dist=1e-4, edges=bm.edges)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    for f, mi in face_mat_list:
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


def resample_polyline(pts, max_seg=18.0):
    if len(pts) < 2:
        return list(pts)
    out = [pts[0]]
    for i in range(1, len(pts)):
        ax, ay = pts[i - 1]
        bx, by = pts[i]
        d = math.hypot(bx - ax, by - ay)
        if d < 1e-6:
            continue
        n = max(1, int(math.ceil(d / max_seg)))
        for k in range(1, n + 1):
            t = k / n
            out.append((ax + (bx - ax) * t, ay + (by - ay) * t))
    return out


def _perp_offsets(pts):
    n = len(pts)
    out = []
    for i in range(n):
        if i == 0:
            dx, dy = pts[1][0] - pts[0][0], pts[1][1] - pts[0][1]
        elif i == n - 1:
            dx, dy = pts[-1][0] - pts[-2][0], pts[-1][1] - pts[-2][1]
        else:
            dx = pts[i + 1][0] - pts[i - 1][0]
            dy = pts[i + 1][1] - pts[i - 1][1]
        ln = math.hypot(dx, dy) or 1.0
        out.append((-dy / ln, dx / ln))
    return out


def polygon_area(ring):
    a = 0.0
    n = len(ring)
    for i in range(n):
        x0, y0 = ring[i]
        x1, y1 = ring[(i + 1) % n]
        a += x0 * y1 - x1 * y0
    return 0.5 * a


def ensure_ccw(ring):
    return ring if polygon_area(ring) > 0 else list(reversed(ring))


def point_in_poly(x, y, poly):
    inside = False
    n = len(poly)
    for i in range(n):
        x0, y0 = poly[i]
        x1, y1 = poly[(i + 1) % n]
        if (y0 > y) != (y1 > y):
            xint = x0 + (y - y0) * (x1 - x0) / ((y1 - y0) or 1e-12)
            if x < xint:
                inside = not inside
    return inside


def _dp(points, eps):
    if len(points) < 3:
        return list(points)
    ax, ay = points[0]
    bx, by = points[-1]
    dx, dy = bx - ax, by - ay
    seg2 = dx * dx + dy * dy
    dmax, idx = 0.0, 0
    for i in range(1, len(points) - 1):
        px, py = points[i]
        if seg2 < 1e-12:
            dist = math.hypot(px - ax, py - ay)
        else:
            t = clamp(((px - ax) * dx + (py - ay) * dy) / seg2, 0.0, 1.0)
            dist = math.hypot(px - (ax + t * dx), py - (ay + t * dy))
        if dist > dmax:
            dmax, idx = dist, i
    if dmax > eps:
        return _dp(points[:idx + 1], eps)[:-1] + _dp(points[idx:], eps)
    return [points[0], points[-1]]


def simplify_ring(ring, eps=1.0):
    pts = []
    for p in ring:
        if not pts or math.hypot(p[0] - pts[-1][0], p[1] - pts[-1][1]) > 1e-4:
            pts.append(p)
    if len(pts) > 1 and math.hypot(pts[0][0] - pts[-1][0], pts[0][1] - pts[-1][1]) < 1e-4:
        pts.pop()
    if len(pts) < 3:
        return pts
    simp = _dp(pts + [pts[0]], eps)
    if simp and math.hypot(simp[0][0] - simp[-1][0], simp[0][1] - simp[-1][1]) < 1e-4:
        simp.pop()
    return simp if len(simp) >= 3 else pts


def _inset_ring(ring, offset):
    cx = sum(p[0] for p in ring) / len(ring)
    cy = sum(p[1] for p in ring) / len(ring)
    res = []
    for x, y in ring:
        vx, vy = x - cx, y - cy
        ln = math.hypot(vx, vy) or 1.0
        s = max(0.35, (ln + offset) / ln)
        res.append((cx + vx * s, cy + vy * s))
    return res


def chunk_coords_godot(x_b, y_b):
    # Blender (x_b, y_b) -> Godot (x_g = x_b, z_g = -y_b)
    cx = int(math.floor((x_b + HALF_OFFSET) / CHUNK_SIZE))
    cz = int(math.floor((-y_b + HALF_OFFSET) / CHUNK_SIZE))
    return cx, cz


def chunk_bounds_blender(cx, cz):
    x0 = cx * CHUNK_SIZE - HALF_OFFSET
    x1 = x0 + CHUNK_SIZE
    # z_g in [z0_g, z1_g] => y_b = -z_g in [-z1_g, -z0_g]
    z0_g = cz * CHUNK_SIZE - HALF_OFFSET
    z1_g = z0_g + CHUNK_SIZE
    return x0, x1, -z1_g, -z0_g


# ---------------------------------------------------------------------------
# Data Ingestion (Metro + Avalon merged seamlessly!)
# ---------------------------------------------------------------------------
def load_world_osm():
    print("[world] Loading extracted Metro + Avalon OSM JSONs ...")
    dm = json.load(open(METRO_JSON, "r", encoding="utf-8"))
    da = json.load(open(AVALON_JSON, "r", encoding="utf-8"))

    nodes = {}
    nodes.update(da["nodes"])
    nodes.update(dm["nodes"])

    # Deduplicate ways by id (prefer Metro detailed ways!)
    way_map = {}
    for w in da["ways"]:
        way_map[w["id"]] = w
    for w in dm["ways"]:
        way_map[w["id"]] = w

    roads = []
    buildings = []
    parks = []
    lakes = []
    piers = []
    nid_ways = {}

    for wid, w in way_map.items():
        tags = w.get("tags", {})
        nids = w.get("nodes", [])
        pts = []
        valid_nids = []
        for nid in nids:
            ll = nodes.get(str(nid))
            if ll is not None:
                p = project_world(ll[0], ll[1])
                if not pts or math.hypot(p[0] - pts[-1][0], p[1] - pts[-1][1]) > 0.2:
                    pts.append(p)
                    valid_nids.append(nid)
        if len(pts) < 2:
            continue

        hw = tags.get("highway")
        if hw in ROAD_WIDTH:
            # Skip unmarked unnamed short service driveways in Metro/Avalon
            ln = sum(math.hypot(pts[i + 1][0] - pts[i][0], pts[i + 1][1] - pts[i][1])
                     for i in range(len(pts) - 1))
            nm = tags.get("name", "")
            if hw == "service" and (not nm or ln < 35.0):
                continue
            ri = len(roads)
            roads.append({
                "id": wid, "pts": pts, "nids": valid_nids, "class": hw,
                "name": nm, "width": ROAD_WIDTH[hw], "prio": ROAD_PRIO[hw],
                "length": ln,
            })
            for nid in valid_nids:
                nid_ways.setdefault(nid, []).append(ri)
        elif "building" in tags:
            ring = simplify_ring(pts, 1.1)
            if len(ring) < 3:
                continue
            area = abs(polygon_area(ring))
            if area < 20.0:
                continue
            ring = ensure_ccw(ring)[:8]
            cxv = sum(p[0] for p in ring) / len(ring)
            cyv = sum(p[1] for p in ring) / len(ring)
            buildings.append({
                "id": wid, "ring": ring, "area": area, "cx": cxv, "cy": cyv,
                "tags": tags, "name": tags.get("name", ""), "btag": tags.get("building", ""),
            })
        elif tags.get("leisure") == "park":
            ring = simplify_ring(pts, 2.0)
            if len(ring) >= 3 and abs(polygon_area(ring)) > 400.0:
                xs = [p[0] for p in ring]; ys = [p[1] for p in ring]
                parks.append((ring, (min(xs), min(ys), max(xs), max(ys))))
        elif tags.get("natural") == "water":
            ring = simplify_ring(pts, 4.0)
            if len(ring) >= 3 and abs(polygon_area(ring)) > 1500.0:
                xs = [p[0] for p in ring]; ys = [p[1] for p in ring]
                lakes.append((ring, (min(xs), min(ys), max(xs), max(ys))))
        elif tags.get("man_made") == "pier":
            piers.append({"pts": pts, "closed": math.hypot(pts[0][0] - pts[-1][0], pts[0][1] - pts[-1][1]) < 1.5})

    stops = []
    for st in dm["stops"]:
        px, py = project_world(st["lon"], st["lat"])
        stops.append((px, py))
    signals = []
    for sg in dm["signals"]:
        px, py = project_world(sg["lon"], sg["lat"])
        signals.append((px, py))

    places = []
    for pl in dm["places"]:
        px, py = project_world(pl["lon"], pl["lat"])
        places.append({"name": pl["name"], "kind": pl["place"], "pos": [round(px, 1), round(-py, 1)]})

    return roads, nid_ways, buildings, parks, lakes, piers, stops, signals, places


def compute_junctions(roads, nid_ways, stops_xy, signals_xy):
    """Build junction records + match real OSM stop signs & traffic lights +
    enforce >= 65m minimum crosswalk spacing!"""
    raw_j = []
    seen_pos = {}
    for ri, r in enumerate(roads):
        for p, nid in zip(r["pts"], r["nids"]):
            ridxs = nid_ways.get(nid, ())
            non_svc = [idx for idx in ridxs if roads[idx]["class"] != "service"]
            if len(non_svc) >= 2:
                seen_pos.setdefault(nid, (p, non_svc))

    for nid, (pos, ridxs) in seen_pos.items():
        max_hw = max(roads[ri]["width"] * 0.5 for ri in ridxs)
        named = any((roads[ri]["name"] in MAIN_AVS) or (roads[ri]["class"] in ARTERY) for ri in ridxs)
        has_artery = any(roads[ri]["class"] in ARTERY for ri in ridxs)
        raw_j.append((pos[0], pos[1], max_hw, named, has_artery, len(ridxs)))

    # O(N) spatial-hashed clustering (8.5m merge radius)
    junctions = []
    rj_grid = {}
    used = [False] * len(raw_j)
    for i, ji in enumerate(raw_j):
        gx, gy = int(math.floor(ji[0] / 10.0)), int(math.floor(ji[1] / 10.0))
        rj_grid.setdefault((gx, gy), []).append(i)

    for i, ji in enumerate(raw_j):
        if used[i]:
            continue
        used[i] = True
        grp = [ji]
        gx, gy = int(math.floor(ji[0] / 10.0)), int(math.floor(ji[1] / 10.0))
        for ox in (-1, 0, 1):
            for oy in (-1, 0, 1):
                for k in rj_grid.get((gx + ox, gy + oy), ()):
                    if not used[k] and math.hypot(raw_j[k][0] - ji[0], raw_j[k][1] - ji[1]) < 8.5:
                        used[k] = True
                        grp.append(raw_j[k])
        jx = sum(g[0] for g in grp) / len(grp)
        jy = sum(g[1] for g in grp) / len(grp)
        mhw = max(g[2] for g in grp)
        named = any(g[3] for g in grp)
        has_art = any(g[4] for g in grp)
        deg = sum(g[5] for g in grp)
        junctions.append({
            "x": jx, "y": jy, "r": mhw + 1.8, "pad_r": mhw + 0.7,
            "named": named, "has_artery": has_art, "deg": deg,
            "has_signal": False, "has_crosswalk": False, "has_stop": False,
        })

    j_grid = {}
    for j in junctions:
        gx, gy = int(math.floor(j["x"] / 26.0)), int(math.floor(j["y"] / 26.0))
        j_grid.setdefault((gx, gy), []).append(j)

    # Attach real OSM traffic signals (dedup within 22m, O(N) lookup)
    sig_clusters = []
    sig_grid = {}
    for sx, sy in signals_xy:
        gx, gy = int(math.floor(sx / 24.0)), int(math.floor(sy / 24.0))
        near = False
        for ox in (-1, 0, 1):
            for oy in (-1, 0, 1):
                for cx, cy in sig_grid.get((gx + ox, gy + oy), ()):
                    if math.hypot(sx - cx, sy - cy) <= 22.0:
                        near = True
                        break
                if near:
                    break
            if near:
                break
        if near:
            continue
        sig_clusters.append((sx, sy))
        sig_grid.setdefault((gx, gy), []).append((sx, sy))
        jgx, jgy = int(math.floor(sx / 26.0)), int(math.floor(sy / 26.0))
        best_j = None
        bd = 24.0
        for ox in (-1, 0, 1):
            for oy in (-1, 0, 1):
                for j in j_grid.get((jgx + ox, jgy + oy), ()):
                    d = math.hypot(j["x"] - sx, j["y"] - sy)
                    if d < bd:
                        bd = d
                        best_j = j
        if best_j is not None:
            best_j["has_signal"] = True

    # Attach real OSM stop signs (dedup within 14m, O(N) lookup)
    stop_pts = []
    stop_grid = {}
    for stx, sty in stops_xy:
        gx, gy = int(math.floor(stx / 16.0)), int(math.floor(sty / 16.0))
        near = False
        for ox in (-1, 0, 1):
            for oy in (-1, 0, 1):
                for ax, ay in stop_grid.get((gx + ox, gy + oy), ()):
                    if math.hypot(stx - ax, sty - ay) <= 14.0:
                        near = True
                        break
                if near:
                    break
            if near:
                break
        if not near:
            stop_pts.append((stx, sty))
            stop_grid.setdefault((gx, gy), []).append((stx, sty))

    # Assign crosswalks ONLY to well-spaced urban intersections (>= 65m apart!)
    placed_cw = []
    # Prefer signalled junctions first, then named major junctions
    ordered_j = sorted(junctions, key=lambda j: (j["has_signal"], j["has_artery"], j["deg"]), reverse=True)
    cw_cell = 65.0
    cw_grid = {}
    for j in ordered_j:
        if not (j["has_signal"] or (j["named"] and j["deg"] >= 3)):
            continue
        jx, jy = j["x"], j["y"]
        # Urban metro core focus
        if math.hypot(jx, jy) > 14500.0:
            continue
        gx, gy = int(math.floor(jx / cw_cell)), int(math.floor(jy / cw_cell))
        ok = True
        for ox in (-1, 0, 1):
            for oy in (-1, 0, 1):
                for px, py in cw_grid.get((gx + ox, gy + oy), ()):
                    if math.hypot(jx - px, jy - py) < 65.0:
                        ok = False
                        break
                if not ok:
                    break
            if not ok:
                break
        if ok:
            j["has_crosswalk"] = True
            cw_grid.setdefault((gx, gy), []).append((jx, jy))
            # Also mark non-signalized urban collector junctions for procedural STOP signs
            if not j["has_signal"] and j["deg"] >= 3:
                j["has_stop"] = True

    return junctions, sig_clusters, stop_pts


# ---------------------------------------------------------------------------
# Backdrop Mesh Builder (Entire Avalon Horizon + Open Atlantic Water)
# ---------------------------------------------------------------------------
def build_backdrop_glb(terr, mats, out_path):
    """Build low-poly continuous distant Avalon landmass & ocean horizon so distant
    mountain ridges (Southside Hills 203m, Signal Hill 128m, Cape Spear, etc.)
    and Conception/Atlantic waters extend smoothly out to ~40 km."""
    for o in list(bpy.data.objects):
        bpy.data.objects.remove(o, do_unlink=True)
    for m in list(bpy.data.meshes):
        bpy.data.meshes.remove(m, do_unlink=True)

    # Core-dense cubic-warped landmass grid (~50m resolution near St. John's harbour & slopes,
    # stretching smoothly to ~1km at far Avalon borders) sunk -3.2m below active ChunkTerrain-col!
    bm = bmesh.new()
    uv_l = bm.loops.layers.uv.new("UVMap")
    face_m = []
    N = 152

    def _warp(u, neg_ext, pos_ext):
        v = 0.10 * u + 0.90 * (u * u * u)
        return v * (neg_ext if v < 0.0 else pos_ext)

    xs = [_warp(-1.0 + 2.0 * i / N, 38000.0, 18000.0) for i in range(N + 1)]
    ys = [_warp(-1.0 + 2.0 * j / N, 40000.0, 26000.0) for j in range(N + 1)]
    verts = [[None] * (N + 1) for _ in range(N + 1)]
    for j, fy in enumerate(ys):
        for i, fx in enumerate(xs):
            gz = terr.ground_z(fx, fy)
            verts[j][i] = bm.verts.new((fx, fy, gz - 3.2 if gz > 1.2 else -4.5))
    sc = 1.0 / 60.0
    for j in range(N):
        for i in range(N):
            v00, v10, v11, v01 = verts[j][i], verts[j][i + 1], verts[j + 1][i + 1], verts[j + 1][i]
            for tri in ((v00, v10, v11), (v00, v11, v01)):
                if max(v.co.z for v in tri) < -3.0:
                    continue
                f = bm.faces.new(tri)
                set_face_uvs(f, uv_l, [(v.co.x * sc, v.co.y * sc) for v in tri])
                face_m.append((f, 0))
    finalize_uv_mesh("AvalonLandmass", bm, face_m, [mats["Mat_Hillside"]], enforce_up=True)

    # Ocean horizon plane at z=0.0
    bm_w = bmesh.new()
    uv_w = bm_w.loops.layers.uv.new("UVMap")
    H = 65000.0
    w0 = bm_w.verts.new((-H, -H, 0.0))
    w1 = bm_w.verts.new((H, -H, 0.0))
    w2 = bm_w.verts.new((H, H, 0.0))
    w3 = bm_w.verts.new((-H, H, 0.0))
    fw = bm_w.faces.new((w0, w1, w2, w3))
    set_face_uvs(fw, uv_w, [(0, 0), (800, 0), (800, 800), (0, 800)])
    finalize_uv_mesh("AvalonOcean", bm_w, [(fw, 0)], [mats["Mat_Water"]], enforce_up=True)

    bpy.ops.export_scene.gltf(
        filepath=out_path, export_format="GLB", export_yup=True,
        export_apply=True, export_materials="EXPORT",
    )
    print(f"[backdrop] exported -> {out_path} ({os.path.getsize(out_path)/1024:.1f} KB)")


# ---------------------------------------------------------------------------
# Per-Chunk Mesh Builder (Roads + Sidewalks + Markings + Signals + Stops + Buildings)
# ---------------------------------------------------------------------------
def build_chunk(cx, cz, chunk_data, terr, mats, out_glb):
    for o in list(bpy.data.objects):
        bpy.data.objects.remove(o, do_unlink=True)
    for m in list(bpy.data.meshes):
        bpy.data.meshes.remove(m, do_unlink=True)

    x0, x1, y0, y1 = chunk_bounds_blender(cx, cz)
    is_metro = (abs(cx) <= 3 and abs(cz) <= 3)
    is_core = (abs(cx) <= 1 and abs(cz) <= 1)
    surf = ChunkSurface(x0, x1, y0, y1, terr, N=40 if is_core else (28 if is_metro else 20))

    c_roads = chunk_data["roads"]
    c_juncs = chunk_data["juncs"]
    c_blds = chunk_data["blds"]
    c_parks = chunk_data["parks"]
    c_lakes = chunk_data["lakes"]
    c_piers = chunk_data["piers"]
    c_stops = chunk_data["stops"]
    c_sigs = chunk_data["sigs"]
    c_lights = chunk_data["lighthouses"]

    stats = {}

    # 1. ChunkTerrain-col (exact barycentric conformal grid!)
    bm = bmesh.new()
    uv_l = bm.loops.layers.uv.new("UVMap")
    fm = []
    N = surf.N
    verts = [[bm.verts.new((surf.x0 + i * surf.dx, surf.y0 + j * surf.dy, surf.grid_z[j][i]))
              for i in range(N + 1)] for j in range(N + 1)]

    def in_park(px, py):
        for ring, (px0, py0, px1, py1) in c_parks:
            if px0 <= px <= px1 and py0 <= py <= py1 and point_in_poly(px, py, ring):
                return True
        return False

    is_downtown = (abs(cx) == 0 and abs(cz) == 0)
    sc_t = 1.0 / 12.0
    for j in range(N):
        for i in range(N):
            v00, v10, v11, v01 = verts[j][i], verts[j][i + 1], verts[j + 1][i + 1], verts[j + 1][i]
            for tri in ((v00, v10, v11), (v00, v11, v01)):
                # Skip triangles flush with or below ocean level so ChunkTerrain never Z-fights with AvalonOcean
                if max(v.co.z for v in tri) <= 0.12:
                    continue
                mx = (tri[0].co.x + tri[1].co.x + tri[2].co.x) / 3.0
                my = (tri[0].co.y + tri[1].co.y + tri[2].co.y) / 3.0
                mz = (tri[0].co.z + tri[1].co.z + tri[2].co.z) / 3.0
                mi = 0 if (is_downtown and mz >= 1.5 and mz < 45.0 and -420.0 <= mx <= 420.0 and -220.0 <= my <= 320.0 and not in_park(mx, my)) else 1
                f = bm.faces.new(tri)
                set_face_uvs(f, uv_l, [(v.co.x * sc_t, v.co.y * sc_t) for v in tri])
                fm.append((f, mi))
    _, stats["ChunkTerrain-col"] = finalize_uv_mesh("ChunkTerrain-col", bm, fm, [mats["Mat_UrbanGround"], mats["Mat_Hillside"]], enforce_up=True)

    # 2. ChunkRoads-col (flush roads clipped cleanly per chunk with 65m border overlap)
    rx0, rx1, ry0, ry1 = x0 - 65.0, x1 + 65.0, y0 - 65.0, y1 + 65.0

    def clip_road_to_chunk(pts):
        runs = []
        cur = []
        for idx_p, (px, py) in enumerate(pts):
            inside = (rx0 <= px <= rx1 and ry0 <= py <= ry1)
            # Also keep point if edge crosses chunk box
            cross = False
            if not inside and idx_p > 0:
                ax, ay = pts[idx_p - 1]
                if rx0 <= ax <= rx1 and ry0 <= ay <= ry1:
                    cross = True
            if not inside and idx_p + 1 < len(pts):
                bx, by = pts[idx_p + 1]
                if rx0 <= bx <= rx1 and ry0 <= by <= ry1:
                    cross = True
            if inside or cross:
                cur.append((px, py))
            else:
                if len(cur) >= 2:
                    runs.append(cur)
                cur = []
        if len(cur) >= 2:
            runs.append(cur)
        return runs

    clipped_roads = []
    for r in c_roads:
        for run in clip_road_to_chunk(r["pts"]):
            cr = dict(r)
            cr["pts"] = run
            clipped_roads.append(cr)

    bm = bmesh.new()
    uv_l = bm.loops.layers.uv.new("UVMap")
    fm = []
    WING_W = 0.65
    for r in clipped_roads:
        pts = resample_polyline(r["pts"], 22.0)
        if len(pts) < 2:
            continue
        hw = r["width"] * 0.5
        prio = r["prio"]
        nrm = _perp_offsets(pts)
        cum = [0.0]
        for k in range(1, len(pts)):
            cum.append(cum[-1] + math.hypot(pts[k][0] - pts[k - 1][0], pts[k][1] - pts[k - 1][1]))
        lw, lt, rt, rw = [], [], [], []
        for (px, py), (nx, ny) in zip(pts, nrm):
            lx, ly = px + nx * hw, py + ny * hw
            rx, ry = px - nx * hw, py - ny * hw
            wx0, wy0 = px + nx * (hw + WING_W), py + ny * (hw + WING_W)
            wx1, wy1 = px - nx * (hw + WING_W), py - ny * (hw + WING_W)
            lt.append(bm.verts.new((lx, ly, surf.surface_z(lx, ly) + 0.028 + prio)))
            rt.append(bm.verts.new((rx, ry, surf.surface_z(rx, ry) + 0.028 + prio)))
            lw.append(bm.verts.new((wx0, wy0, surf.surface_z(wx0, wy0) - 0.03)))
            rw.append(bm.verts.new((wx1, wy1, surf.surface_z(wx1, wy1) - 0.03)))
        for i in range(len(pts) - 1):
            v0, v1 = cum[i] / 9.0, cum[i + 1] / 9.0
            f = bm.faces.new((lt[i], rt[i], rt[i + 1], lt[i + 1]))
            set_face_uvs(f, uv_l, [(0, v0), (1, v0), (1, v1), (0, v1)])
            fm.append((f, 0))
            fl = bm.faces.new((lw[i], lt[i], lt[i + 1], lw[i + 1]))
            set_face_uvs(fl, uv_l, [(0.15, v0), (0.20, v0), (0.20, v1), (0.15, v1)])
            fm.append((fl, 0))
            fr = bm.faces.new((rt[i], rw[i], rw[i + 1], rt[i + 1]))
            set_face_uvs(fr, uv_l, [(0.80, v0), (0.85, v0), (0.85, v1), (0.80, v1)])
            fm.append((fr, 0))

    # Junction asphalt pads
    for j in c_juncs:
        if not (j["named"] or j["deg"] >= 3):
            continue
        jx, jy, pr = j["x"], j["y"], j["pad_r"]
        cv = bm.verts.new((jx, jy, surf.surface_z(jx, jy) + 0.042))
        rv, ev = [], []
        for k in range(6):
            ang = 2.0 * math.pi * k / 6
            px, py = jx + math.cos(ang) * pr, jy + math.sin(ang) * pr
            ex, ey = jx + math.cos(ang) * (pr + 0.65), jy + math.sin(ang) * (pr + 0.65)
            rv.append(bm.verts.new((px, py, surf.surface_z(px, py) + 0.042)))
            ev.append(bm.verts.new((ex, ey, surf.surface_z(ex, ey) - 0.02)))
        for k in range(6):
            kn = (k + 1) % 6
            f = bm.faces.new((cv, rv[k], rv[kn]))
            set_face_uvs(f, uv_l, [(0.5, 0.5), (0.65, 0.5), (0.5, 0.65)])
            fm.append((f, 0))
            fe = bm.faces.new((rv[k], ev[k], ev[kn], rv[kn]))
            set_face_uvs(fe, uv_l, [(0.4, 0.4), (0.6, 0.4), (0.6, 0.6), (0.4, 0.6)])
            fm.append((fe, 0))
    _, stats["ChunkRoads-col"] = finalize_uv_mesh("ChunkRoads-col", bm, fm, [mats["Mat_Asphalt"]], enforce_up=True)

    # Spatial grid for chunk junctions & markings
    cj_cell = 24.0
    cj_grid = {}
    for j in c_juncs:
        gx, gy = int(math.floor(j["x"] / cj_cell)), int(math.floor(j["y"] / cj_cell))
        cj_grid.setdefault((gx, gy), []).append(j)

    # 3. ChunkSidewalks-col (Metro core avenues & collectors only, zero lip & zero junction cross-cut!)
    if is_metro:
        bm = bmesh.new()
        uv_l = bm.loops.layers.uv.new("UVMap")
        fm = []

        def in_junc(px, py):
            gx, gy = int(math.floor(px / cj_cell)), int(math.floor(py / cj_cell))
            for ox in (-1, 0, 1):
                for oy in (-1, 0, 1):
                    for j in cj_grid.get((gx + ox, gy + oy), ()):
                        if math.hypot(px - j["x"], py - j["y"]) < j["r"]:
                            return True
            return False

        seg_cell = 24.0
        seg_grid = {}
        for r in clipped_roads:
            hw = r["width"] * 0.5
            pts = r["pts"]
            pad = hw + 1.0
            for i in range(len(pts) - 1):
                ax, ay = pts[i]
                bx, by = pts[i + 1]
                rec = (r["id"], hw, ax, ay, bx, by)
                gx0 = int(math.floor((min(ax, bx) - pad) / seg_cell))
                gx1 = int(math.floor((max(ax, bx) + pad) / seg_cell))
                gy0 = int(math.floor((min(ay, by) - pad) / seg_cell))
                gy1 = int(math.floor((max(ay, by) + pad) / seg_cell))
                for gx in range(gx0, gx1 + 1):
                    for gy in range(gy0, gy1 + 1):
                        seg_grid.setdefault((gx, gy), []).append(rec)

        def hits_other(px, py, own_id):
            gx, gy = int(math.floor(px / seg_cell)), int(math.floor(py / seg_cell))
            for rid, hw, ax, ay, bx, by in seg_grid.get((gx, gy), ()):
                if rid == own_id:
                    continue
                if seg_dist_sq(px, py, ax, ay, bx, by) < (hw + 0.35) ** 2:
                    return True
            return False

        for r in clipped_roads:
            if not (r["class"] in ARTERY or r["name"] in MAIN_AVS or is_downtown):
                continue
            if r["class"] == "service":
                continue
            pts = resample_polyline(r["pts"], 18.0)
            if len(pts) < 2:
                continue
            hw = r["width"] * 0.5
            nrm = _perp_offsets(pts)
            cum = [0.0]
            for k in range(1, len(pts)):
                cum.append(cum[-1] + math.hypot(pts[k][0] - pts[k - 1][0], pts[k][1] - pts[k - 1][1]))
            for sgn in (1.0, -1.0):
                for i in range(len(pts) - 1):
                    x0s, y0s = pts[i]
                    x1s, y1s = pts[i + 1]
                    nx0, ny0 = nrm[i][0] * sgn, nrm[i][1] * sgn
                    nx1, ny1 = nrm[i + 1][0] * sgn, nrm[i + 1][1] * sgn
                    mx = 0.5 * (x0s + x1s) + 0.5 * (nx0 + nx1) * (hw + 1.4)
                    my = 0.5 * (y0s + y1s) + 0.5 * (ny0 + ny1) * (hw + 1.4)
                    if in_junc(mx, my) or hits_other(mx, my, r["id"]):
                        continue
                    mx_e = 0.5 * (x0s + x1s) + 0.5 * (nx0 + nx1) * (hw + 0.35)
                    my_e = 0.5 * (y0s + y1s) + 0.5 * (ny0 + ny1) * (hw + 0.35)
                    if hits_other(mx_e, my_e, r["id"]):
                        continue

                    def ptv(px, py, nx, ny, off, dz):
                        ax, ay = px + nx * off, py + ny * off
                        return bm.verts.new((ax, ay, surf.surface_z(ax, ay) + dz))

                    a0, a1 = ptv(x0s, y0s, nx0, ny0, hw, 0.027), ptv(x1s, y1s, nx1, ny1, hw, 0.027)
                    b0, b1 = ptv(x0s, y0s, nx0, ny0, hw + 0.48, 0.090), ptv(x1s, y1s, nx1, ny1, hw + 0.48, 0.090)
                    c0, c1 = ptv(x0s, y0s, nx0, ny0, hw + 3.0, 0.008), ptv(x1s, y1s, nx1, ny1, hw + 3.0, 0.008)
                    v0, v1 = cum[i] / 4.2, cum[i + 1] / 4.2
                    fc = bm.faces.new((a0, a1, b1, b0))
                    set_face_uvs(fc, uv_l, [(0, v0), (0, v1), (0.08, v1), (0.08, v0)])
                    fm.append((fc, 0))
                    fs = bm.faces.new((b0, b1, c1, c0))
                    set_face_uvs(fs, uv_l, [(0.08, v0), (0.08, v1), (0.98, v1), (0.98, v0)])
                    fm.append((fs, 0))
        _, stats["ChunkSidewalks-col"] = finalize_uv_mesh("ChunkSidewalks-col", bm, fm, [mats["Mat_Sidewalk"]], enforce_up=True)

    # 4. ChunkMarkings (Double-yellow lines + >=65m spaced crosswalks + inland lakes!)
    bm = bmesh.new()
    fm = []

    def near_junc(px, py):
        gx, gy = int(math.floor(px / cj_cell)), int(math.floor(py / cj_cell))
        for ox in (-1, 0, 1):
            for oy in (-1, 0, 1):
                for j in cj_grid.get((gx + ox, gy + oy), ()):
                    if math.hypot(px - j["x"], py - j["y"]) < j["pad_r"] + 0.5:
                        return True
        return False

    half = 0.09
    for r in clipped_roads:
        if not (r["class"] in ARTERY or r["name"] in MAIN_AVS):
            continue
        double = r["class"] in ARTERY or r["name"] in {"Water Street", "Duckworth Street", "Harbour Drive"}
        pts = resample_polyline(r["pts"], 14.0 if is_downtown else 28.0)
        if len(pts) < 2:
            continue
        nrm = _perp_offsets(pts)
        offsets = (-0.23, 0.23) if double else (0.0,)
        for i in range(len(pts) - 1):
            mx = 0.5 * (pts[i][0] + pts[i + 1][0])
            my = 0.5 * (pts[i][1] + pts[i + 1][1])
            if near_junc(mx, my):
                continue
            for off in offsets:
                cx0 = pts[i][0] + nrm[i][0] * off; cy0 = pts[i][1] + nrm[i][1] * off
                cx1 = pts[i + 1][0] + nrm[i + 1][0] * off; cy1 = pts[i + 1][1] + nrm[i + 1][1] * off
                a0 = bm.verts.new((cx0 + nrm[i][0] * half, cy0 + nrm[i][1] * half, surf.surface_z(cx0, cy0) + 0.048 + r["prio"]))
                b0 = bm.verts.new((cx0 - nrm[i][0] * half, cy0 - nrm[i][1] * half, surf.surface_z(cx0, cy0) + 0.048 + r["prio"]))
                a1 = bm.verts.new((cx1 + nrm[i + 1][0] * half, cy1 + nrm[i + 1][1] * half, surf.surface_z(cx1, cy1) + 0.048 + r["prio"]))
                b1 = bm.verts.new((cx1 - nrm[i + 1][0] * half, cy1 - nrm[i + 1][1] * half, surf.surface_z(cx1, cy1) + 0.048 + r["prio"]))
                fm.append((bm.faces.new((a0, b0, b1, a1)), 0))

    # Zebra crosswalks ONLY at well-spaced junctions where j["has_crosswalk"] is True!
    cw_juncs = [j for j in c_juncs if j["has_crosswalk"]]
    for r in clipped_roads:
        if not (r["class"] in ARTERY or r["name"] in MAIN_AVS):
            continue
        pts = r["pts"]
        hw = r["width"] * 0.5 - 0.7
        for i in range(len(pts) - 1):
            ax, ay = pts[i]; bx, by = pts[i + 1]
            dx, dy = bx - ax, by - ay
            seg = math.hypot(dx, dy)
            if seg < 10.0:
                continue
            tx, ty = dx / seg, dy / seg
            nx, ny = -ty, tx
            for end_pt, sgn in ((pts[i], 1.0), (pts[i + 1], -1.0)):
                for j in cw_juncs:
                    if math.hypot(end_pt[0] - j["x"], end_pt[1] - j["y"]) < 5.0:
                        ccx = end_pt[0] + tx * sgn * (j["pad_r"] + 0.65)
                        ccy = end_pt[1] + ty * sgn * (j["pad_r"] + 0.65)
                        for b in (-2.4, -0.8, 0.8, 2.4):
                            if abs(b) > hw:
                                continue
                            bx0 = ccx + nx * b - tx * 1.15; by0 = ccy + ny * b - ty * 1.15
                            bx1 = ccx + nx * b + tx * 1.15; by1 = ccy + ny * b + ty * 1.15
                            z = surf.surface_z(ccx + nx * b, ccy + ny * b) + 0.052 + r["prio"]
                            v0 = bm.verts.new((bx0 - nx * 0.34, by0 - ny * 0.34, z))
                            v1 = bm.verts.new((bx0 + nx * 0.34, by0 + ny * 0.34, z))
                            v2 = bm.verts.new((bx1 + nx * 0.34, by1 + ny * 0.34, z))
                            v3 = bm.verts.new((bx1 - nx * 0.34, by1 - ny * 0.34, z))
                            fm.append((bm.faces.new((v0, v1, v2, v3)), 1))
                        break
    _, stats["ChunkMarkings"] = finalize_uv_mesh("ChunkMarkings", bm, fm, [mats["Mat_RoadYellow"], mats["Mat_RoadWhite"]], enforce_up=True)

    # 5. ChunkBuildings-col (GTA architectural buildings + plinths + eaves + awnings + landmarks!)
    b_mats_names = (
        JELLY_MATS + ["Mat_BrickCommercial", "Mat_StoneCommercial", "Mat_OfficeTower",
                      "Mat_RoofSlate", "Mat_LandmarkStone", "Mat_Awning", "Mat_CopperSpire"]
    )
    b_mats = [mats[n] for n in b_mats_names]
    bi = {n: k for k, n in enumerate(b_mats_names)}
    bm = bmesh.new()
    uv_l = bm.loops.layers.uv.new("UVMap")
    fm = []

    b_bud = 22500 if is_downtown else (12000 if is_metro else 6000)
    tris_est = 0
    # Prioritize named landmarks, waterfront/core blocks, then footprint area
    c_blds_sorted = sorted(
        c_blds,
        key=lambda b: (
            1 if (b["name"] or b["btag"] == "cathedral") else 0,
            1 if math.hypot(b["cx"], b["cy"]) < 650.0 else 0,
            b["area"],
        ),
        reverse=True,
    )

    def add_prism(verts_2d, z0, z1, wall_mi, top_mi, tile_w=8.0, top_sc=0.12, full_h=True):
        n = len(verts_2d)
        bot = [bm.verts.new((px, py, z0)) for px, py in verts_2d]
        top = [bm.verts.new((px, py, z1)) for px, py in verts_2d]
        h = max(0.2, z1 - z0)
        for ii in range(n):
            jj = (ii + 1) % n
            el = math.hypot(verts_2d[jj][0] - verts_2d[ii][0], verts_2d[jj][1] - verts_2d[ii][1])
            ur = float(max(1, round(el / tile_w)))
            vt = 1.0 if full_h else clamp(h / 4.0, 0.25, 2.0)
            f = bm.faces.new((bot[ii], bot[jj], top[jj], top[ii]))
            set_face_uvs(f, uv_l, [(0, 0), (ur, 0), (ur, vt), (0, vt)])
            fm.append((f, wall_mi))
        if top_mi is not None:
            ft = bm.faces.new(tuple(top))
            set_face_uvs(ft, uv_l, [(px * top_sc, py * top_sc) for px, py in verts_2d])
            fm.append((ft, top_mi))
        return bot, top

    # Precompute awning segments inside chunk
    awn_segs = []
    if is_downtown:
        for r in c_roads:
            if r["name"] in AWNING_STREETS:
                pts = r["pts"]
                for k in range(len(pts) - 1):
                    awn_segs.append((pts[k][0], pts[k][1], pts[k + 1][0], pts[k + 1][1]))

    for b in c_blds_sorted:
        ring = b["ring"]
        n = len(ring)
        tags = b["tags"]
        name = b["name"]
        btag = b["btag"]
        is_special = ("Basilica" in name or "The Rooms" in name or "Anglican Cathedral" in name
                      or "Gower Street United" in name or btag == "cathedral")
        czs = [surf.surface_z(px, py) for px, py in ring]
        min_z, max_z = min(czs), max(czs)
        d_harb = math.hypot(b["cx"], b["cy"])
        comm = (d_harb < 480.0 and b["area"] > 65.0) or btag in ("office", "hotel", "commercial")

        est = 2 * n + 8 + (10 if comm else 4)
        if not is_special and tris_est + est > b_bud:
            continue
        tris_est += est

        # Building height
        levels = None
        if "building:levels" in tags:
            try:
                levels = float(str(tags["building:levels"]).split(";")[0])
            except ValueError:
                pass
        rh = None
        if "height" in tags:
            try:
                rh = float(str(tags["height"]).split()[0])
            except ValueError:
                pass
        if rh and 3.0 <= rh <= 80.0:
            roof_h = rh
        elif levels and 1 <= levels <= 20:
            roof_h = levels * 3.3
        elif comm:
            roof_h = 9.8 + (b["area"] % 65.0) / 65.0 * 5.6
        else:
            roof_h = 6.8 + (b["area"] % 35.0) / 35.0 * 3.2

        base_z = min_z - 3.0
        plinth_z = max_z + 0.30
        top_z = plinth_z + roof_h

        if "Basilica" in name or "Anglican" in name or "Church" in name or btag == "cathedral":
            wall_mi = bi["Mat_LandmarkStone"] if "Anglican" in name else (bi["Mat_StoneCommercial"] if "Basilica" in name else bi["Mat_BrickCommercial"])
            tw = 10.0
        elif "Rooms" in name or roof_h >= 16.5 or btag in ("office", "hotel"):
            wall_mi = bi["Mat_OfficeTower"]
            tw = 11.0
        elif comm:
            wall_mi = bi["Mat_BrickCommercial"] if (b["id"] % 3 != 1) else bi["Mat_StoneCommercial"]
            tw = 9.0
        else:
            wall_mi = bi[JELLY_MATS[b["id"] % len(JELLY_MATS)]]
            tw = 7.8

        has_plinth = (max_z - min_z > 0.45) or comm or is_special
        if has_plinth:
            add_prism(ring, base_z, plinth_z, bi["Mat_LandmarkStone"], None, tile_w=5.0, full_h=False)
            fz0 = plinth_z
        else:
            fz0 = min_z - 0.15

        has_setback = (not is_special and roof_h > 17.5 and b["area"] > 220.0)
        main_top = plinth_z + (roof_h * 0.65 if has_setback else roof_h)
        add_prism(ring, fz0, main_top, wall_mi, bi["Mat_RoofSlate"] if (has_setback or (n > 4 and not comm)) else None,
                  tile_w=tw, full_h=True)

        if has_setback:
            up_r = _inset_ring(ring, -min(3.5, math.sqrt(b["area"]) * 0.14))
            add_prism(up_r, main_top, top_z, wall_mi, bi["Mat_RoofSlate"], tile_w=tw, full_h=True)
        elif comm or is_special:
            corn = _inset_ring(ring, 0.25)
            add_prism(corn, main_top - 0.38, main_top + 0.16, bi["Mat_LandmarkStone"], bi["Mat_RoofSlate"], tile_w=5.0, full_h=False)
        elif n == 4:
            eaves = _inset_ring(ring, 0.24)
            etop = [bm.verts.new((px, py, main_top)) for px, py in eaves]
            p = [v.co.copy() for v in etop]
            e0 = (p[1] - p[0]).length + (p[3] - p[2]).length
            e1 = (p[2] - p[1]).length + (p[0] - p[3]).length
            rh_g = clamp(roof_h * 0.22, 1.3, 2.4)
            if e0 >= e1:
                m0, m1 = (p[0] + p[3]) * 0.5, (p[1] + p[2]) * 0.5
                m0.z += rh_g; m1.z += rh_g
                r0, r1 = bm.verts.new(m0), bm.verts.new(m1)
                for q in ((etop[0], etop[1], r1, r0), (etop[2], etop[3], r0, r1)):
                    fr = bm.faces.new(q)
                    set_face_uvs(fr, uv_l, [(0, 0), (2, 0), (2, 2), (0, 2)])
                    fm.append((fr, bi["Mat_RoofSlate"]))
                for g in ((etop[1], etop[2], r1), (etop[3], etop[0], r0)):
                    fg = bm.faces.new(g)
                    set_face_uvs(fg, uv_l, [(0.35, 0.45), (0.65, 0.45), (0.50, 0.62)])
                    fm.append((fg, wall_mi))
            else:
                m0, m1 = (p[0] + p[1]) * 0.5, (p[2] + p[3]) * 0.5
                m0.z += rh_g; m1.z += rh_g
                r0, r1 = bm.verts.new(m0), bm.verts.new(m1)
                for q in ((etop[1], etop[2], r1, r0), (etop[3], etop[0], r0, r1)):
                    fr = bm.faces.new(q)
                    set_face_uvs(fr, uv_l, [(0, 0), (2, 0), (2, 2), (0, 2)])
                    fm.append((fr, bi["Mat_RoofSlate"]))
                for g in ((etop[0], etop[1], r0), (etop[2], etop[3], r1)):
                    fg = bm.faces.new(g)
                    set_face_uvs(fg, uv_l, [(0.35, 0.45), (0.65, 0.45), (0.50, 0.62)])
                    fm.append((fg, wall_mi))

        # Awnings on Water/Duckworth/George shops
        if awn_segs and b["area"] >= 55.0 and not is_special:
            best_seg = None
            best_d2 = 22.0 ** 2
            for ax, ay, bx, by in awn_segs:
                d2 = seg_dist_sq(b["cx"], b["cy"], ax, ay, bx, by)
                if d2 < best_d2:
                    best_d2 = d2
                    best_seg = (ax, ay, bx, by)
            if best_seg is not None:
                ax, ay, bx, by = best_seg
                best_e = None
                bd = 1e9
                for ii in range(n):
                    p0, p1 = ring[ii], ring[(ii + 1) % n]
                    ex, ey = p1[0] - p0[0], p1[1] - p0[1]
                    el = math.hypot(ex, ey)
                    if el < 5.0:
                        continue
                    mx, my = 0.5 * (p0[0] + p1[0]), 0.5 * (p0[1] + p1[1])
                    onx, ony = ey / el, -ex / el
                    dd = seg_dist_sq(mx, my, ax, ay, bx, by)
                    if seg_dist_sq(mx + onx * 1.5, my + ony * 1.5, ax, ay, bx, by) < dd and dd < bd:
                        bd = dd
                        best_e = (p0, p1, onx, ony, el)
                if best_e is not None:
                    p0, p1, onx, ony, el = best_e
                    ap0 = (lerp(p0[0], p1[0], 0.12), lerp(p0[1], p1[1], 0.12))
                    ap1 = (lerp(p0[0], p1[0], 0.88), lerp(p0[1], p1[1], 0.88))
                    zw, zl = plinth_z + 3.2, plinth_z + 2.65
                    w0 = bm.verts.new((ap0[0], ap0[1], zw))
                    w1 = bm.verts.new((ap1[0], ap1[1], zw))
                    o1 = bm.verts.new((ap1[0] + onx * 1.25, ap1[1] + ony * 1.25, zl))
                    o0 = bm.verts.new((ap0[0] + onx * 1.25, ap0[1] + ony * 1.25, zl))
                    d1 = bm.verts.new((ap1[0] + onx * 1.25, ap1[1] + ony * 1.25, zl - 0.28))
                    d0 = bm.verts.new((ap0[0] + onx * 1.25, ap0[1] + ony * 1.25, zl - 0.28))
                    ur = float(max(1, round(el * 0.76 / 2.2)))
                    fa = bm.faces.new((w0, w1, o1, o0))
                    set_face_uvs(fa, uv_l, [(0, 1), (ur, 1), (ur, 0.15), (0, 0.15)])
                    fm.append((fa, bi["Mat_Awning"]))
                    fv = bm.faces.new((o0, o1, d1, d0))
                    set_face_uvs(fv, uv_l, [(0, 0.15), (ur, 0.15), (ur, 0), (0, 0)])
                    fm.append((fv, bi["Mat_Awning"]))

        # Landmark towers/spires
        if "Basilica" in name or btag == "cathedral":
            best_f = None
            bsc = -1e9
            for ii in range(n):
                p0, p1 = ring[ii], ring[(ii + 1) % n]
                ex, ey = p1[0] - p0[0], p1[1] - p0[1]
                el = math.hypot(ex, ey) or 1.0
                onx, ony = ey / el, -ex / el
                sc = (onx * 0.4 - ony * 0.9) * min(el, 28.0)
                if sc > bsc:
                    bsc = sc
                    best_f = (p0, p1, ex / el, ey / el, onx, ony)
            if best_f:
                p0, p1, txu, tyu, onx, ony = best_f
                mxf, myf = 0.5 * (p0[0] + p1[0]), 0.5 * (p0[1] + p1[1])
                for side in (-7.5, 7.5):
                    tcx, tcy = mxf - onx * 3.0 + txu * side, myf - ony * 3.0 + tyu * side
                    tbox = [(tcx - 2.8, tcy - 2.8), (tcx + 2.8, tcy - 2.8), (tcx + 2.8, tcy + 2.8), (tcx - 2.8, tcy + 2.8)]
                    add_prism(tbox, main_top - 1.0, main_top + 15.0, bi["Mat_LandmarkStone"], bi["Mat_CopperSpire"], 5.0, full_h=False)
                    sb = [bm.verts.new((px, py, main_top + 15.0)) for px, py in _inset_ring(tbox, -0.35)]
                    ap = bm.verts.new((tcx, tcy, main_top + 24.5))
                    for k in range(4):
                        fm.append((bm.faces.new((sb[k], sb[(k + 1) % 4], ap)), bi["Mat_CopperSpire"]))
        elif "Anglican Cathedral" in name or "Gower Street United" in name:
            sx_c, sy_c = b["cx"], b["cy"]
            sbox = [(sx_c - 2.5, sy_c - 2.5), (sx_c + 2.5, sy_c - 2.5), (sx_c + 2.5, sy_c + 2.5), (sx_c - 2.5, sy_c + 2.5)]
            add_prism(sbox, main_top - 1.0, main_top + 12.0, wall_mi, bi["Mat_CopperSpire"], 5.0, full_h=False)
            sb = [bm.verts.new((px, py, main_top + 12.0)) for px, py in _inset_ring(sbox, -0.3)]
            ap = bm.verts.new((sx_c, sy_c, main_top + 24.0))
            for k in range(4):
                fm.append((bm.faces.new((sb[k], sb[(k + 1) % 4], ap)), bi["Mat_CopperSpire"]))
        elif "The Rooms" in name:
            rcx, rcy = b["cx"], b["cy"]
            rbox = [(rcx - 10.0, rcy - 8.0), (rcx + 10.0, rcy - 8.0), (rcx + 10.0, rcy + 8.0), (rcx - 10.0, rcy + 8.0)]
            _, etop = add_prism(rbox, main_top, main_top + 6.5, bi["Mat_OfficeTower"], None, 8.0, full_h=True)
            m0 = bm.verts.new((rcx - 10.0, rcy, main_top + 12.5))
            m1 = bm.verts.new((rcx + 10.0, rcy, main_top + 12.5))
            for q in ((etop[0], etop[1], m1, m0), (etop[2], etop[3], m0, m1)):
                fr = bm.faces.new(q)
                set_face_uvs(fr, uv_l, [(0, 0), (2, 0), (2, 2), (0, 2)])
                fm.append((fr, bi["Mat_CopperSpire"]))

    _, stats["ChunkBuildings-col"] = finalize_uv_mesh("ChunkBuildings-col", bm, fm, b_mats, enforce_up=False)

    # 6. ChunkProps (Piers, Stop Signs, Traffic Light Poles/Heads, Cabot Tower, Lighthouses, Lakes, Streetlamps, Pines!)
    p_names = [
        "Mat_LandmarkStone", "Mat_RoofSlate", "Mat_StopSign", "Mat_TrafficLight",
        "Mat_LampGlow", "Mat_PineFoliage", "Mat_Wharf", "Mat_Water", "Mat_Jelly_Coral", "Mat_Jelly_Cream"
    ]
    p_mats = [mats[n] for n in p_names]
    pi = {n: k for k, n in enumerate(p_names)}
    bm = bmesh.new()
    uv_l = bm.loops.layers.uv.new("UVMap")
    fm = []

    def add_box(px, py, z0, z1, rx, ry, mi):
        bb = [bm.verts.new((px - rx, py - ry, z0)), bm.verts.new((px + rx, py - ry, z0)),
              bm.verts.new((px + rx, py + ry, z0)), bm.verts.new((px - rx, py + ry, z0))]
        tt = [bm.verts.new((px - rx, py - ry, z1)), bm.verts.new((px + rx, py - ry, z1)),
              bm.verts.new((px + rx, py + ry, z1)), bm.verts.new((px - rx, py + ry, z1))]
        fm.append((bm.faces.new((bb[3], bb[2], bb[1], bb[0])), mi))
        fm.append((bm.faces.new((tt[0], tt[1], tt[2], tt[3])), mi))
        for k in range(4):
            kn = (k + 1) % 4
            sf = bm.faces.new((bb[k], bb[kn], tt[kn], tt[k]))
            set_face_uvs(sf, uv_l, [(0, 0), (1, 0), (1, 1), (0, 1)])
            fm.append((sf, mi))

    def add_oriented_quad(px, py, z0, z1, width, nx, ny, mi):
        # Double-sided textured sign plate facing (nx, ny)
        tx, ty = -ny, nx
        hw = width * 0.5
        v0 = bm.verts.new((px - tx * hw, py - ty * hw, z0))
        v1 = bm.verts.new((px + tx * hw, py + ty * hw, z0))
        v2 = bm.verts.new((px + tx * hw, py + ty * hw, z1))
        v3 = bm.verts.new((px - tx * hw, py - ty * hw, z1))
        fq = bm.faces.new((v0, v1, v2, v3))
        set_face_uvs(fq, uv_l, [(0, 0), (1, 0), (1, 1), (0, 1)])
        fm.append((fq, mi))

    # Helper to find nearest road tangent for orienting stops & traffic signals!
    def road_dir_at(px, py):
        best_d2 = 1e9
        best_dir = (1.0, 0.0)
        for r in clipped_roads:
            pts = r["pts"]
            for k in range(len(pts) - 1):
                ax, ay = pts[k]; bx, by = pts[k + 1]
                d2 = seg_dist_sq(px, py, ax, ay, bx, by)
                if d2 < best_d2:
                    best_d2 = d2
                    dx, dy = bx - ax, by - ay
                    ln = math.hypot(dx, dy) or 1.0
                    best_dir = (dx / ln, dy / ln)
        return best_dir

    # A. Stop Signs (from real OSM stop nodes + collector junction approaches)
    stop_list = list(c_stops)
    for j in c_juncs:
        if j.get("has_stop") and len(stop_list) < 75:
            dx, dy = road_dir_at(j["x"], j["y"])
            nx, ny = -dy, dx
            stop_list.append((j["x"] + nx * (j["pad_r"] + 0.4), j["y"] + ny * (j["pad_r"] + 0.4)))
    for stx, sty in stop_list[:80]:
        dx, dy = road_dir_at(stx, sty)
        # Offset onto road right shoulder slightly
        nx, ny = -dy, dx
        px, py = stx + nx * 1.4, sty + ny * 1.4
        pz = surf.surface_z(px, py)
        add_box(px, py, pz - 0.2, pz + 2.45, 0.055, 0.055, pi["Mat_RoofSlate"])
        add_oriented_quad(px, py, pz + 2.10, pz + 2.85, 0.75, dx, dy, pi["Mat_StopSign"])

    # B. Traffic Light Cantilever Poles + Signal Housings (static mesh; dynamic bulbs spawned by Godot!)
    sig_manifest_chunk = []
    for sx, sy in c_sigs[:30]:
        dx, dy = road_dir_at(sx, sy)
        nx, ny = -dy, dx
        px, py = sx + nx * 5.8, sy + ny * 5.8
        pz = surf.surface_z(px, py)
        # Vertical pole + true oriented overhead cantilever arm toward road center
        add_box(px, py, pz - 0.2, pz + 5.6, 0.12, 0.12, pi["Mat_RoofSlate"])
        ax0, ay0 = px, py
        ax1, ay1 = px - nx * 4.8, py - ny * 4.8
        ahw = 0.10
        z_arm0, z_arm1 = pz + 5.30, pz + 5.50
        ab = [
            bm.verts.new((ax0 - dx * ahw, ay0 - dy * ahw, z_arm0)),
            bm.verts.new((ax0 + dx * ahw, ay0 + dy * ahw, z_arm0)),
            bm.verts.new((ax1 + dx * ahw, ay1 + dy * ahw, z_arm0)),
            bm.verts.new((ax1 - dx * ahw, ay1 - dy * ahw, z_arm0)),
        ]
        at = [
            bm.verts.new((ax0 - dx * ahw, ay0 - dy * ahw, z_arm1)),
            bm.verts.new((ax0 + dx * ahw, ay0 + dy * ahw, z_arm1)),
            bm.verts.new((ax1 + dx * ahw, ay1 + dy * ahw, z_arm1)),
            bm.verts.new((ax1 - dx * ahw, ay1 - dy * ahw, z_arm1)),
        ]
        fm.append((bm.faces.new((ab[3], ab[2], ab[1], ab[0])), pi["Mat_RoofSlate"]))
        fm.append((bm.faces.new((at[0], at[1], at[2], at[3])), pi["Mat_RoofSlate"]))
        for kk in range(4):
            kn = (kk + 1) % 4
            fm.append((bm.faces.new((ab[kk], ab[kn], at[kn], at[kk])), pi["Mat_RoofSlate"]))
        # Signal box face facing oncoming traffic
        lx, ly = px - nx * 4.2, py - ny * 4.2
        add_oriented_quad(lx, ly, pz + 4.3, pz + 5.3, 0.48, dx, dy, pi["Mat_TrafficLight"])
        sig_manifest_chunk.append({
            "pos": [round(lx, 2), round(pz + 4.8, 2), round(-ly, 2)],
            "yaw_rad": round(math.atan2(dx, -dy), 4),
            "chunk": f"{cx},{cz}",
        })

    # C. Cabot Tower on Signal Hill headland!
    tx_cab, ty_cab = project_world(-52.6819, 47.5701)
    if x0 <= tx_cab < x1 and y0 <= ty_cab < y1:
        tz = surf.surface_z(tx_cab, ty_cab)
        add_box(tx_cab, ty_cab, tz - 3.0, tz + 10.5, 4.6, 4.6, pi["Mat_LandmarkStone"])
        add_box(tx_cab, ty_cab, tz + 10.5, tz + 15.6, 3.1, 3.1, pi["Mat_LandmarkStone"])
        add_box(tx_cab - 3.4, ty_cab - 3.4, tz + 10.5, tz + 18.0, 1.3, 1.3, pi["Mat_LandmarkStone"])
        add_box(tx_cab, ty_cab, tz + 15.6, tz + 23.5, 0.12, 0.12, pi["Mat_RoofSlate"])

    # D. Iconic Lighthouses (Cape Spear, Fort Amherst, Ferryland, Cape Race)
    for l_name, l_lat, l_lon, l_sc in c_lights:
        lx, ly = project_world(l_lon, l_lat)
        lz = surf.surface_z(lx, ly)
        add_box(lx, ly, lz - 2.0, lz + 9.0 * l_sc, 2.8 * l_sc, 2.8 * l_sc, pi["Mat_Jelly_Cream"])
        add_box(lx, ly, lz + 9.0 * l_sc, lz + 12.2 * l_sc, 2.1 * l_sc, 2.1 * l_sc, pi["Mat_Jelly_Coral"])
        add_box(lx, ly, lz + 12.2 * l_sc, lz + 13.8 * l_sc, 1.4 * l_sc, 1.4 * l_sc, pi["Mat_LampGlow"])

    # E. Piers in St. John's Harbour / Portugal Cove
    for pr in c_piers[:35]:
        pts = pr["pts"]
        if len(pts) < 2:
            continue
        if pr["closed"] and len(pts) >= 3:
            ring = ensure_ccw(simplify_ring(pts, 1.2))
            if len(ring) >= 3:
                top = [bm.verts.new((px, py, 2.55)) for px, py in ring]
                bot = [bm.verts.new((px, py, -0.5)) for px, py in ring]
                ft = bm.faces.new(top)
                set_face_uvs(ft, uv_l, [(px / 6.0, py / 6.0) for px, py in ring])
                fm.append((ft, pi["Mat_Wharf"]))
                for k in range(len(ring)):
                    kn = (k + 1) % len(ring)
                    fm.append((bm.faces.new((bot[k], bot[kn], top[kn], top[k])), pi["Mat_LandmarkStone"]))
        else:
            rpts = resample_polyline(pts, 16.0)
            nrm = _perp_offsets(rpts)
            lt, rt = [], []
            for (px, py), (nx, ny) in zip(rpts, nrm):
                lt.append(bm.verts.new((px + nx * 4.0, py + ny * 4.0, 2.55)))
                rt.append(bm.verts.new((px - nx * 4.0, py - ny * 4.0, 2.55)))
            for k in range(len(rpts) - 1):
                fp = bm.faces.new((lt[k], rt[k], rt[k + 1], lt[k + 1]))
                set_face_uvs(fp, uv_l, [(0, 0), (1, 0), (1, 1), (0, 1)])
                fm.append((fp, pi["Mat_Wharf"]))

    # F. Inland lakes (Quidi Vidi Lake, Mundy Pond, Long Pond, Windsor Lake, Avalon ponds!)
    for l_ring, _ in c_lakes[:18]:
        if len(l_ring) < 3:
            continue
        lz = min(surf.surface_z(px, py) for px, py in l_ring) + 0.25
        lv = [bm.verts.new((px, py, max(1.2, lz))) for px, py in l_ring]
        fl = bm.faces.new(lv)
        set_face_uvs(fl, uv_l, [(px / 40.0, py / 40.0) for px, py in l_ring])
        fm.append((fl, pi["Mat_Water"]))

    # G. Streetlamps along Main Avenues (Downtown / Metro) + Pine trees in parks
    if is_metro:
        lcnt = 0
        for r in clipped_roads:
            if r["name"] not in MAIN_AVS:
                continue
            rpts = resample_polyline(r["pts"], 14.0)
            nrm = _perp_offsets(rpts)
            acc = 55.0
            last = None
            for (px, py), (nx, ny) in zip(rpts, nrm):
                if last:
                    acc += math.hypot(px - last[0], py - last[1])
                last = (px, py)
                if acc < 62.0:
                    continue
                acc = 0.0
                if lcnt >= (45 if is_downtown else 22):
                    break
                side = 1.0 if (lcnt % 2 == 0) else -1.0
                off = r["width"] * 0.5 + 0.85
                lx, ly = px + nx * off * side, py + ny * off * side
                lz = surf.surface_z(lx, ly)
                add_box(lx, ly, lz - 0.2, lz + 4.8, 0.09, 0.09, pi["Mat_RoofSlate"])
                add_box(lx - nx * side * 0.5, ly - ny * side * 0.5, lz + 4.75, lz + 5.10, 0.22, 0.22, pi["Mat_LampGlow"])
                lcnt += 1

        t_cnt = 0
        for ring, (px0, py0, px1, py1) in c_parks[:6]:
            px = max(x0, px0) + 18.0
            while px < min(x1, px1) - 18.0 and t_cnt < 30:
                py = max(y0, py0) + 18.0
                while py < min(y1, py1) - 18.0 and t_cnt < 30:
                    if point_in_poly(px, py, ring):
                        pz = surf.surface_z(px, py)
                        add_box(px, py, pz - 0.2, pz + 1.8, 0.22, 0.22, pi["Mat_LandmarkStone"])
                        rc = 2.2
                        c0 = bm.verts.new((px - rc, py - rc, pz + 1.5))
                        c1 = bm.verts.new((px + rc, py - rc, pz + 1.5))
                        c2 = bm.verts.new((px + rc, py + rc, pz + 1.5))
                        c3 = bm.verts.new((px - rc, py + rc, pz + 1.5))
                        ap = bm.verts.new((px, py, pz + 6.5))
                        for aa, bb in ((c0, c1), (c1, c2), (c2, c3), (c3, c0)):
                            fm.append((bm.faces.new((aa, bb, ap)), pi["Mat_PineFoliage"]))
                        t_cnt += 1
                    py += 46.0
                px += 46.0

    _, stats["ChunkProps"] = finalize_uv_mesh("ChunkProps", bm, fm, p_mats, enforce_up=False)

    bpy.ops.export_scene.gltf(
        filepath=out_glb, export_format="GLB", export_yup=True,
        export_apply=True, export_materials="EXPORT",
    )
    total_tris = sum(stats.values())
    return total_tris, stats, sig_manifest_chunk


def _render_verification(terr, chunk_dir, manifest_chunks):
    """Render verification views combining Downtown (0,0) + Signal Hill (1,0) +
    Southside Hills (0,1)/(1,1) + Avalon backdrop WITH crisp textures attached!"""
    for o in list(bpy.data.objects):
        bpy.data.objects.remove(o, do_unlink=True)
    for m in list(bpy.data.meshes):
        bpy.data.meshes.remove(m, do_unlink=True)

    for fname in ("avalon_backdrop.glb", "c_0_0.glb", "c_1_0.glb", "c_0_1.glb", "c_1_1.glb", "c_-1_0.glb", "c_0_-1.glb", "c_-1_1.glb", "c_-1_-1.glb", "c_1_-1.glb"):
        fp = os.path.join(chunk_dir, fname)
        if os.path.isfile(fp):
            bpy.ops.import_scene.gltf(filepath=fp)

    # Bind real PNG textures to imported materials for crisp Blender EEVEE verification
    tex_map = {
        "Mat_Asphalt": "tex_asphalt.png",
        "Mat_Sidewalk": "tex_sidewalk.png",
        "Mat_UrbanGround": "tex_urban_ground.png",
        "Mat_Hillside": "tex_hillside.png",
        "Mat_Wharf": "tex_wharf.png",
        "Mat_Water": "tex_water.png",
        "Mat_RoofSlate": "tex_roof_slate.png",
        "Mat_BrickCommercial": "tex_facade_brick.png",
        "Mat_StoneCommercial": "tex_facade_stone.png",
        "Mat_OfficeTower": "tex_facade_office.png",
        "Mat_Awning": "tex_awning.png",
        "Mat_LandmarkStone": "tex_landmark_stone.png",
        "Mat_StopSign": "tex_stop_sign.png",
        "Mat_TrafficLight": "tex_traffic_light.png",
        "Mat_Jelly_Mustard": "tex_jelly_mustard.png",
        "Mat_Jelly_Coral": "tex_jelly_coral.png",
        "Mat_Jelly_Teal": "tex_jelly_teal.png",
        "Mat_Jelly_Cobalt": "tex_jelly_cobalt.png",
        "Mat_Jelly_Mint": "tex_jelly_mint.png",
        "Mat_Jelly_Cream": "tex_jelly_cream.png",
    }
    for mat in bpy.data.materials:
        clean = mat.name.split(".")[0]
        tf = tex_map.get(clean)
        if tf:
            p = os.path.join(TEX_DIR, tf)
            if os.path.isfile(p):
                mat.use_nodes = True
                nt = mat.node_tree
                bsdf = nt.nodes.get("Principled BSDF")
                if bsdf:
                    tx = nt.nodes.new("ShaderNodeTexImage")
                    tx.image = bpy.data.images.load(p, check_existing=True)
                    tx.interpolation = "Closest"
                    nt.links.new(tx.outputs["Color"], bsdf.inputs["Base Color"])

    scene = bpy.context.scene
    world = bpy.data.worlds.new("StJohnsSky")
    scene.world = world
    world.use_nodes = True
    bg = world.node_tree.nodes.get("Background")
    if bg:
        bg.inputs["Color"].default_value = (0.58, 0.70, 0.85, 1.0)
        bg.inputs["Strength"].default_value = 0.85
    sdata = bpy.data.lights.new("Sun", "SUN")
    sdata.energy = 3.2
    sun = bpy.data.objects.new("Sun", sdata)
    scene.collection.objects.link(sun)
    sun.rotation_euler = (math.radians(48), math.radians(10), math.radians(-35))

    scene.render.engine = "BLENDER_EEVEE"
    scene.eevee.taa_render_samples = 16
    scene.render.resolution_x = 960
    scene.render.resolution_y = 540
    cam_d = bpy.data.cameras.new("Cam")
    cam = bpy.data.objects.new("Cam", cam_d)
    scene.collection.objects.link(cam)
    scene.camera = cam

    def aim(loc, tgt, lens=26.0):
        cam_d.lens = lens
        cam.location = Vector(loc)
        cam.rotation_euler = (Vector(tgt) - Vector(loc)).to_track_quat("-Z", "Y").to_euler()

    # Shot 1: Downtown + Harbour + REAL Southside Hills (aiming SSE across piers onto 187m Southside wall!)
    aim((-260.0, 260.0, 125.0), (420.0, -560.0, 55.0), lens=21.0)
    scene.render.filepath = os.path.join(SCRATCH, "avalon_harbour_southside.png")
    bpy.ops.render.render(write_still=True)

    # Shot 2: Water St / Prescott St junction with traffic signals & awnings
    z0 = terr.ground_z(88.76, -17.42)
    aim((76.0, -26.0, z0 + 2.8), (155.0, 26.0, z0 + 4.5), lens=28.0)
    scene.render.filepath = os.path.join(SCRATCH, "avalon_downtown.png")
    bpy.ops.render.render(write_still=True)


def main():
    args = parse_args()
    t0 = time.time()
    os.makedirs(CHUNK_OUT_DIR, exist_ok=True)
    os.makedirs(os.path.dirname(MANIFEST_OUT), exist_ok=True)

    for col in (bpy.data.objects, bpy.data.collections, bpy.data.materials,
                bpy.data.meshes, bpy.data.lights, bpy.data.cameras,
                bpy.data.worlds, bpy.data.images):
        for item in list(col):
            try:
                col.remove(item)
            except Exception:
                pass

    terr = AvalonTerrain(DEM_NPZ)
    roads, nid_ways, buildings, parks, lakes, piers, stops, signals, places = load_world_osm()
    print(f"[world] Loaded roads={len(roads)} blds={len(buildings)} parks={len(parks)} lakes={len(lakes)} piers={len(piers)}")
    terr.register_roads_elevation(roads)
    junctions, sig_clusters, stop_pts = compute_junctions(roads, nid_ways, stops, signals)
    print(f"[world] Junctions={len(junctions)} signals={len(sig_clusters)} stops={len(stop_pts)} cw_juncs={sum(1 for j in junctions if j['has_crosswalk'])}")

    mats = build_shared_blender_mats()
    backdrop_glb = os.path.join(CHUNK_OUT_DIR, "avalon_backdrop.glb")
    build_backdrop_glb(terr, mats, backdrop_glb)

    # Bucket elements into 2000m x 2000m chunks (with road segment overlap so borders are seamless)
    chunks = {}
    def get_c(cx, cz):
        return chunks.setdefault((cx, cz), {
            "roads": [], "juncs": [], "blds": [], "parks": [],
            "lakes": [], "piers": [], "stops": [], "sigs": [], "lighthouses": [],
        })

    for r in roads:
        pts = r["pts"]
        seen = set()
        for px, py in pts:
            # Assign each road to chunks it visits (with 120m border overlap so cross-border roads connect!)
            c0x, c0z = chunk_coords_godot(px - 120.0, py - 120.0)
            c1x, c1z = chunk_coords_godot(px + 120.0, py + 120.0)
            for cxx in range(min(c0x, c1x), max(c0x, c1x) + 1):
                for czz in range(min(c0z, c1z), max(c0z, c1z) + 1):
                    if (cxx, czz) not in seen:
                        seen.add((cxx, czz))
                        get_c(cxx, czz)["roads"].append(r)

    for j in junctions:
        cx, cz = chunk_coords_godot(j["x"], j["y"])
        if (cx, cz) in chunks:
            chunks[(cx, cz)]["juncs"].append(j)
    for b in buildings:
        cx, cz = chunk_coords_godot(b["cx"], b["cy"])
        if (cx, cz) in chunks:
            chunks[(cx, cz)]["blds"].append(b)
    for pk in parks:
        cx, cz = chunk_coords_godot((pk[1][0] + pk[1][2]) * 0.5, (pk[1][1] + pk[1][3]) * 0.5)
        if (cx, cz) in chunks:
            chunks[(cx, cz)]["parks"].append(pk)
    for lk in lakes:
        cx, cz = chunk_coords_godot((lk[1][0] + lk[1][2]) * 0.5, (lk[1][1] + lk[1][3]) * 0.5)
        if (cx, cz) in chunks:
            chunks[(cx, cz)]["lakes"].append(lk)
    for pr in piers:
        px, py = pr["pts"][0]
        cx, cz = chunk_coords_godot(px, py)
        if (cx, cz) in chunks:
            chunks[(cx, cz)]["piers"].append(pr)
    for st in stop_pts:
        cx, cz = chunk_coords_godot(st[0], st[1])
        if (cx, cz) in chunks:
            chunks[(cx, cz)]["stops"].append(st)
    for sg in sig_clusters:
        cx, cz = chunk_coords_godot(sg[0], sg[1])
        if (cx, cz) in chunks:
            chunks[(cx, cz)]["sigs"].append(sg)
    for l_info in LIGHTHOUSES:
        lx, ly = project_world(l_info[2], l_info[1])
        cx, cz = chunk_coords_godot(lx, ly)
        get_c(cx, cz)["lighthouses"].append(l_info)

    # Sort chunks nearest Downtown (0,0) first
    sorted_keys = sorted(chunks.keys(), key=lambda k: k[0] * k[0] + k[1] * k[1])
    print(f"[world] Total populated 2km chunks across Avalon = {len(sorted_keys)}", flush=True)
    existing_manifest = {}
    if args.core_only and os.path.isfile(MANIFEST_OUT):
        existing_manifest = json.load(open(MANIFEST_OUT, "r", encoding="utf-8"))
        sorted_keys = [k for k in sorted_keys if abs(k[0]) <= 1 and abs(k[1]) <= 1]
    elif args.max_chunks > 0:
        sorted_keys = sorted_keys[:args.max_chunks]

    print(f"[world] Exporting {len(sorted_keys)} populated 2km chunks ...", flush=True)
    manifest_chunks = dict(existing_manifest.get("chunks", {}))
    rebuilt_keys = {f"{cx},{cz}" for cx, cz in sorted_keys}
    all_signals = [s for s in existing_manifest.get("signals", []) if s.get("chunk") not in rebuilt_keys]
    for idx_k, (cx, cz) in enumerate(sorted_keys):
        cname = f"c_{cx}_{cz}.glb"
        out_glb = os.path.join(CHUNK_OUT_DIR, cname)
        tris, stats, sigs_c = build_chunk(cx, cz, chunks[(cx, cz)], terr, mats, out_glb)
        key = f"{cx},{cz}"
        manifest_chunks[key] = {
            "cx": cx, "cz": cz,
            "glb": f"res://assets/models/avalon/{cname}",
            "tris": tris,
        }
        all_signals.extend(sigs_c)
        if idx_k % 10 == 0 or (cx == 0 and cz == 0) or args.core_only:
            print(f"  chunk {key:8s} ({idx_k+1}/{len(sorted_keys)}) tris={tris:6d} blds={len(chunks[(cx, cz)]['blds']):5d} roads={len(chunks[(cx, cz)]['roads']):5d} sigs={len(sigs_c)}", flush=True)

    # Compute exact Water Street spawn (wheels rest flush at sz - 0.04; +0.08 drops 12cm smoothly!)
    sx, sy = 88.761, -17.421
    sz = terr.ground_z(sx, sy)
    spawn_meta = {
        "street": "Water Street (Downtown St. John's)",
        "pos": [round(sx, 3), round(sz + 0.08, 3), round(-sy, 3)],
        "yaw_rad": 2.51907,
    }

    manifest = {
        "chunk_size": CHUNK_SIZE,
        "half_offset": HALF_OFFSET,
        "stream_radius": 1,
        "backdrop_glb": "res://assets/models/avalon/avalon_backdrop.glb",
        "spawn": spawn_meta,
        "chunks": manifest_chunks,
        "signals": all_signals,
        "places": places,
    }
    with open(MANIFEST_OUT, "w", encoding="utf-8") as f:
        json.dump(manifest, f, separators=(",", ":"))
    with open(DEFAULT_META, "w", encoding="utf-8") as f:
        json.dump({
            "source": "OpenStreetMap + AWS Terrarium DEM",
            "chunk_count": len(manifest_chunks),
            "spawn_godot_pos": spawn_meta["pos"],
            "spawn_godot_yaw_rad": spawn_meta["yaw_rad"],
            "signal_count": len(all_signals),
            "stop_count": len(stop_pts),
            "total_roads": len(roads),
            "total_buildings": len(buildings),
        }, f, indent=2)

    print(f"[world] Exported {len(manifest_chunks)} chunks in {time.time() - t0:.1f}s -> {MANIFEST_OUT}")
    if not args.skip_renders and "0,0" in manifest_chunks:
        _render_verification(terr, CHUNK_OUT_DIR, manifest_chunks)
    print("AVALON_WORLD_DONE")


if __name__ == "__main__":
    main()
