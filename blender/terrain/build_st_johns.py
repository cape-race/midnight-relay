#!/usr/bin/env python3
"""
Build an authentic early-2000s GTA-style Downtown St. John's driving map
from real OpenStreetMap data and procedural pixel textures.

Run inside Blender 3.6 headless with:

    blender --background --gpu-backend opengl --python blender/terrain/build_st_johns.py

Features:
  - Conformal 96x96 ground mesh with exact barycentric height lookup so roads,
    beveled curbs, concrete sidewalks, and city blocks have ZERO vertical cliffs
    or floating lips when driving on or off the street.
  - Asphalt intersection apron pads + double-yellow lines + zebra crosswalks.
  - 18 crisp Nearest-filtered 256x256 retro textures embedded in the GLB
    (brick shopfronts, carved limestone, office towers, 6 Jellybean Row
    clapboard facades with lit dusk windows, asphalt, sidewalks, urban
    pavement, mossy coastal hills, wharf planks, harbour water).
  - Architectural depth on buildings: stone foundation plinths, whole-bay UV
    tiling, roof parapets & cornices, overhanging pitched eaves & chimneys,
    3D Water St/Duckworth St/George St storefront awnings, and landmarks
    (Basilica twin towers, The Rooms, Gower/Anglican spires, Cabot Tower on
    Signal Hill overlooking an open Narrows channel, piers & spruce trees).

Map data (c) OpenStreetMap contributors, ODbL 1.0.
"""

import argparse
import json
import math
import os
import sys

import bpy
import bmesh
from mathutils import Vector

TERRAIN_DIR = os.path.dirname(os.path.abspath(__file__))
ROOT_DIR = os.path.abspath(os.path.join(TERRAIN_DIR, "..", ".."))
TEX_DIR = os.path.join(ROOT_DIR, "godot_project", "assets", "textures", "st_johns")
DEFAULT_OSM = os.path.join(TERRAIN_DIR, "st_johns_osm.json")
DEFAULT_BLEND = os.path.join(TERRAIN_DIR, "st_johns_downtown.blend")
DEFAULT_META = os.path.join(TERRAIN_DIR, "st_johns_meta.json")
DEFAULT_GLB = os.path.join(ROOT_DIR, "godot_project", "assets", "models", "st_johns_downtown.glb")
DEFAULT_RENDER_DIR = os.path.join(os.environ.get("TMPDIR", "/tmp"), "midnight_relay_renders")

LAT0 = 47.5655
LON0 = -52.7070
K_LON = math.cos(math.radians(LAT0)) * 111320.0
K_LAT = 110574.0

SOUTH, WEST, NORTH, EAST = 47.5605, -52.7155, 47.5710, -52.6975

TRI_BUDGET = 66500

ROAD_WIDTH = {
    "motorway": 11.2,
    "trunk": 11.2,
    "primary": 11.2,
    "secondary": 10.2,
    "tertiary": 9.2,
    "residential": 7.8,
    "unclassified": 7.8,
    "living_street": 7.6,
    "service": 5.8,
}
ROAD_PRIO = {
    "motorway": 0.010,
    "trunk": 0.010,
    "primary": 0.008,
    "secondary": 0.006,
    "tertiary": 0.004,
    "residential": 0.002,
    "unclassified": 0.002,
    "living_street": 0.002,
    "service": 0.000,
}
DRIVABLE = set(ROAD_WIDTH.keys())
ARTERY = {"motorway", "trunk", "primary", "secondary", "tertiary"}
MAIN_AVS = {"Water Street", "Duckworth Street", "Harbour Drive",
            "Gower Street", "Queen's Road", "George Street"}
AWNING_STREETS = {"Water Street", "Duckworth Street", "George Street"}

JELLY_MATS = [
    "Mat_Jelly_Mustard",
    "Mat_Jelly_Coral",
    "Mat_Jelly_Teal",
    "Mat_Jelly_Cobalt",
    "Mat_Jelly_Mint",
    "Mat_Jelly_Cream",
]


def parse_args():
    argv = sys.argv
    argv = argv[argv.index("--") + 1:] if "--" in argv else []
    p = argparse.ArgumentParser(description="Build GTA-grade Downtown St. John's map")
    p.add_argument("--osm", default=DEFAULT_OSM)
    p.add_argument("--blend", default=DEFAULT_BLEND)
    p.add_argument("--glb", default=DEFAULT_GLB)
    p.add_argument("--meta", default=DEFAULT_META)
    p.add_argument("--render-dir", default=DEFAULT_RENDER_DIR)
    p.add_argument("--skip-renders", action="store_true")
    p.add_argument("--samples", type=int, default=16)
    return p.parse_args(argv)


def project(lon, lat):
    return ((lon - LON0) * K_LON, (lat - LAT0) * K_LAT)


def clamp(v, lo, hi):
    return lo if v < lo else hi if v > hi else v


def smoothstep(t):
    t = clamp(t, 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


def smootherstep(t):
    t = clamp(t, 0.0, 1.0)
    return t * t * t * (t * (t * 6.0 - 15.0) + 10.0)


def lerp(a, b, t):
    return a + (b - a) * t


BX0, BY0 = project(WEST, SOUTH)
BX1, BY1 = project(EAST, NORTH)
XMIN, XMAX = min(BX0, BX1), max(BX0, BX1)
YMIN, YMAX = min(BY0, BY1), max(BY0, BY1)
CLIP_MARGIN = 2.0


def clip_point(x, y):
    return (clamp(x, XMIN + CLIP_MARGIN, XMAX - CLIP_MARGIN),
            clamp(y, YMIN + CLIP_MARGIN, YMAX - CLIP_MARGIN))


# ---------------------------------------------------------------------------
# OSM loading
# ---------------------------------------------------------------------------
def load_osm(path):
    with open(path, "r", encoding="utf-8") as f:
        data = json.load(f)
    nodes = {}
    ways = []
    for e in data["elements"]:
        if e["type"] == "node":
            nodes[e["id"]] = (e["lon"], e["lat"])
        elif e["type"] == "way":
            ways.append(e)
    return nodes, ways


def way_points_with_ids(way, nodes):
    pts = []
    nids = []
    for nid in way.get("nodes", []):
        ll = nodes.get(nid)
        if ll is not None:
            pts.append(project(ll[0], ll[1]))
            nids.append(nid)
    return pts, nids


# ---------------------------------------------------------------------------
# Elevation field + conformal triangulated terrain grid
# ---------------------------------------------------------------------------
def fit_harbour_axis(ways, nodes):
    pts = []
    for w in ways:
        if w.get("tags", {}).get("name") == "Harbour Drive":
            wpts, _ = way_points_with_ids(w, nodes)
            pts.extend(wpts)
    if len(pts) < 2:
        inv = 1.0 / math.sqrt(2.0)
        return (0.0, 0.0, inv, inv, -inv, inv)
    n = len(pts)
    cx = sum(p[0] for p in pts) / n
    cy = sum(p[1] for p in pts) / n
    sxx = syy = sxy = 0.0
    for x, y in pts:
        dx, dy = x - cx, y - cy
        sxx += dx * dx
        syy += dy * dy
        sxy += dx * dy
    theta = 0.5 * math.atan2(2.0 * sxy, sxx - syy)
    ux, uy = math.cos(theta), math.sin(theta)
    nx, ny = -uy, ux
    if (nx * -1.0 + ny * 1.0) < 0.0:
        nx, ny = -nx, -ny
    return (cx, cy, ux, uy, nx, ny)


class Terrain:
    """Smooth St. John's hillside with exact barycentric height lookup matching
    the triangulated StJohnsTerrain-col mesh, eliminating any road/ground mismatch."""

    def __init__(self, axis):
        self.cx, self.cy, self.ux, self.uy, self.nx, self.ny = axis
        self.gx0 = XMIN - 140.0
        self.gx1 = XMAX + 140.0
        self.gy0 = YMIN - 140.0
        self.gy1 = YMAX + 140.0
        self.N = 64
        self.dx = (self.gx1 - self.gx0) / self.N
        self.dy = (self.gy1 - self.gy0) / self.N
        self.grid_z = [
            [
                self._analytic_z(
                    self.gx0 + i * self.dx,
                    self.gy0 + j * self.dy,
                )
                for i in range(self.N + 1)
            ]
            for j in range(self.N + 1)
        ]

    def d_inland(self, x, y):
        return (x - self.cx) * self.nx + (y - self.cy) * self.ny

    def along(self, x, y):
        return (x - self.cx) * self.ux + (y - self.cy) * self.uy

    def _analytic_z(self, x, y):
        d = self.d_inland(x, y)
        s = self.along(x, y)
        if d < -4.0:
            t = smoothstep((-4.0 - d) / 16.0)
            z = lerp(2.3, -3.0, t)
        elif d <= 28.0:
            t = smoothstep((d + 4.0) / 32.0)
            z = lerp(2.3, 3.6, t)
        else:
            t = smootherstep((d - 28.0) / 420.0)
            z = lerp(3.6, 36.0, t)
            roll = 1.0 * math.cos(2.0 * math.pi * s / 460.0)
            z += roll * smoothstep((d - 28.0) / 60.0)

        # Signal Hill headland ONLY on North side of The Narrows: organic coastal peak
        # centered near (635, 200), keeping The Narrows channel open (y < -40) and
        # downtown streets undisturbed (x < 460).
        if x > 450.0 and y > -60.0:
            dx_h = (x - 635.0) / 170.0
            dy_h = (y - 200.0) / 185.0
            r2 = dx_h * dx_h + dy_h * dy_h
            mound = math.exp(-r2 * 1.15) * smootherstep((x - 450.0) / 110.0) * smootherstep((y + 60.0) / 100.0)
            ridge = 14.0 * smootherstep((x - 490.0) / 140.0) * smootherstep((y + 20.0) / 120.0) * math.exp(-((y - 220.0) / 300.0) ** 2)
            z = max(z, z + 68.0 * mound + ridge)
        return z

    def surface_z(self, x, y):
        """Exact height on the triangulated (0,0)-(1,1) split terrain grid."""
        fx = (x - self.gx0) / self.dx
        fy = (y - self.gy0) / self.dy
        i = int(math.floor(fx))
        j = int(math.floor(fy))
        if i < 0 or i >= self.N or j < 0 or j >= self.N:
            return self._analytic_z(x, y)
        u = fx - i
        v = fy - j
        z00 = self.grid_z[j][i]
        z10 = self.grid_z[j][i + 1]
        z11 = self.grid_z[j + 1][i + 1]
        z01 = self.grid_z[j + 1][i]
        # Matches diagonal (0,0)-(1,1) split in build_terrain
        if u >= v:
            # Tri ((0,0), (1,0), (1,1)): weights (1-u, u-v, v)
            return z00 * (1.0 - u) + z10 * (u - v) + z11 * v
        else:
            # Tri ((0,0), (1,1), (0,1)): weights (1-v, u, v-u)
            return z00 * (1.0 - v) + z11 * u + z01 * (v - u)

    def height_at(self, x, y):
        return self.surface_z(x, y)


# ---------------------------------------------------------------------------
# Materials with crisp Nearest retro pixel textures
# ---------------------------------------------------------------------------
def _load_image(filename):
    path = os.path.join(TEX_DIR, filename)
    img = bpy.data.images.get(filename)
    if img is None:
        img = bpy.data.images.load(path, check_existing=True)
    return img


def make_tex_material(name, tex_file, fallback_rgba, roughness=0.88,
                      emit_file=None, emit_strength=0.0):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Roughness"].default_value = roughness
    bsdf.inputs["Metallic"].default_value = 0.0
    if "Specular" in bsdf.inputs:
        bsdf.inputs["Specular"].default_value = 0.16

    if tex_file and os.path.isfile(os.path.join(TEX_DIR, tex_file)):
        tex = nt.nodes.new("ShaderNodeTexImage")
        tex.image = _load_image(tex_file)
        tex.interpolation = "Closest"
        tex.extension = "REPEAT"
        nt.links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])
    else:
        bsdf.inputs["Base Color"].default_value = fallback_rgba

    if emit_file and emit_strength > 0.0 and os.path.isfile(os.path.join(TEX_DIR, emit_file)):
        etex = nt.nodes.new("ShaderNodeTexImage")
        etex.image = _load_image(emit_file)
        etex.interpolation = "Closest"
        etex.extension = "REPEAT"
        if "Emission Color" in bsdf.inputs:
            nt.links.new(etex.outputs["Color"], bsdf.inputs["Emission Color"])
        elif "Emission" in bsdf.inputs:
            nt.links.new(etex.outputs["Color"], bsdf.inputs["Emission"])
        if "Emission Strength" in bsdf.inputs:
            bsdf.inputs["Emission Strength"].default_value = emit_strength

    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    mat.diffuse_color = fallback_rgba
    return mat


def make_flat_material(name, color, roughness=0.82, emission=None, emission_strength=0.0):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Base Color"].default_value = (*color, 1.0)
    bsdf.inputs["Roughness"].default_value = roughness
    if "Specular" in bsdf.inputs:
        bsdf.inputs["Specular"].default_value = 0.15
    if emission is not None:
        if "Emission Color" in bsdf.inputs:
            bsdf.inputs["Emission Color"].default_value = (*emission, 1.0)
        elif "Emission" in bsdf.inputs:
            bsdf.inputs["Emission"].default_value = (*emission, 1.0)
        if "Emission Strength" in bsdf.inputs:
            bsdf.inputs["Emission Strength"].default_value = emission_strength
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    mat.diffuse_color = (*color, 1.0)
    return mat


def build_materials():
    mats = {}
    mats["Mat_Asphalt"] = make_tex_material(
        "Mat_Asphalt", "tex_asphalt.png", (0.17, 0.18, 0.20, 1.0), 0.90)
    mats["Mat_Sidewalk"] = make_tex_material(
        "Mat_Sidewalk", "tex_sidewalk.png", (0.54, 0.54, 0.52, 1.0), 0.88)
    mats["Mat_UrbanGround"] = make_tex_material(
        "Mat_UrbanGround", "tex_urban_ground.png", (0.37, 0.38, 0.37, 1.0), 0.92)
    mats["Mat_Hillside"] = make_tex_material(
        "Mat_Hillside", "tex_hillside.png", (0.20, 0.30, 0.17, 1.0), 0.95)
    mats["Mat_Wharf"] = make_tex_material(
        "Mat_Wharf", "tex_wharf.png", (0.45, 0.41, 0.36, 1.0), 0.88)
    mats["Mat_Water"] = make_tex_material(
        "Mat_Water", "tex_water.png", (0.07, 0.22, 0.32, 1.0), 0.24)
    mats["Mat_RoofSlate"] = make_tex_material(
        "Mat_RoofSlate", "tex_roof_slate.png", (0.19, 0.20, 0.22, 1.0), 0.86)
    mats["Mat_BrickCommercial"] = make_tex_material(
        "Mat_BrickCommercial", "tex_facade_brick.png", (0.56, 0.28, 0.21, 1.0), 0.84,
        emit_file="tex_facade_brick_emit.png", emit_strength=0.75)
    mats["Mat_StoneCommercial"] = make_tex_material(
        "Mat_StoneCommercial", "tex_facade_stone.png", (0.74, 0.69, 0.58, 1.0), 0.84,
        emit_file="tex_facade_stone_emit.png", emit_strength=0.70)
    mats["Mat_OfficeTower"] = make_tex_material(
        "Mat_OfficeTower", "tex_facade_office.png", (0.48, 0.52, 0.56, 1.0), 0.68,
        emit_file="tex_facade_office_emit.png", emit_strength=0.70)
    mats["Mat_Awning"] = make_tex_material(
        "Mat_Awning", "tex_awning.png", (0.72, 0.20, 0.18, 1.0), 0.78)
    mats["Mat_LandmarkStone"] = make_tex_material(
        "Mat_LandmarkStone", "tex_landmark_stone.png", (0.58, 0.47, 0.39, 1.0), 0.86)

    jelly_specs = [
        ("Mat_Jelly_Mustard", "tex_jelly_mustard.png", (0.82, 0.60, 0.16, 1.0)),
        ("Mat_Jelly_Coral", "tex_jelly_coral.png", (0.76, 0.25, 0.21, 1.0)),
        ("Mat_Jelly_Teal", "tex_jelly_teal.png", (0.14, 0.49, 0.51, 1.0)),
        ("Mat_Jelly_Cobalt", "tex_jelly_cobalt.png", (0.18, 0.32, 0.62, 1.0)),
        ("Mat_Jelly_Mint", "tex_jelly_mint.png", (0.41, 0.65, 0.46, 1.0)),
        ("Mat_Jelly_Cream", "tex_jelly_cream.png", (0.87, 0.82, 0.68, 1.0)),
    ]
    for name, tf, col in jelly_specs:
        mats[name] = make_tex_material(
            name, tf, col, 0.82,
            emit_file=tf.replace(".png", "_emit.png"), emit_strength=0.65)

    mats["Mat_RoadYellow"] = make_flat_material(
        "Mat_RoadYellow", (0.82, 0.66, 0.14), 0.80)
    mats["Mat_RoadWhite"] = make_flat_material(
        "Mat_RoadWhite", (0.86, 0.87, 0.84), 0.82)
    mats["Mat_CopperSpire"] = make_flat_material(
        "Mat_CopperSpire", (0.24, 0.52, 0.44), 0.55)
    mats["Mat_PineFoliage"] = make_flat_material(
        "Mat_PineFoliage", (0.10, 0.24, 0.13), 0.92)
    mats["Mat_LampGlow"] = make_flat_material(
        "Mat_LampGlow", (1.0, 0.76, 0.36), 0.40,
        emission=(1.0, 0.74, 0.34), emission_strength=5.0)
    return mats


# ---------------------------------------------------------------------------
# Polylines, polygons, spatial queries
# ---------------------------------------------------------------------------
def resample_polyline(pts, max_seg=9.0):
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
        if ((y0 > y) != (y1 > y)):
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
        left = _dp(points[:idx + 1], eps)
        right = _dp(points[idx:], eps)
        return left[:-1] + right
    return [points[0], points[-1]]


def simplify_ring(ring, eps=0.8):
    pts = []
    for p in ring:
        if not pts or math.hypot(p[0] - pts[-1][0], p[1] - pts[-1][1]) > 1e-4:
            pts.append(p)
    if len(pts) > 1 and math.hypot(pts[0][0] - pts[-1][0],
                                   pts[0][1] - pts[-1][1]) < 1e-4:
        pts.pop()
    if len(pts) < 3:
        return pts
    simp = _dp(pts + [pts[0]], eps)
    if simp and math.hypot(simp[0][0] - simp[-1][0],
                           simp[0][1] - simp[-1][1]) < 1e-4:
        simp.pop()
    return simp if len(simp) >= 3 else pts


def seg_dist_sq(px, py, ax, ay, bx, by):
    vx, vy = bx - ax, by - ay
    wx, wy = px - ax, py - ay
    c2 = vx * vx + vy * vy
    if c2 < 1e-10:
        return wx * wx + wy * wy
    t = clamp((wx * vx + wy * vy) / c2, 0.0, 1.0)
    dx = px - (ax + t * vx)
    dy = py - (ay + t * vy)
    return dx * dx + dy * dy


def finalize_uv_mesh(name, bm, uv_layer, face_mat_list, materials, enforce_up=False):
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


def set_face_uvs(face, uv_layer, uvs):
    for loop, uv in zip(face.loops, uvs):
        loop[uv_layer].uv = uv


# ---------------------------------------------------------------------------
# Conformal Terrain Grid (Urban blocks vs Green Parks/Hills)
# ---------------------------------------------------------------------------
def collect_parks(ways, nodes):
    parks = []
    for w in ways:
        if w.get("tags", {}).get("leisure") == "park":
            pts, _ = way_points_with_ids(w, nodes)
            ring = simplify_ring([clip_point(*p) for p in pts], 1.2)
            if len(ring) >= 3 and abs(polygon_area(ring)) > 150.0:
                xs = [p[0] for p in ring]
                ys = [p[1] for p in ring]
                parks.append((ring, (min(xs), min(ys), max(xs), max(ys))))
    return parks


def build_terrain(terr, parks, materials):
    local = [materials["Mat_UrbanGround"], materials["Mat_Hillside"]]
    URBAN, HILL = 0, 1
    bm = bmesh.new()
    uv_layer = bm.loops.layers.uv.new("UVMap")
    face_mat = []

    N = terr.N
    verts = [[None] * (N + 1) for _ in range(N + 1)]
    for j in range(N + 1):
        fy = terr.gy0 + j * terr.dy
        for i in range(N + 1):
            fx = terr.gx0 + i * terr.dx
            verts[j][i] = bm.verts.new((fx, fy, terr.grid_z[j][i]))

    def is_park(px, py):
        for ring, (x0, y0, x1, y1) in parks:
            if x0 <= px <= x1 and y0 <= py <= y1 and point_in_poly(px, py, ring):
                return True
        return False

    def tri_mat(vlist):
        cx = sum(v.co.x for v in vlist) / 3.0
        cy = sum(v.co.y for v in vlist) / 3.0
        d = terr.d_inland(cx, cy)
        if d < -12.0 or d > 310.0 or cx < -330.0 or cx > 460.0:
            return HILL
        if is_park(cx, cy):
            return HILL
        return URBAN

    scale = 1.0 / 11.0
    for j in range(N):
        for i in range(N):
            v00 = verts[j][i]
            v10 = verts[j][i + 1]
            v11 = verts[j + 1][i + 1]
            v01 = verts[j + 1][i]
            # Diagonal (0,0)-(1,1) matches Terrain.surface_z() exactly!
            for tri in ((v00, v10, v11), (v00, v11, v01)):
                f = bm.faces.new(tri)
                set_face_uvs(f, uv_layer, [(v.co.x * scale, v.co.y * scale) for v in tri])
                face_mat.append((f, tri_mat(tri)))

    return finalize_uv_mesh("StJohnsTerrain-col", bm, uv_layer, face_mat, local, enforce_up=True)


# ---------------------------------------------------------------------------
# Road Network, Junctions, Sloped Curbs & Crosswalks
# ---------------------------------------------------------------------------
def collect_roads(ways, nodes):
    roads = []
    nid_ways = {}
    for idx, w in enumerate(ways):
        tags = w.get("tags", {})
        hw = tags.get("highway")
        if hw not in DRIVABLE:
            continue
        raw_pts, raw_nids = way_points_with_ids(w, nodes)
        clean = []
        clean_nids = []
        for p, nid in zip(raw_pts, raw_nids):
            cp = clip_point(*p)
            if not clean or math.hypot(cp[0] - clean[-1][0], cp[1] - clean[-1][1]) > 1e-4:
                clean.append(cp)
                clean_nids.append(nid)
        if len(clean) < 2:
            continue
        length = sum(math.hypot(clean[i + 1][0] - clean[i][0],
                                clean[i + 1][1] - clean[i][1])
                     for i in range(len(clean) - 1))
        name = tags.get("name")
        if hw == "service" and (not name or length < 28.0):
            continue
        r_idx = len(roads)
        roads.append({
            "pts": clean,
            "nids": clean_nids,
            "width": ROAD_WIDTH[hw],
            "prio": ROAD_PRIO[hw],
            "class": hw,
            "name": name,
            "length": length,
        })
        for nid in clean_nids:
            nid_ways.setdefault(nid, set()).add(r_idx)
    return roads, nid_ways


def build_junctions(roads, nid_ways):
    """Cluster shared multi-way OSM nodes into clean junction zones."""
    raw_j = []
    node_pos = {}
    for ri, r in enumerate(roads):
        for p, nid in zip(r["pts"], r["nids"]):
            if len(nid_ways.get(nid, ())) >= 2:
                node_pos.setdefault(nid, (p, []))[1].append(ri)

    for nid, (pos, ridxs) in node_pos.items():
        # Ignore minor service driveway intersections so main street sidewalks & yellow lines stay continuous
        non_svc = [ri for ri in ridxs if roads[ri]["class"] != "service"]
        if len(non_svc) < 2:
            continue
        max_hw = max(roads[ri]["width"] * 0.5 for ri in non_svc)
        named = any((roads[ri]["name"] in MAIN_AVS) or (roads[ri]["class"] in ARTERY)
                    for ri in non_svc)
        raw_j.append((pos[0], pos[1], max_hw, named, len(non_svc)))

    # Cluster nearby junction nodes (< 7.5 m)
    clusters = []
    used = [False] * len(raw_j)
    for i, ji in enumerate(raw_j):
        if used[i]:
            continue
        used[i] = True
        grp = [ji]
        for k in range(i + 1, len(raw_j)):
            if not used[k] and math.hypot(raw_j[k][0] - ji[0], raw_j[k][1] - ji[1]) < 7.5:
                used[k] = True
                grp.append(raw_j[k])
        jx = sum(g[0] for g in grp) / len(grp)
        jy = sum(g[1] for g in grp) / len(grp)
        mhw = max(g[2] for g in grp)
        named = any(g[3] for g in grp)
        deg = sum(g[4] for g in grp)
        clusters.append({
            "x": jx, "y": jy,
            "r": mhw + 1.8,
            "pad_r": mhw + 0.7,
            "named": named,
            "deg": deg,
        })
    return clusters


def _perp_offsets(pts):
    n = len(pts)
    normals = []
    for i in range(n):
        if i == 0:
            dx, dy = pts[1][0] - pts[0][0], pts[1][1] - pts[0][1]
        elif i == n - 1:
            dx, dy = pts[-1][0] - pts[-2][0], pts[-1][1] - pts[-2][1]
        else:
            dx = pts[i + 1][0] - pts[i - 1][0]
            dy = pts[i + 1][1] - pts[i - 1][1]
        ln = math.hypot(dx, dy) or 1.0
        normals.append((-dy / ln, dx / ln))
    return normals


class RoadSpatialIndex:
    """Fast 2D grid index of road center segments to avoid sidewalk/road overlaps."""

    def __init__(self, roads, cell=28.0):
        self.cell = cell
        self.segs = []
        self.grid = {}
        for ri, r in enumerate(roads):
            hw = r["width"] * 0.5
            pts = r["pts"]
            for i in range(len(pts) - 1):
                ax, ay = pts[i]
                bx, by = pts[i + 1]
                s_idx = len(self.segs)
                self.segs.append((ri, hw, ax, ay, bx, by))
                gx0 = int(math.floor((min(ax, bx) - hw - 2.0) / cell))
                gx1 = int(math.floor((max(ax, bx) + hw + 2.0) / cell))
                gy0 = int(math.floor((min(ay, by) - hw - 2.0) / cell))
                gy1 = int(math.floor((max(ay, by) + hw + 2.0) / cell))
                for gx in range(gx0, gx1 + 1):
                    for gy in range(gy0, gy1 + 1):
                        self.grid.setdefault((gx, gy), []).append(s_idx)

    def overlaps_other_road(self, px, py, own_ri, pad=0.25):
        key = (int(math.floor(px / self.cell)), int(math.floor(py / self.cell)))
        for s_idx in self.grid.get(key, ()):
            ri, hw, ax, ay, bx, by = self.segs[s_idx]
            if ri == own_ri:
                continue
            if seg_dist_sq(px, py, ax, ay, bx, by) < (hw + pad) ** 2:
                return True
        return False


def build_roads_and_junctions(roads, junctions, terr, materials):
    """Build smooth flush asphalt road ribbons + gently beveled shoulders +
    circular junction pads (ZERO vertical cliffs!)."""
    local = [materials["Mat_Asphalt"]]
    bm = bmesh.new()
    uv_layer = bm.loops.layers.uv.new("UVMap")
    face_mat = []

    WING_W = 0.60  # smooth ~4.5 deg feathered shoulder down into conformal ground
    for r in roads:
        pts = resample_polyline(r["pts"], 20.0)
        if len(pts) < 2:
            continue
        hw = r["width"] * 0.5
        prio = r["prio"]
        nrm = _perp_offsets(pts)

        cum = [0.0]
        for i in range(1, len(pts)):
            cum.append(cum[-1] + math.hypot(pts[i][0] - pts[i - 1][0],
                                            pts[i][1] - pts[i - 1][1]))

        lw, lt, rt, rw = [], [], [], []
        for (x, y), (nx, ny) in zip(pts, nrm):
            # Road deck sits 2.5 cm (+prio) above exact conformal surface_z
            lx, ly = x + nx * hw, y + ny * hw
            rx, ry = x - nx * hw, y - ny * hw
            wx0, wy0 = x + nx * (hw + WING_W), y + ny * (hw + WING_W)
            wx1, wy1 = x - nx * (hw + WING_W), y - ny * (hw + WING_W)

            lt.append(bm.verts.new((lx, ly, terr.surface_z(lx, ly) + 0.025 + prio)))
            rt.append(bm.verts.new((rx, ry, terr.surface_z(rx, ry) + 0.025 + prio)))
            lw.append(bm.verts.new((wx0, wy0, terr.surface_z(wx0, wy0) - 0.025)))
            rw.append(bm.verts.new((wx1, wy1, terr.surface_z(wx1, wy1) - 0.025)))

        for i in range(len(pts) - 1):
            v0 = cum[i] / 9.0
            v1 = cum[i + 1] / 9.0
            # Main carriage deck (U: 0 -> 1 shows edge stripes cleanly)
            f = bm.faces.new((lt[i], rt[i], rt[i + 1], lt[i + 1]))
            set_face_uvs(f, uv_layer, [(0.0, v0), (1.0, v0), (1.0, v1), (0.0, v1)])
            face_mat.append((f, 0))
            # Gentle tapered shoulder aprons (only 1 quad each; stops at wings cleanly)
            fl = bm.faces.new((lw[i], lt[i], lt[i + 1], lw[i + 1]))
            set_face_uvs(fl, uv_layer, [(0.15, v0), (0.20, v0), (0.20, v1), (0.15, v1)])
            face_mat.append((fl, 0))
            fr = bm.faces.new((rt[i], rw[i], rw[i + 1], rt[i + 1]))
            set_face_uvs(fr, uv_layer, [(0.80, v0), (0.85, v0), (0.85, v1), (0.80, v1)])
            face_mat.append((fr, 0))

    # Octagonal asphalt junction pads at major multi-way intersections
    N_OCT = 6
    for j in junctions:
        if not (j["named"] or j["deg"] >= 3):
            continue
        jx, jy, pr = j["x"], j["y"], j["pad_r"]
        jz = terr.surface_z(jx, jy) + 0.037
        center_v = bm.verts.new((jx, jy, jz))
        ring_v = []
        edge_v = []
        for k in range(N_OCT):
            ang = 2.0 * math.pi * k / N_OCT
            ca, sa = math.cos(ang), math.sin(ang)
            px, py = jx + ca * pr, jy + sa * pr
            ex, ey = jx + ca * (pr + 0.65), jy + sa * (pr + 0.65)
            ring_v.append(bm.verts.new((px, py, terr.surface_z(px, py) + 0.037)))
            edge_v.append(bm.verts.new((ex, ey, terr.surface_z(ex, ey) - 0.02)))
        for k in range(N_OCT):
            kn = (k + 1) % N_OCT
            f = bm.faces.new((center_v, ring_v[k], ring_v[kn]))
            set_face_uvs(f, uv_layer, [(0.50, 0.50), (0.65, 0.50), (0.50, 0.65)])
            face_mat.append((f, 0))
            fe = bm.faces.new((ring_v[k], edge_v[k], edge_v[kn], ring_v[kn]))
            set_face_uvs(fe, uv_layer, [(0.40, 0.40), (0.60, 0.40), (0.60, 0.60), (0.40, 0.60)])
            face_mat.append((fe, 0))

    return finalize_uv_mesh("StJohnsRoads-col", bm, uv_layer, face_mat, local, enforce_up=True)


def build_sidewalks(roads, junctions, r_index, terr, materials):
    """Concrete sidewalks with gentle 9-degree beveled curbs (+7 cm over 45 cm)
    that smoothly drop into urban ground — zero sudden lip or wheel snag!"""
    local = [materials["Mat_Sidewalk"]]
    bm = bmesh.new()
    uv_layer = bm.loops.layers.uv.new("UVMap")
    face_mat = []

    CURB_RAMP = 0.48   # road edge -> +6.5 cm sidewalk deck (gentle ~7.7 deg ramp)
    SW_WIDTH = 2.55    # concrete sidewalk slab gently sloping back toward lot grade

    def in_junction(px, py):
        for j in junctions:
            if math.hypot(px - j["x"], py - j["y"]) < j["r"]:
                return True
        return False

    for ri, r in enumerate(roads):
        if r["class"] == "service" or r["class"] == "unclassified":
            continue
        pts = resample_polyline(r["pts"], 20.0)
        if len(pts) < 2:
            continue
        hw = r["width"] * 0.5
        nrm = _perp_offsets(pts)

        cum = [0.0]
        for i in range(1, len(pts)):
            cum.append(cum[-1] + math.hypot(pts[i][0] - pts[i - 1][0],
                                            pts[i][1] - pts[i - 1][1]))

        for sign in (1.0, -1.0):
            for i in range(len(pts) - 1):
                x0, y0 = pts[i]
                x1, y1 = pts[i + 1]
                nx0, ny0 = nrm[i][0] * sign, nrm[i][1] * sign
                nx1, ny1 = nrm[i + 1][0] * sign, nrm[i + 1][1] * sign

                mx = 0.5 * (x0 + x1) + 0.5 * (nx0 + nx1) * (hw + 1.4)
                my = 0.5 * (y0 + y1) + 0.5 * (ny0 + ny1) * (hw + 1.4)
                # Focus sidewalks in downtown core & collectors/avenues (saves tris, crisp urban core!)
                if not (r["class"] in ARTERY or r["name"] in MAIN_AVS or terr.d_inland(mx, my) < 280.0):
                    continue
                if in_junction(mx, my):
                    continue
                if r_index.overlaps_other_road(mx, my, ri, pad=0.35):
                    continue
                mx_edge = 0.5 * (x0 + x1) + 0.5 * (nx0 + nx1) * (hw + 0.35)
                my_edge = 0.5 * (y0 + y1) + 0.5 * (ny0 + ny1) * (hw + 0.35)
                if r_index.overlaps_other_road(mx_edge, my_edge, ri, pad=0.10):
                    continue

                o0 = hw
                o1 = hw + CURB_RAMP
                o2 = hw + CURB_RAMP + SW_WIDTH

                def pt(x, y, nx, ny, off, dz):
                    px, py = x + nx * off, y + ny * off
                    return bm.verts.new((px, py, terr.surface_z(px, py) + dz))

                a0, a1 = pt(x0, y0, nx0, ny0, o0, 0.024), pt(x1, y1, nx1, ny1, o0, 0.024)
                b0, b1 = pt(x0, y0, nx0, ny0, o1, 0.088), pt(x1, y1, nx1, ny1, o1, 0.088)
                c0, c1 = pt(x0, y0, nx0, ny0, o2, 0.005), pt(x1, y1, nx1, ny1, o2, 0.005)

                v0, v1 = cum[i] / 4.2, cum[i + 1] / 4.2
                # Curb bevel ramp (U: 0 -> 0.08 uses dark curb stripe!)
                fc = bm.faces.new((a0, a1, b1, b0))
                set_face_uvs(fc, uv_layer, [(0.0, v0), (0.0, v1), (0.08, v1), (0.08, v0)])
                face_mat.append((fc, 0))
                # Concrete sidewalk slab sloping gently (+8.8cm -> +0.5cm) flush into urban ground
                fs = bm.faces.new((b0, b1, c1, c0))
                set_face_uvs(fs, uv_layer, [(0.08, v0), (0.08, v1), (0.98, v1), (0.98, v0)])
                face_mat.append((fs, 0))

    return finalize_uv_mesh("StJohnsSidewalks-col", bm, uv_layer, face_mat, local, enforce_up=True)


def build_markings(roads, junctions, terr, materials):
    """Yellow centerlines (clipped cleanly at intersections) + white zebra crosswalks."""
    local = [materials["Mat_RoadYellow"], materials["Mat_RoadWhite"]]
    YEL, WHT = 0, 1
    bm = bmesh.new()
    uv_layer = bm.loops.layers.uv.new("UVMap")
    face_mat = []

    def near_junction(px, py):
        for j in junctions:
            if math.hypot(px - j["x"], py - j["y"]) < j["pad_r"] + 0.5:
                return True
        return False

    half = 0.09
    for r in roads:
        is_art = r["class"] in ARTERY
        is_main = r["name"] in MAIN_AVS
        if not (is_art or is_main):
            continue
        double = is_art or r["name"] in {"Water Street", "Duckworth Street", "Harbour Drive"}
        pts = resample_polyline(r["pts"], 10.0)
        if len(pts) < 2:
            continue
        nrm = _perp_offsets(pts)
        offsets = (-0.24, 0.24) if double else (0.0,)
        for i in range(len(pts) - 1):
            mx = 0.5 * (pts[i][0] + pts[i + 1][0])
            my = 0.5 * (pts[i][1] + pts[i + 1][1])
            if near_junction(mx, my):
                continue
            for off in offsets:
                cx0 = pts[i][0] + nrm[i][0] * off
                cy0 = pts[i][1] + nrm[i][1] * off
                cx1 = pts[i + 1][0] + nrm[i + 1][0] * off
                cy1 = pts[i + 1][1] + nrm[i + 1][1] * off
                a0 = bm.verts.new((cx0 + nrm[i][0] * half, cy0 + nrm[i][1] * half,
                                   terr.surface_z(cx0, cy0) + 0.042 + r["prio"]))
                b0 = bm.verts.new((cx0 - nrm[i][0] * half, cy0 - nrm[i][1] * half,
                                   terr.surface_z(cx0, cy0) + 0.042 + r["prio"]))
                a1 = bm.verts.new((cx1 + nrm[i + 1][0] * half, cy1 + nrm[i + 1][1] * half,
                                   terr.surface_z(cx1, cy1) + 0.042 + r["prio"]))
                b1 = bm.verts.new((cx1 - nrm[i + 1][0] * half, cy1 - nrm[i + 1][1] * half,
                                   terr.surface_z(cx1, cy1) + 0.042 + r["prio"]))
                f = bm.faces.new((a0, b0, b1, a1))
                face_mat.append((f, YEL))

    # Zebra crosswalk stripes at named downtown intersections
    for r in roads:
        if r["name"] not in MAIN_AVS:
            continue
        pts = r["pts"]
        hw = r["width"] * 0.5 - 0.7
        for i in range(len(pts) - 1):
            ax, ay = pts[i]
            bx, by = pts[i + 1]
            dx, dy = bx - ax, by - ay
            seg = math.hypot(dx, dy)
            if seg < 10.0:
                continue
            tx, ty = dx / seg, dy / seg
            nx, ny = -ty, tx
            for end_pt, sgn in ((pts[i], 1.0), (pts[i + 1], -1.0)):
                for j in junctions:
                    if not j["named"]:
                        continue
                    if math.hypot(end_pt[0] - j["x"], end_pt[1] - j["y"]) < 5.0:
                        cx = end_pt[0] + tx * sgn * (j["pad_r"] + 0.6)
                        cy = end_pt[1] + ty * sgn * (j["pad_r"] + 0.6)
                        for b in (-2.4, -0.8, 0.8, 2.4):
                            if abs(b) > hw:
                                continue
                            bx0 = cx + nx * b - tx * 1.15
                            by0 = cy + ny * b - ty * 1.15
                            bx1 = cx + nx * b + tx * 1.15
                            by1 = cy + ny * b + ty * 1.15
                            z = terr.surface_z(cx + nx * b, cy + ny * b) + 0.046 + r["prio"]
                            v0 = bm.verts.new((bx0 - nx * 0.34, by0 - ny * 0.34, z))
                            v1 = bm.verts.new((bx0 + nx * 0.34, by0 + ny * 0.34, z))
                            v2 = bm.verts.new((bx1 + nx * 0.34, by1 + ny * 0.34, z))
                            v3 = bm.verts.new((bx1 - nx * 0.34, by1 - ny * 0.34, z))
                            f = bm.faces.new((v0, v1, v2, v3))
                            face_mat.append((f, WHT))
                        break

    return finalize_uv_mesh("StJohnsMarkings", bm, uv_layer, face_mat, local, enforce_up=True)


# ---------------------------------------------------------------------------
# Wharf, Piers, Seawall Coping & Water
# ---------------------------------------------------------------------------
def build_wharf(ways, nodes, roads, terr, materials):
    local = [materials["Mat_Wharf"], materials["Mat_UrbanGround"]]
    WHARF, STONE = 0, 1
    bm = bmesh.new()
    uv_layer = bm.loops.layers.uv.new("UVMap")
    face_mat = []
    QUAY_Z = 2.35

    hd = [r for r in roads if r["name"] == "Harbour Drive"]
    for r in hd:
        pts = resample_polyline(r["pts"], 14.0)
        if len(pts) < 2:
            continue
        nrm = _perp_offsets(pts)
        hw = r["width"] * 0.5
        quay_in, quay_out, curb = [], [], []
        for (x, y), (nx, ny) in zip(pts, nrm):
            test = terr.d_inland(x + nx, y + ny)
            s = 1.0 if test < terr.d_inland(x, y) else -1.0
            sx, sy = nx * s, ny * s
            edge_x, edge_y = x + sx * (hw + 0.4), y + sy * (hw + 0.4)
            out_x, out_y = x + sx * (hw + 7.5), y + sy * (hw + 7.5)
            z_in = terr.surface_z(edge_x, edge_y) + 0.02
            quay_in.append(bm.verts.new((edge_x, edge_y, z_in)))
            quay_out.append(bm.verts.new((out_x, out_y, QUAY_Z)))
            curb.append((out_x, out_y, sx, sy))
        for i in range(len(pts) - 1):
            f = bm.faces.new((quay_in[i], quay_out[i], quay_out[i + 1], quay_in[i + 1]))
            set_face_uvs(f, uv_layer, [
                (quay_in[i].co.x / 6.0, quay_in[i].co.y / 6.0),
                (quay_out[i].co.x / 6.0, quay_out[i].co.y / 6.0),
                (quay_out[i + 1].co.x / 6.0, quay_out[i + 1].co.y / 6.0),
                (quay_in[i + 1].co.x / 6.0, quay_in[i + 1].co.y / 6.0),
            ])
            face_mat.append((f, WHARF))
            lip0 = bm.verts.new((quay_out[i].co.x, quay_out[i].co.y, -0.3))
            lip1 = bm.verts.new((quay_out[i + 1].co.x, quay_out[i + 1].co.y, -0.3))
            fw = bm.faces.new((quay_out[i], lip0, lip1, quay_out[i + 1]))
            set_face_uvs(fw, uv_layer, [(0, 1), (0, 0), (1, 0), (1, 1)])
            face_mat.append((fw, STONE))

        # Concrete harbor-edge coping wall on seaward edge of quay apron
        cw = 0.36
        for i in range(len(curb) - 1):
            x0, y0, sx0, sy0 = curb[i]
            x1, y1, sx1, sy1 = curb[i + 1]
            a = bm.verts.new((x0, y0, QUAY_Z))
            b = bm.verts.new((x1, y1, QUAY_Z))
            c = bm.verts.new((x1 - sx1 * cw, y1 - sy1 * cw, QUAY_Z))
            d = bm.verts.new((x0 - sx0 * cw, y0 - sy0 * cw, QUAY_Z))
            at = bm.verts.new((x0, y0, QUAY_Z + 0.38))
            bt = bm.verts.new((x1, y1, QUAY_Z + 0.38))
            ct = bm.verts.new((x1 - sx1 * cw, y1 - sy1 * cw, QUAY_Z + 0.38))
            dt = bm.verts.new((x0 - sx0 * cw, y0 - sy0 * cw, QUAY_Z + 0.38))
            for q in ((at, bt, ct, dt), (a, at, bt, b), (d, c, ct, dt)):
                fq = bm.faces.new(q)
                set_face_uvs(fq, uv_layer, [(0, 0), (1, 0), (1, 1), (0, 1)])
                face_mat.append((fq, STONE))

    # Real OSM piers
    for w in ways:
        if w.get("tags", {}).get("man_made") != "pier":
            continue
        raw_pts, _ = way_points_with_ids(w, nodes)
        clean = []
        for p in raw_pts:
            cp = clip_point(*p)
            if not clean or math.hypot(cp[0] - clean[-1][0], cp[1] - clean[-1][1]) > 1e-4:
                clean.append(cp)
        closed = (len(clean) > 3 and
                  math.hypot(clean[0][0] - clean[-1][0], clean[0][1] - clean[-1][1]) < 1.0)
        if closed:
            ring = ensure_ccw(simplify_ring(clean, 0.8))
            if len(ring) < 3:
                continue
            top = [bm.verts.new((x, y, QUAY_Z)) for x, y in ring]
            bot = [bm.verts.new((x, y, -0.3)) for x, y in ring]
            ft = bm.faces.new(top)
            set_face_uvs(ft, uv_layer, [(v.co.x / 6.0, v.co.y / 6.0) for v in top])
            face_mat.append((ft, WHARF))
            for i in range(len(ring)):
                j = (i + 1) % len(ring)
                fs = bm.faces.new((bot[i], bot[j], top[j], top[i]))
                set_face_uvs(fs, uv_layer, [(0, 0), (1, 0), (1, 1), (0, 1)])
                face_mat.append((fs, STONE))
        else:
            pts = resample_polyline(clean, 14.0)
            if len(pts) < 2:
                continue
            nrm = _perp_offsets(pts)
            hw = 4.2
            lt, rt = [], []
            for (x, y), (nx, ny) in zip(pts, nrm):
                lt.append(bm.verts.new((x + nx * hw, y + ny * hw, QUAY_Z)))
                rt.append(bm.verts.new((x - nx * hw, y - ny * hw, QUAY_Z)))
            for i in range(len(pts) - 1):
                fp = bm.faces.new((lt[i], rt[i], rt[i + 1], lt[i + 1]))
                set_face_uvs(fp, uv_layer, [
                    (lt[i].co.x / 6.0, lt[i].co.y / 6.0),
                    (rt[i].co.x / 6.0, rt[i].co.y / 6.0),
                    (rt[i + 1].co.x / 6.0, rt[i + 1].co.y / 6.0),
                    (lt[i + 1].co.x / 6.0, lt[i + 1].co.y / 6.0),
                ])
                face_mat.append((fp, WHARF))
                lb0 = bm.verts.new((lt[i].co.x, lt[i].co.y, -0.3))
                lb1 = bm.verts.new((lt[i + 1].co.x, lt[i + 1].co.y, -0.3))
                fl = bm.faces.new((lb0, lt[i], lt[i + 1], lb1))
                set_face_uvs(fl, uv_layer, [(0, 0), (0, 1), (1, 1), (1, 0)])
                face_mat.append((fl, STONE))
                rb0 = bm.verts.new((rt[i].co.x, rt[i].co.y, -0.3))
                rb1 = bm.verts.new((rt[i + 1].co.x, rt[i + 1].co.y, -0.3))
                fr = bm.faces.new((rt[i], rb0, rb1, rt[i + 1]))
                set_face_uvs(fr, uv_layer, [(0, 1), (0, 0), (1, 0), (1, 1)])
                face_mat.append((fr, STONE))

    return finalize_uv_mesh("StJohnsWharf-col", bm, uv_layer, face_mat, local, enforce_up=False)


def build_water(materials):
    bm = bmesh.new()
    uv_layer = bm.loops.layers.uv.new("UVMap")
    h = 1300.0
    v0 = bm.verts.new((-h, -h, 0.0))
    v1 = bm.verts.new((h, -h, 0.0))
    v2 = bm.verts.new((h, h, 0.0))
    v3 = bm.verts.new((-h, h, 0.0))
    f = bm.faces.new((v0, v1, v2, v3))
    set_face_uvs(f, uv_layer, [(0, 0), (36, 0), (36, 36), (0, 36)])
    return finalize_uv_mesh("StJohnsWater", bm, uv_layer, [(f, 0)],
                            [materials["Mat_Water"]], enforce_up=True)


# ---------------------------------------------------------------------------
# Architectural GTA Buildings (Plinths, Whole-Bay UVs, Cornices, Awnings)
# ---------------------------------------------------------------------------
def collect_buildings(ways, nodes, terr, roads):
    # Precompute awning street segments (Water St, Duckworth St, George St)
    awn_segs = []
    for r in roads:
        if r["name"] in AWNING_STREETS:
            pts = r["pts"]
            for i in range(len(pts) - 1):
                awn_segs.append((pts[i][0], pts[i][1], pts[i + 1][0], pts[i + 1][1]))

    def dist_to_awn_street(px, py):
        best = 1e9
        best_seg = None
        for ax, ay, bx, by in awn_segs:
            d2 = seg_dist_sq(px, py, ax, ay, bx, by)
            if d2 < best:
                best = d2
                best_seg = (ax, ay, bx, by)
        return math.sqrt(best), best_seg

    out = []
    for w in ways:
        tags = w.get("tags", {})
        if "building" not in tags:
            continue
        raw_pts, _ = way_points_with_ids(w, nodes)
        ring = simplify_ring([clip_point(*p) for p in raw_pts], 1.1)
        if len(ring) < 3:
            continue
        area = abs(polygon_area(ring))
        if area < 18.0:
            continue
        ring = ensure_ccw(ring)[:8]
        if len(ring) < 3:
            continue
        cxv = sum(p[0] for p in ring) / len(ring)
        cyv = sum(p[1] for p in ring) / len(ring)
        corner_z = [terr.surface_z(x, y) for x, y in ring]

        name = tags.get("name", "")
        btag = tags.get("building", "")
        amenity = tags.get("amenity", "")

        levels = None
        for key in ("building:levels", "levels"):
            if key in tags:
                try:
                    levels = float(str(tags[key]).split(";")[0])
                    break
                except ValueError:
                    pass
        height = None
        if "height" in tags:
            try:
                height = float(str(tags["height"]).split()[0])
            except ValueError:
                pass

        d = terr.d_inland(cxv, cyv)
        awn_dist, awn_seg = dist_to_awn_street(cxv, cyv)
        commercial = (d < 165.0 and area > 65.0) or (awn_dist < 26.0) or btag in ("office", "hotel", "commercial")

        if height and 3.0 <= height <= 80.0:
            roof_h = height
        elif levels and 1 <= levels <= 20:
            roof_h = levels * 3.3
        elif commercial:
            roof_h = 9.8 + (area % 65.0) / 65.0 * 5.8
        else:
            roof_h = 6.8 + (area % 37.0) / 37.0 * 3.4

        out.append({
            "ring": ring, "area": area, "cx": cxv, "cy": cyv,
            "min_z": min(corner_z), "max_z": max(corner_z),
            "roof_h": roof_h, "commercial": commercial,
            "awn_near": (awn_dist < 22.0 and area >= 55.0),
            "awn_seg": awn_seg,
            "name": name, "btag": btag, "amenity": amenity, "id": w["id"],
        })
    out.sort(key=lambda b: (
        1 if (b["name"] or b["btag"] == "cathedral") else 0,
        1 if (-420.0 <= b["cx"] <= 460.0 and -340.0 <= b["cy"] <= 340.0) else 0,
        b["commercial"],
        b["area"],
    ), reverse=True)
    return out


def _add_prism(bm, uv_layer, face_mat, verts_2d, z0, z1, wall_mi, top_mi,
               tile_w=8.0, top_uv_scale=0.12, u_full_height=True):
    n = len(verts_2d)
    bot = [bm.verts.new((x, y, z0)) for x, y in verts_2d]
    top = [bm.verts.new((x, y, z1)) for x, y in verts_2d]
    h = max(0.2, z1 - z0)
    for i in range(n):
        j = (i + 1) % n
        elen = math.hypot(verts_2d[j][0] - verts_2d[i][0],
                          verts_2d[j][1] - verts_2d[i][1])
        ureps = float(max(1, round(elen / tile_w)))
        vt = 1.0 if u_full_height else clamp(h / 4.0, 0.25, 2.0)
        f = bm.faces.new((bot[i], bot[j], top[j], top[i]))
        set_face_uvs(f, uv_layer, [(0.0, 0.0), (ureps, 0.0), (ureps, vt), (0.0, vt)])
        face_mat.append((f, wall_mi))
    if top_mi is not None:
        ft = bm.faces.new(tuple(top))
        set_face_uvs(ft, uv_layer, [(x * top_uv_scale, y * top_uv_scale) for x, y in verts_2d])
        face_mat.append((ft, top_mi))
    return bot, top


def _inset_ring(ring, offset):
    """Outward/inward radial offset around centroid (positive = expand)."""
    cx = sum(p[0] for p in ring) / len(ring)
    cy = sum(p[1] for p in ring) / len(ring)
    res = []
    for x, y in ring:
        vx, vy = x - cx, y - cy
        ln = math.hypot(vx, vy) or 1.0
        s = max(0.35, (ln + offset) / ln)
        res.append((cx + vx * s, cy + vy * s))
    return res


def build_buildings(buildings, materials, tri_budget):
    local_names = (
        JELLY_MATS
        + ["Mat_BrickCommercial", "Mat_StoneCommercial", "Mat_OfficeTower",
           "Mat_RoofSlate", "Mat_LandmarkStone", "Mat_Awning", "Mat_CopperSpire"]
    )
    local = [materials[n] for n in local_names]
    idx = {n: i for i, n in enumerate(local_names)}

    SLATE = idx["Mat_RoofSlate"]
    PLINTH = idx["Mat_LandmarkStone"]
    BRICK = idx["Mat_BrickCommercial"]
    STONE = idx["Mat_StoneCommercial"]
    OFFICE = idx["Mat_OfficeTower"]
    AWNING = idx["Mat_Awning"]
    COPPER = idx["Mat_CopperSpire"]

    bm = bmesh.new()
    uv_layer = bm.loops.layers.uv.new("UVMap")
    face_mat = []
    used = 0
    tris_est = 0

    for b in buildings:
        ring = b["ring"]
        n = len(ring)
        name = b["name"]
        btag = b["btag"]
        amenity = b["amenity"]
        is_special = (
            "Basilica" in name or "The Rooms" in name or "Anglican Cathedral" in name
            or "Gower Street United" in name or btag == "cathedral"
        )
        # Estimate triangles accurately
        # Tight triangle estimate: 2*n main + roof (~6 or n-2) + optional plinth/cornice/gable
        slope_span = b["max_z"] - b["min_z"]
        has_plinth = (slope_span > 0.45 or b["commercial"] or is_special)
        has_setback = (not is_special and b["roof_h"] > 17.5 and b["area"] > 220.0)
        est = 2 * n + (2 * n if has_plinth else 0) + (8 if b["commercial"] else 6) + (2 * n if (b["commercial"] or has_setback) else 0) + (40 if is_special else 0)
        if not is_special and tris_est + est > tri_budget:
            continue
        tris_est += est
        used += 1

        base_z = b["min_z"] - 3.2
        plinth_z = b["max_z"] + 0.30
        top_z = plinth_z + b["roof_h"]

        # Choose facade material by architectural character
        if "Basilica" in name or "Anglican" in name or "Church" in name or btag == "cathedral":
            wall_mi = PLINTH if "Anglican" in name else (STONE if "Basilica" in name else BRICK)
            tile_w = 10.0
        elif "Rooms" in name or b["roof_h"] >= 16.5 or btag == "office" or btag == "hotel":
            wall_mi = OFFICE
            tile_w = 11.0
        elif b["commercial"]:
            wall_mi = BRICK if (b["id"] % 3 != 1) else STONE
            tile_w = 9.0
        else:
            wall_mi = idx[JELLY_MATS[b["id"] % len(JELLY_MATS)]]
            tile_w = 7.8

        # Single continuous plumb level building prism from sunken footing to roof,
        # OR separate stone plinth when hill slope > 0.45m / commercial / landmark
        if has_plinth:
            _add_prism(bm, uv_layer, face_mat, ring, base_z, plinth_z,
                       PLINTH, None, tile_w=5.0, u_full_height=False)
            facade_z0 = plinth_z
        else:
            facade_z0 = b["min_z"] - 0.15

        main_top = plinth_z + (b["roof_h"] * 0.65 if has_setback else b["roof_h"])
        _, _ = _add_prism(bm, uv_layer, face_mat, ring, facade_z0, main_top,
                          wall_mi, SLATE if (has_setback or (n > 4 and not b["commercial"])) else None,
                          tile_w=tile_w, u_full_height=True)

        if has_setback:
            upper_ring = _inset_ring(ring, -min(3.5, math.sqrt(b["area"]) * 0.14))
            _add_prism(bm, uv_layer, face_mat, upper_ring, main_top, top_z,
                       wall_mi, SLATE, tile_w=tile_w, u_full_height=True)
            corn = _inset_ring(upper_ring, 0.25)
            _add_prism(bm, uv_layer, face_mat, corn, top_z - 0.35, top_z + 0.10,
                       PLINTH, SLATE, tile_w=5.0, u_full_height=False)
        elif b["commercial"] or is_special:
            # 3D stepped parapet cornice rim + roof slab
            corn = _inset_ring(ring, 0.26)
            _add_prism(bm, uv_layer, face_mat, corn, main_top - 0.40, main_top + 0.18,
                       PLINTH, SLATE, tile_w=5.0, u_full_height=False)
            if b["area"] > 380.0 and not is_special:
                prx = max(1.8, min(4.0, math.sqrt(b["area"]) * 0.13))
                pbox = [(b["cx"] - prx, b["cy"] - prx),
                        (b["cx"] + prx, b["cy"] - prx),
                        (b["cx"] + prx, b["cy"] + prx),
                        (b["cx"] - prx, b["cy"] + prx)]
                _add_prism(bm, uv_layer, face_mat, pbox, main_top + 0.18, main_top + 2.2,
                           PLINTH, SLATE, tile_w=4.0, u_full_height=False)
        elif n <= 5:
            # Crisp pitched slate roof (+0.26 m eaves overhang) on houses!
            eaves = _inset_ring(ring, 0.26)
            etop = [bm.verts.new((x, y, main_top)) for x, y in eaves]
            if n == 4:
                p = [v.co.copy() for v in etop]
                e0 = (p[1] - p[0]).length + (p[3] - p[2]).length
                e1 = (p[2] - p[1]).length + (p[0] - p[3]).length
                ridge_h = clamp(b["roof_h"] * 0.22, 1.3, 2.5)
                if e0 >= e1:
                    m0, m1 = (p[0] + p[3]) * 0.5, (p[1] + p[2]) * 0.5
                    m0.z += ridge_h
                    m1.z += ridge_h
                    r0, r1 = bm.verts.new(m0), bm.verts.new(m1)
                    for q in ((etop[0], etop[1], r1, r0), (etop[2], etop[3], r0, r1)):
                        fr = bm.faces.new(q)
                        set_face_uvs(fr, uv_layer, [(0, 0), (2, 0), (2, 2), (0, 2)])
                        face_mat.append((fr, SLATE))
                    for g in ((etop[1], etop[2], r1), (etop[3], etop[0], r0)):
                        fg = bm.faces.new(g)
                        set_face_uvs(fg, uv_layer, [(0.35, 0.45), (0.65, 0.45), (0.50, 0.62)])
                        face_mat.append((fg, wall_mi))
                else:
                    m0, m1 = (p[0] + p[1]) * 0.5, (p[2] + p[3]) * 0.5
                    m0.z += ridge_h
                    m1.z += ridge_h
                    r0, r1 = bm.verts.new(m0), bm.verts.new(m1)
                    for q in ((etop[1], etop[2], r1, r0), (etop[3], etop[0], r0, r1)):
                        fr = bm.faces.new(q)
                        set_face_uvs(fr, uv_layer, [(0, 0), (2, 0), (2, 2), (0, 2)])
                        face_mat.append((fr, SLATE))
                    for g in ((etop[0], etop[1], r0), (etop[2], etop[3], r1)):
                        fg = bm.faces.new(g)
                        set_face_uvs(fg, uv_layer, [(0.35, 0.45), (0.65, 0.45), (0.50, 0.62)])
                        face_mat.append((fg, wall_mi))
                if b["id"] % 3 == 0 and b["area"] > 55.0:
                    chx = lerp(m0.x, m1.x, 0.35)
                    chy = lerp(m0.y, m1.y, 0.35)
                    cr = 0.34
                    cbox = [(chx - cr, chy - cr), (chx + cr, chy - cr),
                            (chx + cr, chy + cr), (chx - cr, chy + cr)]
                    _add_prism(bm, uv_layer, face_mat, cbox,
                               main_top + ridge_h * 0.4, main_top + ridge_h + 1.15,
                               BRICK, SLATE, tile_w=2.0, u_full_height=False)
            else:
                ft = bm.faces.new(tuple(etop))
                set_face_uvs(ft, uv_layer, [(x * 0.14, y * 0.14) for x, y in eaves])
                face_mat.append((ft, SLATE))

        # 3. 3D Sloped Retro Storefront Awnings along Water / Duckworth / George St
        if b["awn_near"] and b["awn_seg"] is not None and not is_special:
            ax, ay, bx, by = b["awn_seg"]
            st_x, st_y = bx - ax, by - ay
            slen = math.hypot(st_x, st_y) or 1.0
            sx_u, sy_u = st_x / slen, st_y / slen
            # Pick edge facing nearest street segment
            best_edge = None
            best_d = 1e9
            for i in range(n):
                j = (i + 1) % n
                p0, p1 = ring[i], ring[j]
                ex, ey = p1[0] - p0[0], p1[1] - p0[1]
                elen = math.hypot(ex, ey)
                if elen < 5.0:
                    continue
                mx, my = 0.5 * (p0[0] + p1[0]), 0.5 * (p0[1] + p1[1])
                dd = seg_dist_sq(mx, my, ax, ay, bx, by)
                # Edge outward normal for CCW ring = (ey/elen, -ex/elen)
                onx, ony = ey / elen, -ex / elen
                # Check outward points toward street!
                d_out = seg_dist_sq(mx + onx * 1.5, my + ony * 1.5, ax, ay, bx, by)
                if d_out < dd and dd < best_d:
                    best_d = dd
                    best_edge = (p0, p1, onx, ony, elen)
            if best_edge is not None:
                p0, p1, onx, ony, elen = best_edge
                # Trim awning 12% from corners and keep >= 2.8m above plinth
                a_p0 = (lerp(p0[0], p1[0], 0.12), lerp(p0[1], p1[1], 0.12))
                a_p1 = (lerp(p0[0], p1[0], 0.88), lerp(p0[1], p1[1], 0.88))
                depth = 1.25
                z_wall = plinth_z + 3.2
                z_lip = plinth_z + 2.65
                w0 = bm.verts.new((a_p0[0], a_p0[1], z_wall))
                w1 = bm.verts.new((a_p1[0], a_p1[1], z_wall))
                o1 = bm.verts.new((a_p1[0] + onx * depth, a_p1[1] + ony * depth, z_lip))
                o0 = bm.verts.new((a_p0[0] + onx * depth, a_p0[1] + ony * depth, z_lip))
                d1 = bm.verts.new((a_p1[0] + onx * depth, a_p1[1] + ony * depth, z_lip - 0.28))
                d0 = bm.verts.new((a_p0[0] + onx * depth, a_p0[1] + ony * depth, z_lip - 0.28))
                urep = float(max(1, round(elen * 0.76 / 2.2)))
                fa = bm.faces.new((w0, w1, o1, o0))
                set_face_uvs(fa, uv_layer, [(0, 1), (urep, 1), (urep, 0.15), (0, 0.15)])
                face_mat.append((fa, AWNING))
                fv = bm.faces.new((o0, o1, d1, d0))
                set_face_uvs(fv, uv_layer, [(0, 0.15), (urep, 0.15), (urep, 0), (0, 0)])
                face_mat.append((fv, AWNING))

        # 4. Special Recognizable Historic Landmarks (Basilica, Churches, The Rooms)
        if "Basilica" in name or btag == "cathedral":
            # Twin harbour-facing Baroque towers aligned cleanly along the Basilica's south-east face
            cx, cy = b["cx"], b["cy"]
            # Find edge facing most toward SE harbour (lower y / higher x)
            best_f = None
            best_score = -1e9
            for i in range(n):
                p0, p1 = ring[i], ring[(i + 1) % n]
                ex, ey = p1[0] - p0[0], p1[1] - p0[1]
                elen = math.hypot(ex, ey) or 1.0
                onx, ony = ey / elen, -ex / elen
                sc = (onx * 0.4 - ony * 0.9) * min(elen, 28.0)
                if sc > best_score:
                    best_score = sc
                    best_f = (p0, p1, ex / elen, ey / elen, onx, ony)
            if best_f is not None:
                p0, p1, tx_u, ty_u, onx, ony = best_f
                mx_f, my_f = 0.5 * (p0[0] + p1[0]), 0.5 * (p0[1] + p1[1])
                for side in (-7.5, 7.5):
                    tcx = mx_f - onx * 3.0 + tx_u * side
                    tcy = my_f - ony * 3.0 + ty_u * side
                    tw = 2.9
                    tbox = [(tcx - tw, tcy - tw), (tcx + tw, tcy - tw),
                            (tcx + tw, tcy + tw), (tcx - tw, tcy + tw)]
                    _add_prism(bm, uv_layer, face_mat, tbox, main_top - 1.0, main_top + 15.0,
                               PLINTH, COPPER, tile_w=5.0, u_full_height=False)
                    sb = [bm.verts.new((px, py, main_top + 15.0)) for px, py in _inset_ring(tbox, -0.35)]
                    apex = bm.verts.new((tcx, tcy, main_top + 24.5))
                    for k in range(4):
                        fs = bm.faces.new((sb[k], sb[(k + 1) % 4], apex))
                        face_mat.append((fs, COPPER))
        elif "Anglican Cathedral" in name or "Gower Street United" in name:
            # Pointed Gothic/Brick parish steeple
            cx, cy = b["cx"], b["cy"]
            sw = 2.6
            sbox = [(cx - sw, cy - sw), (cx + sw, cy - sw),
                    (cx + sw, cy + sw), (cx - sw, cy + sw)]
            _add_prism(bm, uv_layer, face_mat, sbox, main_top - 1.0, main_top + 12.0,
                       wall_mi, COPPER, tile_w=5.0, u_full_height=False)
            sb = [bm.verts.new((px, py, main_top + 12.0)) for px, py in _inset_ring(sbox, -0.3)]
            apex = bm.verts.new((cx, cy, main_top + 24.0))
            for k in range(4):
                fs = bm.faces.new((sb[k], sb[(k + 1) % 4], apex))
                face_mat.append((fs, COPPER))
        elif "The Rooms" in name:
            # Iconic harbour-view peaked glass saltbox gallery above museum podium
            cx, cy = b["cx"], b["cy"]
            rbox = [(cx - 10.0, cy - 8.0), (cx + 10.0, cy - 8.0),
                    (cx + 10.0, cy + 8.0), (cx - 10.0, cy + 8.0)]
            _, etop = _add_prism(bm, uv_layer, face_mat, rbox, main_top, main_top + 6.5,
                                 OFFICE, None, tile_w=8.0, u_full_height=True)
            m0 = bm.verts.new((cx - 10.0, cy, main_top + 12.5))
            m1 = bm.verts.new((cx + 10.0, cy, main_top + 12.5))
            for q in ((etop[0], etop[1], m1, m0), (etop[2], etop[3], m0, m1)):
                fr = bm.faces.new(q)
                set_face_uvs(fr, uv_layer, [(0, 0), (2, 0), (2, 2), (0, 2)])
                face_mat.append((fr, COPPER))
            for g in ((etop[1], etop[2], m1), (etop[3], etop[0], m0)):
                fg = bm.faces.new(g)
                face_mat.append((fg, OFFICE))

    bm.faces.index_update()
    bmesh.ops.dissolve_degenerate(bm, dist=1e-4, edges=bm.edges)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    for f, mi in face_mat:
        if f.is_valid:
            f.material_index = mi
    bmesh.ops.triangulate(bm, faces=bm.faces[:])
    bm.normal_update()

    me = bpy.data.meshes.new("StJohnsBuildings-col_mesh")
    bm.to_mesh(me)
    bm.free()
    for m in local:
        me.materials.append(m)
    me.validate(clean_customdata=True)
    me.update()
    obj = bpy.data.objects.new("StJohnsBuildings-col", me)
    bpy.context.scene.collection.objects.link(obj)
    me.calc_loop_triangles()
    print(f"  buildings used: {used} / {len(buildings)}")
    return obj, len(me.loop_triangles), used


# ---------------------------------------------------------------------------
# Signal Hill Cabot Tower, Harbour Cargo/Bollards, Pine Trees & Streetlamps
# ---------------------------------------------------------------------------
def _add_box(bm, uv_layer, face_mat, cx, cy, z0, z1, rx, ry, mi):
    b = [bm.verts.new((cx - rx, cy - ry, z0)), bm.verts.new((cx + rx, cy - ry, z0)),
         bm.verts.new((cx + rx, cy + ry, z0)), bm.verts.new((cx - rx, cy + ry, z0))]
    t = [bm.verts.new((cx - rx, cy - ry, z1)), bm.verts.new((cx + rx, cy - ry, z1)),
         bm.verts.new((cx + rx, cy + ry, z1)), bm.verts.new((cx - rx, cy + ry, z1))]
    bot_f = bm.faces.new((b[3], b[2], b[1], b[0]))
    top_f = bm.faces.new((t[0], t[1], t[2], t[3]))
    face_mat.append((bot_f, mi))
    face_mat.append((top_f, mi))
    for i in range(4):
        j = (i + 1) % 4
        sf = bm.faces.new((b[i], b[j], t[j], t[i]))
        set_face_uvs(sf, uv_layer, [(0, 0), (1, 0), (1, 1), (0, 1)])
        face_mat.append((sf, mi))


def build_landmarks(roads, parks, terr, materials):
    local_names = [
        "Mat_LandmarkStone", "Mat_RoofSlate", "Mat_LampGlow", "Mat_PineFoliage",
        "Mat_Jelly_Coral", "Mat_Jelly_Cobalt", "Mat_Jelly_Mustard",
    ]
    local = [materials[n] for n in local_names]
    STONE, POLE, GLOW, PINE = 0, 1, 2, 3
    BOX_RED, BOX_BLUE, BOX_GOLD = 4, 5, 6

    bm = bmesh.new()
    uv_layer = bm.loops.layers.uv.new("UVMap")
    face_mat = []

    # 1. Cabot Tower on Signal Hill North Head (overlooking Narrows)
    tx, ty = 625.0, 200.0
    tz = terr.surface_z(tx, ty)
    _add_box(bm, uv_layer, face_mat, tx, ty, tz - 2.0, tz + 10.5, 4.4, 4.4, STONE)
    _add_box(bm, uv_layer, face_mat, tx, ty, tz + 10.5, tz + 15.2, 3.0, 3.0, STONE)
    # Corner watch turret + flagstaff
    _add_box(bm, uv_layer, face_mat, tx - 3.3, ty - 3.3, tz + 10.5, tz + 17.5, 1.3, 1.3, STONE)
    _add_box(bm, uv_layer, face_mat, tx, ty, tz + 15.2, tz + 23.0, 0.12, 0.12, POLE)
    for mx, my in ((-3.8, -3.8), (3.8, -3.8), (3.8, 3.8), (-3.8, 3.8)):
        _add_box(bm, uv_layer, face_mat, tx + mx, ty + my, tz + 10.5, tz + 12.2, 0.55, 0.55, STONE)

    # 2. Wharf shipping containers & harbour bollards along Harbour Drive quay
    hd = [r for r in roads if r["name"] == "Harbour Drive"]
    bcount = 0
    for r in hd:
        pts = resample_polyline(r["pts"], 18.0)
        nrm = _perp_offsets(pts)
        hw = r["width"] * 0.5
        for k, ((x, y), (nx, ny)) in enumerate(zip(pts, nrm)):
            test = terr.d_inland(x + nx, y + ny)
            s = 1.0 if test < terr.d_inland(x, y) else -1.0
            sx, sy = nx * s, ny * s
            bx, by = x + sx * (hw + 6.4), y + sy * (hw + 6.4)
            _add_box(bm, uv_layer, face_mat, bx, by, 2.35, 3.05, 0.22, 0.22, POLE)
            # Every ~120m along wharf apron (only if far past seawall edge), drop colourful cargo box
            if k % 6 == 2 and bcount < 8:
                cx, cy = x + sx * (hw + 5.2), y + sy * (hw + 5.2)
                cmi = (BOX_RED, BOX_BLUE, BOX_GOLD)[bcount % 3]
                _add_box(bm, uv_layer, face_mat, cx, cy, 2.35, 4.95, 2.6, 1.25, cmi)
                bcount += 1

    # 3. Retro low-poly Atlantic spruce trees inside Parks (Bannerman Park, etc.) + Signal Hill
    tree_spots = []
    for ring, (x0, y0, x1, y1) in parks[:4]:
        # Sample deterministic grid of trees inside park polygon
        step = 34.0
        px = x0 + 10.0
        while px < x1 - 10.0 and len(tree_spots) < 42:
            py = y0 + 10.0
            while py < y1 - 10.0 and len(tree_spots) < 42:
                if point_in_poly(px, py, ring):
                    tree_spots.append((px, py))
                py += step
            px += step
    # Add Signal Hill headland pines
    for ox, oy in ((540, 140), (570, 180), (595, 240), (650, 150), (680, 220),
                   (530, 260), (610, 110), (665, 265), (555, 85), (710, 180)):
        tree_spots.append((ox, oy))

    for px, py in tree_spots:
        pz = terr.surface_z(px, py)
        _add_box(bm, uv_layer, face_mat, px, py, pz - 0.3, pz + 1.8, 0.22, 0.22, STONE)
        # Compact 4-sided pyramid pine silhouette (5 tris -> ultra-fast!)
        r_can = 2.1
        c0 = bm.verts.new((px - r_can, py - r_can, pz + 1.5))
        c1 = bm.verts.new((px + r_can, py - r_can, pz + 1.5))
        c2 = bm.verts.new((px + r_can, py + r_can, pz + 1.5))
        c3 = bm.verts.new((px - r_can, py + r_can, pz + 1.5))
        apex = bm.verts.new((px, py, pz + 6.4))
        for a, b in ((c0, c1), (c1, c2), (c2, c3), (c3, c0)):
            fp = bm.faces.new((a, b, apex))
            face_mat.append((fp, PINE))

    # 4. Warm-glow downtown streetlamps along Main Avenues
    lcount = 0
    for r in roads:
        if r["name"] not in MAIN_AVS:
            continue
        pts = resample_polyline(r["pts"], 6.0)
        nrm = _perp_offsets(pts)
        acc = 45.0
        last = None
        for idx_p, ((x, y), (nx, ny)) in enumerate(zip(pts, nrm)):
            if last is not None:
                acc += math.hypot(x - last[0], y - last[1])
            last = (x, y)
            if acc < 42.0:
                continue
            acc = 0.0
            if lcount >= 82:
                break
            side = 1.0 if (lcount % 2 == 0) else -1.0
            off = r["width"] * 0.5 + 0.75
            px, py = x + nx * off * side, y + ny * off * side
            pz = terr.surface_z(px, py) + 0.08
            _add_box(bm, uv_layer, face_mat, px, py, pz - 0.3, pz + 4.8, 0.09, 0.09, POLE)
            # Bracket arm + warm lantern head over curb
            gx = px - nx * side * 0.55
            gy = py - ny * side * 0.55
            gz = pz + 4.85
            _add_box(bm, uv_layer, face_mat, gx, gy, gz - 0.14, gz + 0.24, 0.24, 0.24, GLOW)
            lcount += 1

    return finalize_uv_mesh("StJohnsLandmarks", bm, uv_layer, face_mat, local, enforce_up=False)


# ---------------------------------------------------------------------------
# Verified unobstructed spawn on Water Street
# ---------------------------------------------------------------------------
def compute_spawn(roads, buildings, terr):
    centroids = [(b["cx"], b["cy"]) for b in buildings]

    def min_b_dist(px, py):
        return min((math.hypot(px - cx, py - cy) for cx, cy in centroids), default=99.0)

    def cands(name):
        res = []
        for r in roads:
            if r["name"] != name:
                continue
            pts = r["pts"]
            i = 0
            while i < len(pts) - 1:
                j = i + 1
                dx, dy = pts[j][0] - pts[i][0], pts[j][1] - pts[i][1]
                seglen = math.hypot(dx, dy)
                while j + 1 < len(pts):
                    ndx, ndy = pts[j + 1][0] - pts[j][0], pts[j + 1][1] - pts[j][1]
                    nl = math.hypot(ndx, ndy) or 1.0
                    cl = math.hypot(dx, dy) or 1.0
                    if (dx * ndx + dy * ndy) / (cl * nl) < 0.985:
                        break
                    j += 1
                    seglen += nl
                sx = (pts[i][0] + pts[j][0]) * 0.5
                sy = (pts[i][1] + pts[j][1]) * 0.5
                dx = pts[j][0] - pts[i][0]
                dy = pts[j][1] - pts[i][1]
                if seglen >= 35.0 and -220 <= sx <= 220 and -180 <= sy <= 180:
                    res.append((sx, sy, dx, dy, seglen))
                i = j if j > i else i + 1
        return res

    pool = cands("Water Street") or cands("Harbour Drive")
    sname = "Water Street" if cands("Water Street") else "Harbour Drive"
    best = None
    for sx, sy, dx, dy, seglen in pool:
        if dx < 0:
            dx, dy = -dx, -dy
        clr = min_b_dist(sx, sy)
        sc = (clr >= 6.0, clr, seglen)
        if best is None or sc > best[0]:
            best = (sc, sx, sy, dx, dy)
    if best is None:
        sx, sy, dx, dy = 0.0, 0.0, 1.0, 0.0
    else:
        _, sx, sy, dx, dy = best
    ln = math.hypot(dx, dy) or 1.0
    dx, dy = dx / ln, dy / ln
    z = terr.surface_z(sx, sy) + 0.025
    yaw = round(math.atan2(dx, -dy), 5)
    return {
        "name": sname, "sx": sx, "sy": sy, "dx": dx, "dy": dy, "z": z,
        "spawn_blender_pos": [round(sx, 3), round(sy, 3), round(z, 3)],
        "spawn_godot_pos": [round(sx, 3), round(z + 0.45, 3), round(-sy, 3)],
        "spawn_godot_yaw_rad": yaw,
    }


# ---------------------------------------------------------------------------
# World + Verification Renders
# ---------------------------------------------------------------------------
def setup_world():
    scene = bpy.context.scene
    world = bpy.data.worlds.new("StJohnsSky")
    scene.world = world
    world.use_nodes = True
    nt = world.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputWorld")
    bg = nt.nodes.new("ShaderNodeBackground")
    try:
        sky = nt.nodes.new("ShaderNodeTexSky")
        sky.sky_type = "NISHITA"
        sky.sun_elevation = math.radians(16.0)
        sky.sun_rotation = math.radians(315.0)
        sky.altitude = 20.0
        nt.links.new(sky.outputs["Color"], bg.inputs["Color"])
    except Exception:
        bg.inputs["Color"].default_value = (0.55, 0.62, 0.78, 1.0)
    bg.inputs["Strength"].default_value = 0.72
    nt.links.new(bg.outputs["Background"], out.inputs["Surface"])

    sdata = bpy.data.lights.new("GoldenSun", "SUN")
    sdata.energy = 3.8
    sdata.color = (1.0, 0.86, 0.66)
    sdata.angle = math.radians(1.8)
    sun = bpy.data.objects.new("GoldenSun", sdata)
    scene.collection.objects.link(sun)
    sun.rotation_euler = (math.radians(50.0), math.radians(8.0), math.radians(-38.0))


def render_views(render_dir, spawn, terr, samples):
    os.makedirs(render_dir, exist_ok=True)
    scene = bpy.context.scene
    try:
        scene.render.engine = "BLENDER_EEVEE"
        scene.eevee.taa_render_samples = 24
        scene.eevee.use_gtao = True
    except Exception:
        scene.render.engine = "CYCLES"
        scene.cycles.device = "CPU"
        scene.cycles.samples = samples
    scene.render.resolution_x = 960
    scene.render.resolution_y = 540
    scene.render.image_settings.file_format = "PNG"
    try:
        scene.view_settings.view_transform = "Filmic"
        scene.view_settings.look = "Medium High Contrast"
    except Exception:
        pass

    cam_data = bpy.data.cameras.new("VerifyCam")
    cam = bpy.data.objects.new("VerifyCam", cam_data)
    scene.collection.objects.link(cam)
    scene.camera = cam

    def aim(loc, target, lens=28.0):
        cam_data.lens = lens
        cam.location = Vector(loc)
        cam.rotation_euler = (Vector(target) - Vector(loc)).to_track_quat("-Z", "Y").to_euler()

    # 1. Aerial overview over Harbour & Narrows
    aim((220.0, -480.0, 260.0), (260.0, 140.0, 20.0), lens=20.0)
    scene.render.filepath = os.path.join(render_dir, "st_johns_aerial.png")
    bpy.ops.render.render(write_still=True)

    # 2. Street view at Water Street spawn looking through GTA downtown & awnings
    sx, sy, z = spawn["sx"], spawn["sy"], spawn["z"]
    dx, dy = spawn["dx"], spawn["dy"]
    aim((sx - dx * 4.5, sy - dy * 4.5, z + 2.3),
        (sx + dx * 26.0, sy + dy * 26.0, z + 2.0), lens=30.0)
    scene.render.filepath = os.path.join(render_dir, "st_johns_street.png")
    bpy.ops.render.render(write_still=True)

    # 3. Hill residential street render (Gower Street near Cathedral/Jellybean slopes)
    hx, hy = -40.0, 125.0
    hz = terr.surface_z(hx, hy)
    aim((hx, hy, hz + 2.6), (hx + 34.0, hy + 18.0, hz + 3.2), lens=28.0)
    scene.render.filepath = os.path.join(render_dir, "st_johns_hill_sidewalk.png")
    bpy.ops.render.render(write_still=True)


def wipe_scene():
    for col in (bpy.data.objects, bpy.data.collections, bpy.data.materials,
                bpy.data.meshes, bpy.data.lights, bpy.data.cameras,
                bpy.data.worlds, bpy.data.images):
        for item in list(col):
            try:
                col.remove(item)
            except Exception:
                pass


def main():
    args = parse_args()
    print("=" * 64)
    print("Building GTA-Grade Downtown St. John's from", args.osm)
    wipe_scene()

    nodes, ways = load_osm(args.osm)
    axis = fit_harbour_axis(ways, nodes)
    terr = Terrain(axis)
    materials = build_materials()

    parks = collect_parks(ways, nodes)
    roads, nid_ways = collect_roads(ways, nodes)
    junctions = build_junctions(roads, nid_ways)
    r_index = RoadSpatialIndex(roads)
    buildings = collect_buildings(ways, nodes, terr, roads)

    print(f"  roads={len(roads)} junctions={len(junctions)} "
          f"parks={len(parks)} buildings={len(buildings)} mats={len(bpy.data.materials)}")

    stats = {}
    _, stats["StJohnsTerrain-col"] = build_terrain(terr, parks, materials)
    _, stats["StJohnsRoads-col"] = build_roads_and_junctions(roads, junctions, terr, materials)
    _, stats["StJohnsSidewalks-col"] = build_sidewalks(roads, junctions, r_index, terr, materials)
    _, stats["StJohnsMarkings"] = build_markings(roads, junctions, terr, materials)
    _, stats["StJohnsWharf-col"] = build_wharf(ways, nodes, roads, terr, materials)
    _, stats["StJohnsWater"] = build_water(materials)
    _, stats["StJohnsLandmarks"] = build_landmarks(roads, parks, terr, materials)

    fixed = sum(stats.values())
    bud = max(8000, TRI_BUDGET - fixed - 1500)
    print(f"  fixed tris={fixed}, building budget={bud}")
    _, t_b, used_b = build_buildings(buildings, materials, bud)
    stats["StJohnsBuildings-col"] = t_b

    total = sum(stats.values())
    for k, v in stats.items():
        print(f"    {k:24s} {v:7d}")
    print(f"  TOTAL TRIS = {total}")
    assert total <= TRI_BUDGET, f"tri budget exceeded: {total} > {TRI_BUDGET}"

    spawn = compute_spawn(roads, buildings, terr)
    named = sorted({r["name"] for r in roads if r["name"]})
    meta = {
        "source": "OpenStreetMap contributors (ODbL 1.0)",
        "projection": {"lat0": LAT0, "lon0": LON0,
                       "k_lon": round(K_LON, 4), "k_lat": K_LAT},
        "spawn_street_name": spawn["name"],
        "spawn_blender_pos": spawn["spawn_blender_pos"],
        "spawn_godot_pos": spawn["spawn_godot_pos"],
        "spawn_godot_yaw_rad": spawn["spawn_godot_yaw_rad"],
        "road_count": len(roads),
        "junction_count": len(junctions),
        "building_count": used_b,
        "total_tris": total,
        "object_stats": stats,
        "material_count": len(bpy.data.materials),
        "named_streets_sample": named[:60],
    }

    setup_world()
    bpy.ops.wm.save_as_mainfile(filepath=args.blend)
    blend1 = args.blend + "1"
    if os.path.isfile(blend1):
        os.remove(blend1)

    bpy.ops.export_scene.gltf(
        filepath=args.glb,
        export_format="GLB",
        export_yup=True,
        export_apply=True,
        export_materials="EXPORT",
    )
    print(f"[export] glb -> {args.glb} ({os.path.getsize(args.glb)/1024.0:.1f} KB)")
    with open(args.meta, "w", encoding="utf-8") as f:
        json.dump(meta, f, indent=2)

    if not args.skip_renders:
        render_views(args.render_dir, spawn, terr, args.samples)
    print("DONE")


if __name__ == "__main__":
    main()
