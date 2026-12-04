"""
Procedural Blender 3.6 script: Early-2000s Retro-Realistic Sports Coupe
for Midnight Relay (Newfoundland Coastal Cruiser).

Features:
  - Recessed 2000s swept headlamps with projector + reflector optics and clear polycarbonate lens
  - Recessed wraparound multi-chamber taillights with smoked-ruby lens + spoiler CHMSL
  - Articulated Left/Right frameless doors pivoted on DoorHinge_L / DoorHinge_R
  - Full cabin interior (bucket seats, dashboard, gauges, console, French Vanilla cup) + SteeringWheel
  - Toggleable low-poly DriverAvatar seated behind the wheel, visible through tinted glass
  - Named interaction & attachment Empties for Godot (Seat_*, ExitPoint_*, DoorInteract_*, Cam_Interior, etc.)

Outputs:
  - blender/cars/coupe_2000s.blend
  - godot_project/assets/models/coupe_2000s.glb
  - Verification renders (coupe_front34.png, coupe_side.png, coupe_rear34.png, coupe_door_open.png)

Coordinate conventions:
  - Blender: 1 unit = 1 m, +Z Up, -Y Forward, +X Driver Left (LHD).
  - glTF export (`export_yup=True`): +Y Up, +Z Forward, +X Left.
    Matches Godot 4 VehicleBody3D (`RetroCar` in `test_drive.tscn` &
    `arcade_car.gd` where `global_transform.basis.z` is forward).
"""

import argparse
import json
import math
import os
import struct
import sys

import bpy
import bmesh
from mathutils import Euler, Matrix, Vector


# ---------------------------------------------------------------------------
# Paths & CLI args
# ---------------------------------------------------------------------------
ROOT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
DEFAULT_BLEND_PATH = os.path.join(ROOT_DIR, "blender", "cars", "coupe_2000s.blend")
DEFAULT_GLB_PATH = os.path.join(ROOT_DIR, "godot_project", "assets", "models", "coupe_2000s.glb")
DEFAULT_RENDER_DIR = os.path.join(os.environ.get("TMPDIR", "/tmp"), "midnight_relay_renders")


def parse_args():
    argv = sys.argv
    if "--" in argv:
        argv = argv[argv.index("--") + 1 :]
    else:
        argv = []
    parser = argparse.ArgumentParser(description="Build 2000s Sports Coupe")
    parser.add_argument("--blend", default=DEFAULT_BLEND_PATH)
    parser.add_argument("--glb", default=DEFAULT_GLB_PATH)
    parser.add_argument("--render-dir", default=DEFAULT_RENDER_DIR)
    parser.add_argument("--skip-renders", action="store_true")
    parser.add_argument("--samples", type=int, default=20)
    return parser.parse_args(argv)


# ---------------------------------------------------------------------------
# Design constants (meters)
# ---------------------------------------------------------------------------
CAR_LENGTH = 4.30          # y in [-2.15, +2.15]
CAR_WIDTH = 1.82           # x in [-0.91, +0.91]
CAR_HEIGHT = 1.28          # z in [0.00, +1.28]
WHEELBASE = 2.55
Y_FRONT_AXLE = -WHEELBASE * 0.5   # -1.275
Y_REAR_AXLE = WHEELBASE * 0.5     # +1.275
TIRE_RADIUS = 0.330
TIRE_WIDTH = 0.240
WHEEL_X = 0.775            # outer tire at ~0.895, tucked 1.5 cm inside 0.91 arch
GROUND_CLEARANCE = 0.130
ARCH_RADIUS = 0.368
ARCH_CENTER_Z = 0.336

DOOR_Y_FRONT = -0.545
DOOR_Y_REAR = 0.515
DOOR_Z_BOT = 0.215
DOOR_Z_TOP = 0.805
HINGE_POS_L = Vector((0.875, -0.538, 0.500))
HINGE_POS_R = Vector((-0.875, -0.538, 0.500))
STEER_HUB_POS = Vector((0.360, -0.245, 0.715))
CUP_POS = Vector((0.000, 0.080, 0.395))


# ---------------------------------------------------------------------------
# Math / spline helpers
# ---------------------------------------------------------------------------
def smoothstep(edge0, edge1, x):
    if edge1 == edge0:
        return 0.0
    t = max(0.0, min(1.0, (x - edge0) / (edge1 - edge0)))
    return t * t * (3.0 - 2.0 * t)


def hermite_interp(keys, y):
    """Piecewise smooth cubic Hermite interpolation on sorted (y, val) keys."""
    if y <= keys[0][0]:
        return keys[0][1]
    if y >= keys[-1][0]:
        return keys[-1][1]
    for i in range(len(keys) - 1):
        y0, v0 = keys[i]
        y1, v1 = keys[i + 1]
        if y0 <= y <= y1:
            t = (y - y0) / (y1 - y0)
            if i == 0:
                m0 = (v1 - v0) / (y1 - y0)
            else:
                ym, vm = keys[i - 1]
                m0 = 0.5 * ((v1 - v0) / (y1 - y0) + (v0 - vm) / (y0 - ym))
            if i + 2 >= len(keys):
                m1 = (v1 - v0) / (y1 - y0)
            else:
                yp, vp = keys[i + 2]
                m1 = 0.5 * ((vp - v1) / (yp - y1) + (v1 - v0) / (y1 - y0))
            dy = y1 - y0
            m0 *= dy
            m1 *= dy
            t2 = t * t
            t3 = t2 * t
            h00 = 2 * t3 - 3 * t2 + 1
            h10 = t3 - 2 * t2 + t
            h01 = -2 * t3 + 3 * t2
            h11 = t3 - t2
            return h00 * v0 + h10 * m0 + h01 * v1 + h11 * m1
    return keys[-1][1]


def gaussian(x, center, sigma):
    d = (x - center) / sigma
    return math.exp(-0.5 * d * d)


# ---------------------------------------------------------------------------
# Materials (Blender 3.6 & 4.x Principled BSDF compatible)
# ---------------------------------------------------------------------------
def set_principled_input(bsdf, names, value):
    for name in names:
        if name in bsdf.inputs:
            bsdf.inputs[name].default_value = value
            return


def make_material(
    name,
    base_color,
    metallic=0.0,
    roughness=0.4,
    clearcoat=0.0,
    clearcoat_roughness=0.05,
    specular=0.5,
    alpha=1.0,
    blend_mode="OPAQUE",
    emission_color=None,
    emission_strength=0.0,
):
    mat = bpy.data.materials.new(name=name)
    mat.use_nodes = True
    nodes = mat.node_tree.nodes
    bsdf = next(n for n in nodes if n.type == "BSDF_PRINCIPLED")
    set_principled_input(bsdf, ["Base Color"], (*base_color, 1.0))
    set_principled_input(bsdf, ["Metallic"], metallic)
    set_principled_input(bsdf, ["Roughness"], roughness)
    set_principled_input(bsdf, ["Clearcoat", "Coat Weight"], clearcoat)
    set_principled_input(
        bsdf, ["Clearcoat Roughness", "Coat Roughness"], clearcoat_roughness
    )
    set_principled_input(bsdf, ["Specular", "Specular IOR Level"], specular)
    set_principled_input(bsdf, ["Alpha"], alpha)
    if alpha < 1.0 or blend_mode != "OPAQUE":
        mat.blend_method = blend_mode
        if hasattr(mat, "shadow_method"):
            mat.shadow_method = "NONE"
        if hasattr(mat, "use_backface_culling"):
            mat.use_backface_culling = False
    if emission_color is not None and emission_strength > 0.0:
        set_principled_input(
            bsdf, ["Emission", "Emission Color"], (*emission_color, 1.0)
        )
        set_principled_input(bsdf, ["Emission Strength"], emission_strength)
    return mat


def create_materials():
    """Create coastal 2000s retro-realistic material palette."""
    mats = {}
    mats["paint"] = make_material(
        "CarPaint_AtlanticCoral",
        base_color=(0.55, 0.078, 0.058),
        metallic=0.48,
        roughness=0.19,
        clearcoat=1.0,
        clearcoat_roughness=0.032,
        specular=0.65,
    )
    mats["glass"] = make_material(
        "CarGlass_Tinted",
        base_color=(0.035, 0.055, 0.075),
        metallic=0.05,
        roughness=0.04,
        clearcoat=1.0,
        clearcoat_roughness=0.02,
        specular=0.92,
        alpha=0.36,
        blend_mode="BLEND",
    )
    mats["clear_lens"] = make_material(
        "Light_ClearLens",
        base_color=(0.88, 0.94, 1.0),
        metallic=0.0,
        roughness=0.035,
        clearcoat=1.0,
        clearcoat_roughness=0.02,
        specular=0.95,
        alpha=0.22,
        blend_mode="BLEND",
    )
    mats["red_lens"] = make_material(
        "Light_RubyLens",
        base_color=(0.62, 0.015, 0.015),
        metallic=0.0,
        roughness=0.055,
        clearcoat=1.0,
        clearcoat_roughness=0.02,
        specular=0.92,
        alpha=0.50,
        blend_mode="BLEND",
        emission_color=(0.55, 0.012, 0.010),
        emission_strength=0.45,
    )
    mats["trim"] = make_material(
        "Trim_MatteBlack",
        base_color=(0.030, 0.032, 0.036),
        metallic=0.0,
        roughness=0.62,
        specular=0.32,
    )
    mats["gloss_black"] = make_material(
        "Trim_GlossBlack",
        base_color=(0.016, 0.018, 0.022),
        metallic=0.12,
        roughness=0.12,
        clearcoat=0.85,
        clearcoat_roughness=0.04,
        specular=0.85,
    )
    mats["dark_chrome"] = make_material(
        "Chrome_DarkHousing",
        base_color=(0.16, 0.17, 0.19),
        metallic=0.92,
        roughness=0.16,
        specular=0.88,
    )
    mats["alloy"] = make_material(
        "Alloy_BrushedSilver",
        base_color=(0.65, 0.67, 0.70),
        metallic=0.92,
        roughness=0.25,
        specular=0.72,
    )
    mats["chrome"] = make_material(
        "Chrome_Bright",
        base_color=(0.88, 0.90, 0.92),
        metallic=1.0,
        roughness=0.07,
        specular=0.94,
    )
    mats["rubber"] = make_material(
        "Tire_Rubber",
        base_color=(0.022, 0.023, 0.025),
        metallic=0.0,
        roughness=0.80,
        specular=0.25,
    )
    mats["brake"] = make_material(
        "Brake_Steel",
        base_color=(0.24, 0.25, 0.27),
        metallic=0.85,
        roughness=0.40,
    )
    mats["headlight"] = make_material(
        "Light_HeadlampWarm",
        base_color=(1.0, 0.93, 0.78),
        metallic=0.0,
        roughness=0.06,
        emission_color=(1.0, 0.88, 0.65),
        emission_strength=3.6,
    )
    mats["amber"] = make_material(
        "Light_AmberIndicator",
        base_color=(0.94, 0.38, 0.03),
        metallic=0.0,
        roughness=0.14,
        emission_color=(0.98, 0.40, 0.02),
        emission_strength=1.9,
    )
    mats["taillight"] = make_material(
        "Light_TaillightRed",
        base_color=(0.68, 0.010, 0.010),
        metallic=0.0,
        roughness=0.08,
        emission_color=(0.95, 0.015, 0.012),
        emission_strength=2.8,
    )
    mats["reverse"] = make_material(
        "Light_ReverseClear",
        base_color=(0.86, 0.90, 0.94),
        metallic=0.0,
        roughness=0.10,
        emission_color=(0.88, 0.92, 0.96),
        emission_strength=0.9,
    )
    mats["plate"] = make_material(
        "Plate_OffWhite",
        base_color=(0.74, 0.75, 0.72),
        metallic=0.0,
        roughness=0.45,
        specular=0.4,
    )
    mats["interior_dark"] = make_material(
        "Interior_Charcoal",
        base_color=(0.048, 0.052, 0.060),
        metallic=0.0,
        roughness=0.78,
        specular=0.25,
    )
    mats["seat_fabric"] = make_material(
        "Interior_Seat",
        base_color=(0.092, 0.098, 0.112),
        metallic=0.0,
        roughness=0.86,
        specular=0.20,
    )
    mats["dash_accent"] = make_material(
        "Interior_GaugeGlow",
        base_color=(0.95, 0.62, 0.22),
        metallic=0.0,
        roughness=0.2,
        emission_color=(0.95, 0.62, 0.22),
        emission_strength=1.6,
    )
    mats["driver_jacket"] = make_material(
        "Driver_Jacket",
        base_color=(0.08, 0.19, 0.27),
        metallic=0.0,
        roughness=0.80,
        specular=0.20,
    )
    mats["driver_skin"] = make_material(
        "Driver_Skin",
        base_color=(0.62, 0.42, 0.31),
        metallic=0.0,
        roughness=0.65,
        specular=0.28,
    )
    mats["driver_hair"] = make_material(
        "Driver_Hair",
        base_color=(0.05, 0.035, 0.025),
        metallic=0.0,
        roughness=0.75,
        specular=0.20,
    )
    mats["cup_white"] = make_material(
        "Prop_CoffeeCup",
        base_color=(0.88, 0.85, 0.80),
        metallic=0.0,
        roughness=0.55,
        specular=0.35,
    )
    return mats


def ensure_material_slots(obj, mat_list):
    obj.data.materials.clear()
    for m in mat_list:
        obj.data.materials.append(m)


def set_smooth_shading(obj):
    for p in obj.data.polygons:
        p.use_smooth = True


def finalize_mesh_transforms(obj):
    bpy.context.view_layer.objects.active = obj
    obj.select_set(True)
    bpy.ops.object.transform_apply(location=False, rotation=True, scale=True)
    obj.select_set(False)


def clean_mesh(obj):
    if obj.type != "MESH":
        return
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    bmesh.ops.dissolve_degenerate(bm, dist=1e-5, edges=bm.edges[:])
    bm.to_mesh(obj.data)
    bm.free()
    obj.data.validate(verbose=True, clean_customdata=True)
    obj.data.update()


def join_objects(objs, target_name):
    for o in objs:
        if o.type == "MESH":
            o.data.validate(clean_customdata=True)
            o.data.update()
    bpy.ops.object.select_all(action="DESELECT")
    for o in objs:
        o.select_set(True)
    bpy.context.view_layer.objects.active = objs[0]
    bpy.ops.object.join()
    joined = bpy.context.active_object
    joined.name = target_name
    joined.data.name = target_name
    joined.data.validate(verbose=True, clean_customdata=True)
    joined.data.update()
    return joined


def duplicate_mesh_object(src_obj, new_name):
    copy_obj = src_obj.copy()
    copy_obj.data = src_obj.data.copy()
    copy_obj.name = new_name
    copy_obj.data.name = new_name
    bpy.context.scene.collection.objects.link(copy_obj)
    return copy_obj


def apply_boolean(target, cutter, op="DIFFERENCE", solver="EXACT"):
    mod = target.modifiers.new(f"Bool_{cutter.name}", "BOOLEAN")
    mod.operation = op
    mod.solver = solver
    mod.object = cutter
    bpy.context.view_layer.objects.active = target
    bpy.ops.object.modifier_apply(modifier=mod.name)


def shift_mesh_origin_to_world(obj, pivot_world):
    """Translate vertices so object can sit at local (0,0,0) under a pivot parent."""
    for v in obj.data.vertices:
        v.co -= pivot_world
    obj.data.update()


# ---------------------------------------------------------------------------
# Body profile functions (Porsche 996 / Nissan 350Z / Honda S2000 feel)
# ---------------------------------------------------------------------------
WIDTH_KEYS = [
    (-2.15, 0.48),
    (-2.05, 0.72),
    (-1.86, 0.842),
    (-1.55, 0.890),
    (-1.275, 0.905),   # Front wheel arch flare
    (-0.78, 0.885),
    (-0.15, 0.878),    # Door waist
    (0.55, 0.888),
    (1.25, 0.910),     # Muscular rear haunch
    (1.75, 0.875),
    (2.04, 0.750),
    (2.15, 0.520),
]

Z_TOP_KEYS = [
    (-2.15, 0.435),
    (-2.02, 0.540),
    (-1.75, 0.652),
    (-1.275, 0.750),
    (-0.62, 0.798),
    (0.05, 0.810),
    (0.95, 0.845),
    (1.55, 0.865),
    (1.96, 0.870),
    (2.11, 0.835),
    (2.15, 0.795),
]

Z_SHOULDER_KEYS = [
    (-2.15, 0.430),
    (-2.02, 0.525),
    (-1.72, 0.648),
    (-1.275, 0.770),
    (-0.62, 0.785),
    (0.05, 0.798),
    (0.75, 0.828),
    (1.275, 0.868),
    (1.78, 0.852),
    (2.06, 0.815),
    (2.15, 0.780),
]

Z_BOT_KEYS = [
    (-2.15, 0.165),
    (-1.95, 0.142),
    (-1.65, 0.132),
    (1.55, 0.132),
    (1.88, 0.175),
    (2.15, 0.265),
]


def eval_hw(y):
    hw = hermite_interp(WIDTH_KEYS, y)
    arch_flare = 0.010 * gaussian(y, Y_FRONT_AXLE, 0.24) + 0.012 * gaussian(
        y, Y_REAR_AXLE, 0.26
    )
    return min(0.910, hw + arch_flare)


def eval_body_section(y):
    """Return half-ring points [(x, z), ...] from bottom-center up to top-center."""
    hw_max = eval_hw(y)
    z_top = hermite_interp(Z_TOP_KEYS, y)
    z_sh = hermite_interp(Z_SHOULDER_KEYS, y)
    z_bot = hermite_interp(Z_BOT_KEYS, y)

    end_taper = smoothstep(1.85, 2.15, abs(y))
    w_bot = hw_max * (0.86 - 0.15 * end_taper)
    w_sill = hw_max * (0.94 - 0.06 * end_taper)
    w_mid = hw_max
    w_sh = hw_max * (0.930 - 0.06 * end_taper)
    w_deck = hw_max * (0.83 - 0.12 * end_taper)

    h = z_sh - z_bot
    z_sill = z_bot + 0.09 * h
    z_lower = z_bot + 0.28 * h
    z_mid = z_bot + 0.56 * h
    z_upper = z_bot + 0.82 * h
    z_deck = z_sh - 0.010 * (1.0 - end_taper)

    hood_dip = 0.018 * gaussian(y, -1.25, 0.45) * (1.0 - smoothstep(-0.75, -0.55, y))
    z_center_top = z_top - hood_dip

    half_pts = [
        (0.0, z_bot),
        (w_bot * 0.55, z_bot),
        (w_bot, z_bot + 0.015),
        (w_sill, z_sill),
        (w_mid * 0.992, z_lower),
        (w_mid, z_mid),
        (w_sh * 0.988, z_upper),
        (w_sh, z_sh),
        (w_deck, z_deck),
        (w_deck * 0.50, z_center_top + 0.008),
        (0.0, z_center_top),
    ]
    return half_pts


def eval_body_surface_point(y, z_target):
    """Interpolate outer body X at (y, z_target) for flush side mounting."""
    half_pts = eval_body_section(y)
    side_pts = half_pts[2:9]
    if z_target <= side_pts[0][1]:
        return side_pts[0][0]
    if z_target >= side_pts[-1][1]:
        return side_pts[-1][0]
    for i in range(len(side_pts) - 1):
        x0, z0 = side_pts[i]
        x1, z1 = side_pts[i + 1]
        if z0 <= z_target <= z1 and z1 > z0:
            t = (z_target - z0) / (z1 - z0)
            return x0 + t * (x1 - x0)
    return eval_hw(y)


def eval_fender_corner_point(y, u_across):
    """Evaluate exact 3D point on the upper front fender/hood corner at longitudinal y."""
    half_pts = eval_body_section(y)
    pts = [half_pts[6], half_pts[7], half_pts[8], half_pts[9]]
    seg = u_across * (len(pts) - 1)
    i = min(len(pts) - 2, max(0, int(seg)))
    t = seg - i
    x = pts[i][0] * (1.0 - t) + pts[i + 1][0] * t
    z = pts[i][1] * (1.0 - t) + pts[i + 1][1] * t
    return x, y, z


def eval_rear_corner_point(ax, z_target):
    """Evaluate exact rear fascia surface Y for wraparound taillights at |x|=ax, z=z_target."""
    # Rear nose curves back toward center y=2.15 and wraps forward along side x->0.88
    y_center = 2.148 - 0.215 * max(0.0, (ax - 0.28) / 0.56) ** 2.1
    if z_target > 0.72:
        y_center -= 0.025 * ((z_target - 0.72) / 0.12)
    return y_center


# ---------------------------------------------------------------------------
# Cutters for Recessed Headlamps, Taillights, Cabin Tub & Door Openings
# ---------------------------------------------------------------------------
def build_headlamp_pocket_cutter(side, sx_sign, mats):
    """Sculpted swept almond headlamp bucket cutter that carves a 5.5 cm deep recess."""
    bm = bmesh.new()
    u_steps = 12
    v_steps = 8
    front_grid = []
    back_grid = []
    n_out = Vector((sx_sign * 0.50, -0.62, 0.60)).normalized()

    for iu in range(u_steps):
        u = iu / (u_steps - 1)  # 0 (nose inboard) -> 1 (fender swept tail)
        y_pos = -2.060 + 0.395 * u
        w_env = math.sin(u * math.pi) ** 0.62
        u_mid = 0.42 + 0.08 * u
        u_span = 0.66 * max(0.10, w_env)
        f_row, b_row = [], []
        for iv in range(v_steps):
            v = iv / (v_steps - 1) - 0.5
            ua = max(0.04, min(0.95, u_mid + v * u_span))
            fx, fy, fz = eval_fender_corner_point(y_pos, ua)
            surf = Vector((sx_sign * fx, fy, fz))
            depth = 0.018 + 0.055 * max(0.0, 1.0 - 4.0 * v * v) * (math.sin(u * math.pi) ** 0.5)
            f_row.append(bm.verts.new(surf + n_out * 0.050))
            b_row.append(bm.verts.new(surf - n_out * depth))
        front_grid.append(f_row)
        back_grid.append(b_row)

    for iu in range(u_steps - 1):
        for iv in range(v_steps - 1):
            bm.faces.new(
                (front_grid[iu][iv], front_grid[iu + 1][iv], front_grid[iu + 1][iv + 1], front_grid[iu][iv + 1])
            )
            bm.faces.new(
                (back_grid[iu][iv + 1], back_grid[iu + 1][iv + 1], back_grid[iu + 1][iv], back_grid[iu][iv])
            )
    for iu in range(u_steps - 1):
        bm.faces.new((front_grid[iu][0], back_grid[iu][0], back_grid[iu + 1][0], front_grid[iu + 1][0]))
        bm.faces.new((front_grid[iu + 1][-1], back_grid[iu + 1][-1], back_grid[iu][-1], front_grid[iu][-1]))
    for iv in range(v_steps - 1):
        bm.faces.new((front_grid[0][iv + 1], back_grid[0][iv + 1], back_grid[0][iv], front_grid[0][iv]))
        bm.faces.new((front_grid[-1][iv], back_grid[-1][iv], back_grid[-1][iv + 1], front_grid[-1][iv + 1]))

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    m = bpy.data.meshes.new(f"_HeadlampPocket_{side}")
    bm.to_mesh(m)
    bm.free()
    obj = bpy.data.objects.new(f"_HeadlampPocket_{side}", m)
    bpy.context.scene.collection.objects.link(obj)
    ensure_material_slots(obj, [mats["dark_chrome"]])
    return obj


def build_taillight_pocket_cutter(side, sx_sign, mats):
    """Sculpted wraparound rear taillight pocket cutter (~5.5 cm deep into rear fascia)."""
    bm = bmesh.new()
    xs = [0.33, 0.42, 0.51, 0.60, 0.67, 0.72]
    rings = []
    for ix, ax in enumerate(xs):
        t = ix / (len(xs) - 1)
        x = sx_sign * ax
        y_surf = eval_rear_corner_point(ax, 0.715) - 0.012 * (t ** 2)
        n_dir = Vector((sx_sign * (0.10 + 0.48 * t), 1.0 - 0.18 * t, 0.04)).normalized()
        h_scale = 0.74 if ix in (0, len(xs) - 1) else (0.94 if ix in (1, 4) else 1.0)
        z_mid = 0.715 + 0.012 * t
        hz = 0.056 * h_scale

        p_in_bot = Vector((x, y_surf, z_mid - hz)) - n_dir * 0.055
        p_out_bot = Vector((x, y_surf, z_mid - hz)) + n_dir * 0.045
        p_out_top = Vector((x, y_surf, z_mid + hz)) + n_dir * 0.045
        p_in_top = Vector((x, y_surf, z_mid + hz)) - n_dir * 0.055
        rings.append([bm.verts.new(p) for p in (p_in_bot, p_out_bot, p_out_top, p_in_top)])

    for i in range(len(rings) - 1):
        r0, r1 = rings[i], rings[i + 1]
        for k in range(4):
            kn = (k + 1) % 4
            bm.faces.new((r0[k], r0[kn], r1[kn], r1[k]))
    bm.faces.new(rings[0][::-1])
    bm.faces.new(rings[-1])
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    m = bpy.data.meshes.new(f"_TaillightPocket_{side}")
    bm.to_mesh(m)
    bm.free()
    obj = bpy.data.objects.new(f"_TaillightPocket_{side}", m)
    bpy.context.scene.collection.objects.link(obj)
    ensure_material_slots(obj, [mats["dark_chrome"]])
    return obj


def build_cabin_cutters(mats):
    """Return 3 separate convex manifold cutters (cabin tub + L/R doorways) so EXACT boolean never self-intersects."""
    cutters = []

    bm = bmesh.new()
    cabin_yz = [
        (-0.54, 0.215),  # front footwell bottom
        (-0.54, 0.680),  # front firewall below cowl
        (-0.34, 0.900),  # clears windshield cowl & dash top
        (0.76,  0.920),  # behind seatbacks / parcel shelf top
        (0.76,  0.215),  # rear bulkhead bottom
    ]
    cx = 0.715
    ring_l = [bm.verts.new(Vector((cx, y, z))) for (y, z) in cabin_yz]
    ring_r = [bm.verts.new(Vector((-cx, y, z))) for (y, z) in cabin_yz]
    n = len(cabin_yz)
    for k in range(n):
        kn = (k + 1) % n
        bm.faces.new((ring_l[k], ring_l[kn], ring_r[kn], ring_r[k]))
    bm.faces.new(ring_l)
    bm.faces.new(ring_r[::-1])
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    m = bpy.data.meshes.new("_CabinTubCutter")
    bm.to_mesh(m)
    bm.free()
    cab_obj = bpy.data.objects.new("_CabinTubCutter", m)
    bpy.context.scene.collection.objects.link(cab_obj)
    ensure_material_slots(cab_obj, [mats["trim"]])
    cutters.append(cab_obj)

    for side, sx_sign in [("L", 1.0), ("R", -1.0)]:
        bpy.ops.mesh.primitive_cube_add(size=1.0)
        d_box = bpy.context.active_object
        d_box.name = f"_DoorOpeningCutter_{side}"
        x_mid = sx_sign * 0.87
        y_mid = 0.5 * (DOOR_Y_FRONT + DOOR_Y_REAR)
        y_len = DOOR_Y_REAR - DOOR_Y_FRONT
        z_top = DOOR_Z_TOP + 0.09
        z_mid = 0.5 * (DOOR_Z_BOT + z_top)
        z_h = z_top - DOOR_Z_BOT
        d_box.location = (x_mid, y_mid, z_mid)
        d_box.scale = (0.46, y_len, z_h)
        finalize_mesh_transforms(d_box)
        ensure_material_slots(d_box, [mats["trim"]])
        cutters.append(d_box)

    return cutters


# ---------------------------------------------------------------------------
# Lower Body + Carved Doors
# ---------------------------------------------------------------------------
def build_lower_body_and_doors(mats):
    """Build sculpted lower body shell, carve recessed light pockets + open doorways,
    and slice matching body-conforming left/right door skins."""
    y_stations = [
        -2.150, -2.120, -2.060, -1.960, -1.820, -1.660,
        -1.500, -1.360, -1.275, -1.190, -1.040, -0.860,
        -0.640, -0.400, -0.100, 0.250, 0.600, 0.920,
        1.120, 1.275, 1.430, 1.620, 1.820, 1.970,
        2.075, 2.125, 2.150,
    ]

    bm = bmesh.new()
    rings = []
    for idx, y in enumerate(y_stations):
        half_pts = eval_body_section(y)
        ring_coords = []
        for px, pz in half_pts:
            ring_coords.append((px, y, pz))
        for i in range(len(half_pts) - 2, 0, -1):
            px, pz = half_pts[i]
            ring_coords.append((-px, y, pz))

        if idx == 0:
            ring_coords = [
                (x, y + 0.075 * (x / 0.50) ** 2, z) for (x, y, z) in ring_coords
            ]
        elif idx == len(y_stations) - 1:
            ring_coords = [
                (x, y - 0.065 * (x / 0.50) ** 2, z) for (x, y, z) in ring_coords
            ]
        rings.append([bm.verts.new(Vector(c)) for c in ring_coords])

    n_ring = len(rings[0])
    for r_i in range(len(rings) - 1):
        r0, r1 = rings[r_i], rings[r_i + 1]
        for j in range(n_ring):
            jn = (j + 1) % n_ring
            bm.faces.new((r0[j], r0[jn], r1[jn], r1[j]))

    v_front = bm.verts.new(Vector((0.0, -2.165, 0.34)))
    v_rear = bm.verts.new(Vector((0.0, 2.162, 0.54)))
    r_f, r_b = rings[0], rings[-1]
    for j in range(n_ring):
        jn = (j + 1) % n_ring
        bm.faces.new((v_front, r_f[jn], r_f[j]))
        bm.faces.new((v_rear, r_b[j], r_b[jn]))

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)

    mesh = bpy.data.meshes.new("LowerBodyMesh")
    bm.to_mesh(mesh)
    bm.free()

    body = bpy.data.objects.new("LowerBody", mesh)
    bpy.context.scene.collection.objects.link(body)
    ensure_material_slots(body, [mats["paint"], mats["trim"], mats["dark_chrome"]])
    set_smooth_shading(body)

    sub = body.modifiers.new("Subsurf", "SUBSURF")
    sub.levels = 1
    sub.render_levels = 1
    bpy.context.view_layer.objects.active = body
    bpy.ops.object.modifier_apply(modifier=sub.name)

    # Save pristine outer-skin copy BEFORE carving doors & pockets so doors match seamlessly
    door_skin_src = duplicate_mesh_object(body, "_DoorSkinSource")

    # Carve exterior door skins with a 4 mm shut-line gap around perimeter
    door_skins = {}
    for side, sx_sign in [("L", 1.0), ("R", -1.0)]:
        skin = duplicate_mesh_object(door_skin_src, f"DoorSkin_{side}")
        bpy.ops.mesh.primitive_cube_add(size=1.0)
        d_cut = bpy.context.active_object
        d_cut.name = f"_DoorSlice_{side}"
        x_mid = sx_sign * 0.90
        y_mid = 0.5 * ((DOOR_Y_FRONT + 0.0025) + (DOOR_Y_REAR - 0.0025))
        y_len = (DOOR_Y_REAR - 0.0025) - (DOOR_Y_FRONT + 0.0025)
        z_mid = 0.5 * ((DOOR_Z_BOT + 0.002) + (DOOR_Z_TOP + 0.06))
        z_h = (DOOR_Z_TOP + 0.06) - (DOOR_Z_BOT + 0.002)
        d_cut.location = (x_mid, y_mid, z_mid)
        d_cut.scale = (0.36, y_len, z_h)
        finalize_mesh_transforms(d_cut)
        apply_boolean(skin, d_cut, op="INTERSECT", solver="EXACT")
        bpy.data.objects.remove(d_cut, do_unlink=True)
        ensure_material_slots(skin, [mats["paint"]])
        for poly in skin.data.polygons:
            poly.material_index = 0
        set_smooth_shading(skin)
        door_skins[side] = skin

    bpy.data.objects.remove(door_skin_src, do_unlink=True)

    # Carve wheel arches, grille, rear plate, headlamp pockets, taillight pockets & open cabin/doorways
    cutters = []
    for label, wy in [("Front", Y_FRONT_AXLE), ("Rear", Y_REAR_AXLE)]:
        for side_label, sx_sign in [("L", 1.0), ("R", -1.0)]:
            bpy.ops.mesh.primitive_cylinder_add(
                vertices=48,
                radius=ARCH_RADIUS,
                depth=0.60,
                location=(sx_sign * 0.86, wy, ARCH_CENTER_Z),
                rotation=(0.0, math.pi * 0.5, 0.0),
            )
            c = bpy.context.active_object
            c.name = f"_ArchCutter_{label}_{side_label}"
            ensure_material_slots(c, [mats["paint"]])
            cutters.append(c)

    bpy.ops.mesh.primitive_cube_add(size=1.0, location=(0.0, -2.14, 0.272))
    grille_cut = bpy.context.active_object
    grille_cut.name = "_GrilleCutter"
    grille_cut.scale = (0.94, 0.23, 0.155)
    finalize_mesh_transforms(grille_cut)
    ensure_material_slots(grille_cut, [mats["trim"]])
    cutters.append(grille_cut)

    bpy.ops.mesh.primitive_cube_add(size=1.0, location=(0.0, 2.155, 0.495))
    plate_cut = bpy.context.active_object
    plate_cut.name = "_PlateCutter"
    plate_cut.scale = (0.48, 0.09, 0.130)
    finalize_mesh_transforms(plate_cut)
    ensure_material_slots(plate_cut, [mats["trim"]])
    cutters.append(plate_cut)

    for side, sx_sign in [("L", 1.0), ("R", -1.0)]:
        cutters.append(build_headlamp_pocket_cutter(side, sx_sign, mats))
        cutters.append(build_taillight_pocket_cutter(side, sx_sign, mats))

    cutters.extend(build_cabin_cutters(mats))

    for c in cutters:
        apply_boolean(body, c, op="DIFFERENCE", solver="EXACT")

    for c in cutters:
        bpy.data.objects.remove(c, do_unlink=True)

    set_smooth_shading(body)
    return body, door_skins


# ---------------------------------------------------------------------------
# Fastback Greenhouse (Open Door Windows + Semi-Transparent Rear/Front Glass)
# ---------------------------------------------------------------------------
def build_greenhouse(mats):
    """
    Build sleek sloped fastback greenhouse:
    - Front windshield, rear quarter glass, and fastback rear glass use semi-transparent CarGlass_Tinted
      so the cabin interior & driver are clearly visible from outside.
    - Front door window openings (between A-pillar and B-pillar) are left OPEN so glass moves with Door_L/R!
    """
    stations = [
        (-0.66, 0.748, 0.710, 0.728, 0.788),   # 0: Cowl base (embedded)
        (-0.56, 0.744, 0.692, 0.734, 0.855),   # 1: Lower windshield edge
        (-0.28, 0.734, 0.648, 0.742, 1.055),   # 2: Mid windshield / door window front
        (0.02,  0.724, 0.598, 0.750, 1.245),   # 3: Windshield header
        (0.32,  0.726, 0.580, 0.758, 1.280),   # 4: Roof peak (1.28 m)
        (0.56,  0.730, 0.582, 0.766, 1.262),   # 5: Mid roof / B-pillar zone
        (0.86,  0.734, 0.592, 0.774, 1.195),   # 6: Quarter glass zone
        (1.12,  0.736, 0.608, 0.780, 1.118),   # 7: Side window rear taper / C-pillar
        (1.48,  0.734, 0.625, 0.784, 0.990),   # 8: Fastback rear glass lower
        (1.70,  0.726, 0.635, 0.785, 0.910),   # 9: Rear glass base
        (1.90,  0.695, 0.610, 0.780, 0.840),   # 10: Fastback tail blend
    ]

    bm = bmesh.new()
    rings = []
    for si, (y, wb, wt, zb, zt) in enumerate(stations):
        crown_extra = 0.016 if 0.0 <= y <= 0.85 else 0.008
        h = zt - zb
        x_rail = wt + 0.055 * (wb - wt)
        y_rail = y - 0.14 if si == 7 else y
        pts = [
            Vector((wb, y, zb)),
            Vector((wb * 0.985, y, zb + 0.14 * h)),
            Vector((x_rail, y_rail, zb + 0.83 * h)),
            Vector((wt * 0.88, y, zt - 0.008)),
            Vector((wt * 0.45, y, zt + crown_extra * 0.38)),
            Vector((0.0, y, zt + crown_extra * 0.55)),
            Vector((-wt * 0.45, y, zt + crown_extra * 0.38)),
            Vector((-wt * 0.88, y, zt - 0.008)),
            Vector((-x_rail, y_rail, zb + 0.83 * h)),
            Vector((-wb * 0.985, y, zb + 0.14 * h)),
            Vector((-wb, y, zb)),
        ]
        rings.append([bm.verts.new(p) for p in pts])

    role_layer = bm.faces.layers.int.new("gh_role")
    # 0=paint, 1=front_glass, 2=quarter_glass_L, 3=quarter_glass_R, 4=rear_glass, 20=door_open_L, 30=door_open_R
    for si in range(len(rings) - 1):
        r0, r1 = rings[si], rings[si + 1]
        for qi in range(10):
            f = bm.faces.new((r0[qi], r0[qi + 1], r1[qi + 1], r1[qi]))
            role = 0
            if si in (1, 2) and qi in (3, 4, 5, 6):
                role = 1
            elif si in (2, 3, 4) and qi == 1:
                role = 20
            elif si in (5, 6) and qi == 1:
                role = 2
            elif si in (2, 3, 4) and qi == 8:
                role = 30
            elif si in (5, 6) and qi == 8:
                role = 3
            elif si in (5, 6, 7, 8) and qi in (3, 4, 5, 6):
                role = 4
            f[role_layer] = role

    f_cap0 = bm.faces.new(rings[0])
    f_cap1 = bm.faces.new(list(reversed(rings[-1])))
    f_cap0[role_layer] = 0
    f_cap1[role_layer] = 0
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)

    bm.faces.ensure_lookup_table()
    role_by_idx = {f.index: f[role_layer] for f in bm.faces}

    mesh = bpy.data.meshes.new("GreenhouseMesh")
    bm.to_mesh(mesh)
    bm.free()

    gh = bpy.data.objects.new("Greenhouse", mesh)
    bpy.context.scene.collection.objects.link(gh)
    ensure_material_slots(
        gh,
        [
            mats["paint"],
            mats["glass"],
            mats["glass"],
            mats["glass"],
            mats["glass"],
            mats["trim"],
            mats["trim"],
        ],
    )
    for idx, poly in enumerate(gh.data.polygons):
        r = role_by_idx.get(idx, 0)
        if r == 20:
            poly.material_index = 5
        elif r == 30:
            poly.material_index = 6
        else:
            poly.material_index = r

    sub = gh.modifiers.new("Subsurf", "SUBSURF")
    sub.levels = 1
    sub.render_levels = 1
    bpy.context.view_layer.objects.active = gh
    bpy.ops.object.modifier_apply(modifier=sub.name)

    bm2 = bmesh.new()
    bm2.from_mesh(gh.data)
    bm2.faces.ensure_lookup_table()

    final_mat = {}
    for f in bm2.faces:
        if f.material_index == 0:
            final_mat[f] = 0
        elif f.material_index in (5, 6):
            final_mat[f] = f.material_index
        else:
            final_mat[f] = 1

    # Inset and recess fixed glass panes (front windshield, rear quarter, fastback rear)
    for region_idx in (1, 2, 3, 4):
        region_faces = [f for f in bm2.faces if f.material_index == region_idx]
        if not region_faces:
            continue
        res_inset = bmesh.ops.inset_region(
            bm2,
            faces=region_faces,
            thickness=0.009,
            depth=-0.005,
            use_boundary=True,
            use_even_offset=False,
            use_relative_offset=False,
        )
        for f in res_inset.get("faces", []):
            final_mat[f] = 2  # matte-black rubber seal
        for f in region_faces:
            if f.is_valid:
                final_mat[f] = 1  # semi-transparent tinted glass

    # Cut open the front door windows cleanly while preserving a neat rubber window frame
    to_delete = []
    for open_idx in (5, 6):
        open_faces = [f for f in bm2.faces if f.material_index == open_idx]
        if not open_faces:
            continue
        res_seal = bmesh.ops.inset_region(
            bm2,
            faces=open_faces,
            thickness=0.008,
            depth=-0.003,
            use_boundary=True,
            use_even_offset=False,
            use_relative_offset=False,
        )
        for f in res_seal.get("faces", []):
            final_mat[f] = 2
        for f in open_faces:
            if f.is_valid:
                to_delete.append(f)

    if to_delete:
        bmesh.ops.delete(bm2, geom=to_delete, context="FACES")

    bmesh.ops.recalc_face_normals(bm2, faces=bm2.faces)
    bm2.faces.ensure_lookup_table()
    final_idx_map = {f.index: final_mat.get(f, 0) for f in bm2.faces if f.is_valid}
    bm2.to_mesh(gh.data)
    bm2.free()

    ensure_material_slots(gh, [mats["paint"], mats["glass"], mats["trim"]])
    for idx, poly in enumerate(gh.data.polygons):
        poly.material_index = final_idx_map.get(idx, 0)

    # Flush contoured gloss-black B-pillar divider tucked cleanly inside the roof rail
    parts = [gh]
    for side, sx_sign in [("L", 1.0), ("R", -1.0)]:
        bm_bp = bmesh.new()
        z_steps = [0.785, 0.875, 0.965, 1.045, 1.110]
        bp_rings = []
        for zs in z_steps:
            t = (zs - 0.785) / (1.110 - 0.785)
            x_outer = sx_sign * (0.716 - 0.088 * (t ** 1.15))
            x_inner = sx_sign * (abs(x_outer) - 0.024)
            y_f = 0.495 + 0.036 * t
            y_b = 0.550 + 0.036 * t
            pts = [
                Vector((x_inner, y_f, zs)),
                Vector((x_outer, y_f, zs)),
                Vector((x_outer, y_b, zs)),
                Vector((x_inner, y_b, zs)),
            ]
            bp_rings.append([bm_bp.verts.new(p) for p in pts])
        for i in range(len(bp_rings) - 1):
            r0, r1 = bp_rings[i], bp_rings[i + 1]
            for k in range(4):
                kn = (k + 1) % 4
                bm_bp.faces.new((r0[k], r0[kn], r1[kn], r1[k]))
        bmesh.ops.recalc_face_normals(bm_bp, faces=bm_bp.faces)
        m_bp = bpy.data.meshes.new(f"BPillar_{side}")
        bm_bp.to_mesh(m_bp)
        bm_bp.free()
        bp = bpy.data.objects.new(f"BPillar_{side}", m_bp)
        bpy.context.scene.collection.objects.link(bp)
        ensure_material_slots(bp, [mats["trim"]])
        set_smooth_shading(bp)
        parts.append(bp)

    gh_final = join_objects(parts, "Greenhouse")
    set_smooth_shading(gh_final)
    return gh_final


# ---------------------------------------------------------------------------
# Articulated Door Assemblies (Outer Skin + Door Card + Frameless Glass + Mirror + Handle)
# ---------------------------------------------------------------------------
def build_door_assembly(side, sx_sign, door_skin, hinge_pos, mats):
    """Assemble complete articulated door pivoted at hinge_pos."""
    parts = [door_skin]

    # 1) Sculpted interior door card strictly inboard of DoorSkin (no outer bleed-through!)
    bm_dc = bmesh.new()
    y_stations = [-0.505, -0.32, 0.0, 0.32, 0.480]
    dc_rings = []
    for y in y_stations:
        x_outer_top = sx_sign * 0.726
        x_outer_mid = sx_sign * 0.728
        x_outer_bot = sx_sign * 0.728
        x_in_top = sx_sign * 0.692
        x_in_mid = sx_sign * 0.688
        x_in_bot = sx_sign * 0.698
        pts = [
            Vector((x_outer_bot, y, 0.240)),
            Vector((x_outer_mid, y, 0.500)),
            Vector((x_outer_top, y, 0.772)),
            Vector((x_in_top, y, 0.768)),
            Vector((x_in_mid, y, 0.500)),
            Vector((x_in_bot, y, 0.240)),
        ]
        dc_rings.append([bm_dc.verts.new(p) for p in pts])

    for i in range(len(dc_rings) - 1):
        r0, r1 = dc_rings[i], dc_rings[i + 1]
        for k in range(6):
            kn = (k + 1) % 6
            if sx_sign > 0:
                bm_dc.faces.new((r0[k], r0[kn], r1[kn], r1[k]))
            else:
                bm_dc.faces.new((r0[kn], r0[k], r1[k], r1[kn]))
    bm_dc.faces.new(dc_rings[0][::-1] if sx_sign > 0 else dc_rings[0])
    bm_dc.faces.new(dc_rings[-1] if sx_sign > 0 else dc_rings[-1][::-1])
    bmesh.ops.recalc_face_normals(bm_dc, faces=bm_dc.faces)

    m_dc = bpy.data.meshes.new(f"DoorCard_{side}")
    bm_dc.to_mesh(m_dc)
    bm_dc.free()
    dc = bpy.data.objects.new(f"DoorCard_{side}", m_dc)
    bpy.context.scene.collection.objects.link(dc)
    ensure_material_slots(dc, [mats["interior_dark"]])
    set_smooth_shading(dc)
    parts.append(dc)

    # Interior armrest + silver pull accent
    bpy.ops.mesh.primitive_cube_add(
        size=1.0, location=(sx_sign * 0.678, 0.04, 0.525)
    )
    arm = bpy.context.active_object
    arm.name = f"DoorArmrest_{side}"
    arm.scale = (0.042, 0.42, 0.045)
    finalize_mesh_transforms(arm)
    ensure_material_slots(arm, [mats["seat_fabric"]])
    set_smooth_shading(arm)
    parts.append(arm)

    bpy.ops.mesh.primitive_cube_add(
        size=1.0, location=(sx_sign * 0.684, 0.18, 0.675)
    )
    in_latch = bpy.context.active_object
    in_latch.name = f"DoorInnerLatch_{side}"
    in_latch.scale = (0.015, 0.095, 0.025)
    finalize_mesh_transforms(in_latch)
    ensure_material_slots(in_latch, [mats["alloy"]])
    parts.append(in_latch)

    # 2) Contoured frameless 2000s coupe window glass mounted to the door
    # Follows the exact A-pillar -> roof-rail -> B-pillar tumblehome curve
    win_cols = [
        (-0.34, 0.768, 0.875),
        (-0.18, 0.768, 0.990),
        (0.02,  0.772, 1.138),
        (0.26,  0.776, 1.158),
        (0.495, 0.782, 1.112),
    ]
    bm_gl = bmesh.new()
    gl_cols = []
    for y_w, zb_w, zt_w in win_cols:
        col = []
        for iz in range(4):
            tz = iz / 3.0
            z_p = zb_w + tz * (zt_w - zb_w)
            # Match Greenhouse tumblehome contour
            x_p = sx_sign * (0.722 - 0.105 * (tz ** 1.12))
            col.append(bm_gl.verts.new(Vector((x_p, y_w, z_p))))
        gl_cols.append(col)

    for ic in range(len(gl_cols) - 1):
        c0, c1 = gl_cols[ic], gl_cols[ic + 1]
        for iz in range(3):
            if sx_sign > 0:
                bm_gl.faces.new((c0[iz], c1[iz], c1[iz + 1], c0[iz + 1]))
            else:
                bm_gl.faces.new((c0[iz + 1], c1[iz + 1], c1[iz], c0[iz]))
    bmesh.ops.recalc_face_normals(bm_gl, faces=bm_gl.faces)

    m_gl = bpy.data.meshes.new(f"DoorGlass_{side}")
    bm_gl.to_mesh(m_gl)
    bm_gl.free()
    gl = bpy.data.objects.new(f"DoorGlass_{side}", m_gl)
    bpy.context.scene.collection.objects.link(gl)
    ensure_material_slots(gl, [mats["glass"]])
    set_smooth_shading(gl)
    parts.append(gl)

    # 3) Side mirror (mounted on the door ahead of glass) + exterior chrome handle
    bpy.ops.mesh.primitive_cube_add(
        size=1.0, location=(sx_sign * 0.790, -0.455, 0.832)
    )
    stalk = bpy.context.active_object
    stalk.name = f"MirrorStalk_{side}"
    stalk.scale = (0.095, 0.062, 0.025)
    stalk.rotation_euler = (0.0, math.radians(-18.0 * sx_sign), 0.0)
    finalize_mesh_transforms(stalk)
    ensure_material_slots(stalk, [mats["trim"]])
    parts.append(stalk)

    bpy.ops.mesh.primitive_uv_sphere_add(
        segments=16,
        ring_count=10,
        radius=0.068,
        location=(sx_sign * 0.868, -0.432, 0.862),
    )
    m_shell = bpy.context.active_object
    m_shell.name = f"MirrorHousing_{side}"
    m_shell.scale = (1.18, 0.82, 0.68)
    m_shell.rotation_euler = (0.0, 0.0, math.radians(-12.0 * sx_sign))
    finalize_mesh_transforms(m_shell)
    ensure_material_slots(m_shell, [mats["paint"]])
    set_smooth_shading(m_shell)
    parts.append(m_shell)

    bpy.ops.mesh.primitive_cylinder_add(
        vertices=14,
        radius=0.052,
        depth=0.012,
        location=(sx_sign * 0.868, -0.378, 0.862),
        rotation=(math.radians(90.0), 0.0, math.radians(-12.0 * sx_sign)),
    )
    m_glass = bpy.context.active_object
    m_glass.name = f"MirrorGlass_{side}"
    m_glass.scale = (1.15, 0.72, 1.0)
    finalize_mesh_transforms(m_glass)
    ensure_material_slots(m_glass, [mats["glass"]])
    parts.append(m_glass)

    bpy.ops.mesh.primitive_cube_add(
        size=1.0, location=(sx_sign * 0.878, 0.30, 0.720)
    )
    handle = bpy.context.active_object
    handle.name = f"DoorHandle_{side}"
    handle.scale = (0.022, 0.140, 0.026)
    finalize_mesh_transforms(handle)
    bev = handle.modifiers.new("Bevel", "BEVEL")
    bev.width = 0.006
    bev.segments = 2
    bpy.context.view_layer.objects.active = handle
    bpy.ops.object.modifier_apply(modifier=bev.name)
    ensure_material_slots(handle, [mats["chrome"]])
    set_smooth_shading(handle)
    parts.append(handle)

    door = join_objects(parts, f"Door_{side}")
    shift_mesh_origin_to_world(door, hinge_pos)
    set_smooth_shading(door)
    return door


# ---------------------------------------------------------------------------
# Smooth Wheel Arch Liners & Seamless Body-Conforming Fender Lips
# ---------------------------------------------------------------------------
def build_arch_liners_and_lips(mats):
    objs = []
    n_arc = 36
    for label, wy in [("Front", Y_FRONT_AXLE), ("Rear", Y_REAR_AXLE)]:
        z_c = ARCH_CENTER_Z
        for side_label, sx_sign in [("L", 1.0), ("R", -1.0)]:
            bm = bmesh.new()
            x_out = sx_sign * 0.870
            x_in = sx_sign * 0.565
            r_tub = ARCH_RADIUS + 0.006
            arc_angles = [
                -0.10 * math.pi + (1.20 * math.pi) * i / (n_arc - 1)
                for i in range(n_arc)
            ]
            ring_out, ring_in = [], []
            for a in arc_angles:
                vy = wy - math.cos(a) * r_tub
                vz = z_c + math.sin(a) * r_tub
                ring_out.append(bm.verts.new(Vector((x_out, vy, vz))))
                ring_in.append(bm.verts.new(Vector((x_in, vy, vz))))
            for i in range(n_arc - 1):
                if sx_sign > 0:
                    bm.faces.new((ring_out[i], ring_out[i + 1], ring_in[i + 1], ring_in[i]))
                else:
                    bm.faces.new((ring_out[i + 1], ring_out[i], ring_in[i], ring_in[i + 1]))
            v_hub = bm.verts.new(Vector((x_in, wy, z_c)))
            for i in range(n_arc - 1):
                if sx_sign > 0:
                    bm.faces.new((v_hub, ring_in[i], ring_in[i + 1]))
                else:
                    bm.faces.new((v_hub, ring_in[i + 1], ring_in[i]))
            bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
            m = bpy.data.meshes.new(f"WheelTub_{label}_{side_label}")
            bm.to_mesh(m)
            bm.free()
            tub = bpy.data.objects.new(f"WheelTub_{label}_{side_label}", m)
            bpy.context.scene.collection.objects.link(tub)
            ensure_material_slots(tub, [mats["trim"]])
            set_smooth_shading(tub)
            objs.append(tub)

            bm2 = bmesh.new()
            lip_angles = [
                -0.04 * math.pi + (1.08 * math.pi) * i / (n_arc - 1)
                for i in range(n_arc)
            ]
            lip_rings = []
            for a in lip_angles:
                ca, sa = math.cos(a), math.sin(a)
                top_fade = math.sin(max(0.0, min(math.pi, a))) ** 0.70
                lip_w = 0.011 + 0.015 * top_fade
                vy_in = wy - ca * (ARCH_RADIUS - 0.004)
                vz_in = max(0.145, z_c + sa * (ARCH_RADIUS - 0.004))
                vy_out = wy - ca * (ARCH_RADIUS + lip_w)
                vz_out = max(0.145, z_c + sa * (ARCH_RADIUS + lip_w))

                x_surf = max(eval_body_surface_point(vy_out, vz_out), eval_hw(vy_out) * 0.965)
                x_outer = sx_sign * (x_surf + 0.011 * top_fade)
                x_inner = sx_sign * (x_surf - 0.032)
                pts = [
                    Vector((x_inner, vy_in, vz_in)),
                    Vector((x_outer - sx_sign * 0.002, vy_in, vz_in)),
                    Vector((x_outer, vy_out, vz_out)),
                    Vector((x_inner + sx_sign * 0.010, vy_out, vz_out)),
                ]
                lip_rings.append([bm2.verts.new(p) for p in pts])
            for i in range(n_arc - 1):
                r0, r1 = lip_rings[i], lip_rings[i + 1]
                for k in range(3):
                    bm2.faces.new((r0[k], r0[k + 1], r1[k + 1], r1[k]))
            bmesh.ops.recalc_face_normals(bm2, faces=bm2.faces)
            m2 = bpy.data.meshes.new(f"ArchLip_{label}_{side_label}")
            bm2.to_mesh(m2)
            bm2.free()
            lip = bpy.data.objects.new(f"ArchLip_{label}_{side_label}", m2)
            bpy.context.scene.collection.objects.link(lip)
            ensure_material_slots(lip, [mats["paint"]])
            set_smooth_shading(lip)
            objs.append(lip)
    return objs


# ---------------------------------------------------------------------------
# Front Details: Splitter, Grille, Recessed Projector Headlamps & Flush Clear Lenses
# ---------------------------------------------------------------------------
def build_front_details(mats):
    objs = []

    # 1) Matte black chin splitter across front bumper bottom
    bm = bmesh.new()
    xs = [-0.76, -0.58, -0.35, 0.0, 0.35, 0.58, 0.76]
    rings = []
    for x in xs:
        ax = abs(x)
        y_front = -2.172 + 0.16 * (ax / 0.76) ** 2.1
        y_back = y_front + 0.14
        z_bot = 0.125 + 0.012 * (ax / 0.76) ** 2
        z_top = z_bot + 0.026
        pts = [
            Vector((x, y_front, z_bot)),
            Vector((x, y_front - 0.006, z_top)),
            Vector((x, y_back, z_top + 0.005)),
            Vector((x, y_back, z_bot)),
        ]
        rings.append([bm.verts.new(p) for p in pts])
    for i in range(len(rings) - 1):
        r0, r1 = rings[i], rings[i + 1]
        for k in range(4):
            kn = (k + 1) % 4
            bm.faces.new((r0[k], r0[kn], r1[kn], r1[k]))
    bm.faces.new(rings[0][::-1])
    bm.faces.new(rings[-1])
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    m = bpy.data.meshes.new("FrontSplitter")
    bm.to_mesh(m)
    bm.free()
    splitter = bpy.data.objects.new("FrontSplitter", m)
    bpy.context.scene.collection.objects.link(splitter)
    ensure_material_slots(splitter, [mats["trim"]])
    set_smooth_shading(splitter)
    objs.append(splitter)

    # 2) Front grille radiator backing + beveled top lip + 3 horizontal slats
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=(0.0, -2.040, 0.272))
    rad = bpy.context.active_object
    rad.name = "GrilleRadiatorBacking"
    rad.scale = (0.93, 0.04, 0.155)
    finalize_mesh_transforms(rad)
    ensure_material_slots(rad, [mats["trim"]])
    objs.append(rad)

    bpy.ops.mesh.primitive_cube_add(size=1.0, location=(0.0, -2.092, 0.352))
    g_top = bpy.context.active_object
    g_top.name = "GrilleTopLip"
    g_top.scale = (0.96, 0.055, 0.018)
    finalize_mesh_transforms(g_top)
    bev = g_top.modifiers.new("Bevel", "BEVEL")
    bev.width = 0.005
    bev.segments = 2
    bpy.context.view_layer.objects.active = g_top
    bpy.ops.object.modifier_apply(modifier=bev.name)
    ensure_material_slots(g_top, [mats["trim"]])
    set_smooth_shading(g_top)
    objs.append(g_top)

    for sz in [0.225, 0.272, 0.318]:
        bpy.ops.mesh.primitive_cube_add(size=1.0, location=(0.0, -2.075, sz))
        slat = bpy.context.active_object
        slat.name = f"GrilleSlat_{sz:.3f}"
        slat.scale = (0.91, 0.055, 0.014)
        finalize_mesh_transforms(slat)
        ensure_material_slots(slat, [mats["trim"]])
        objs.append(slat)

    # 3) Early-2000s Recessed Headlamp Clusters + Flush Clear Polycarbonate Outer Lenses
    n_dir_fwd = Vector((0.0, -1.0, 0.05)).normalized()
    fwd_quat = n_dir_fwd.to_track_quat("Z", "Y")

    for side, sx_sign in [("L", 1.0), ("R", -1.0)]:
        n_out = Vector((sx_sign * 0.50, -0.62, 0.60)).normalized()

        # 3a) Recessed dark-chrome reflector bucket floor + perimeter bezel ring
        bm_b = bmesh.new()
        u_steps = 12
        v_steps = 8
        back_grid = []
        front_ring_pts = []
        for iu in range(u_steps):
            u = iu / (u_steps - 1)
            y_pos = -2.055 + 0.385 * u
            w_env = math.sin(u * math.pi) ** 0.62
            u_mid = 0.42 + 0.08 * u
            u_span = 0.64 * max(0.10, w_env)
            b_row = []
            for iv in range(v_steps):
                v = iv / (v_steps - 1) - 0.5
                ua = max(0.05, min(0.94, u_mid + v * u_span))
                fx, fy, fz = eval_fender_corner_point(y_pos, ua)
                surf = Vector((sx_sign * fx, fy, fz))
                depth = 0.012 + 0.042 * max(0.0, 1.0 - 4.0 * v * v) * (math.sin(u * math.pi) ** 0.5)
                b_row.append(bm_b.verts.new(surf - n_out * depth))
            back_grid.append(b_row)

        for iu in range(u_steps - 1):
            for iv in range(v_steps - 1):
                if sx_sign > 0:
                    bm_b.faces.new(
                        (back_grid[iu][iv], back_grid[iu + 1][iv], back_grid[iu + 1][iv + 1], back_grid[iu][iv + 1])
                    )
                else:
                    bm_b.faces.new(
                        (back_grid[iu][iv + 1], back_grid[iu + 1][iv + 1], back_grid[iu + 1][iv], back_grid[iu][iv])
                    )
        bmesh.ops.recalc_face_normals(bm_b, faces=bm_b.faces)
        m_b = bpy.data.meshes.new(f"HeadlampBucket_{side}")
        bm_b.to_mesh(m_b)
        bm_b.free()
        bucket = bpy.data.objects.new(f"HeadlampBucket_{side}", m_b)
        bpy.context.scene.collection.objects.link(bucket)
        ensure_material_slots(bucket, [mats["dark_chrome"]])
        set_smooth_shading(bucket)
        objs.append(bucket)

        # 3b) Internal Projector & Reflector Optics aimed cleanly forward (-Y) inside the pocket
        # Main inboard low-beam projector + outer high-beam reflector
        optics_specs = [
            (0.28, 0.44, 0.044, 0.032, True),   # main HID/halogen projector
            (0.56, 0.46, 0.036, 0.026, False),  # high-beam reflector
        ]
        for p_idx, (u_p, ua_p, shroud_r, bulb_r, is_proj) in enumerate(optics_specs):
            y_p = -2.055 + 0.385 * u_p
            fx, fy, fz = eval_fender_corner_point(y_p, ua_p)
            center = Vector((sx_sign * fx, fy, fz)) - n_out * 0.024

            bpy.ops.mesh.primitive_cylinder_add(
                vertices=24,
                radius=shroud_r,
                depth=0.044,
                location=center,
            )
            shroud = bpy.context.active_object
            shroud.name = f"HeadlampShroud_{side}_{p_idx}"
            shroud.rotation_euler = fwd_quat.to_euler()
            finalize_mesh_transforms(shroud)
            ensure_material_slots(shroud, [mats["chrome"]])
            set_smooth_shading(shroud)
            objs.append(shroud)

            bpy.ops.mesh.primitive_uv_sphere_add(
                segments=18,
                ring_count=10,
                radius=bulb_r,
                location=center + n_dir_fwd * (0.012 if is_proj else 0.004),
            )
            lens = bpy.context.active_object
            lens.name = f"HeadlampOptic_{side}_{p_idx}"
            lens.scale = (1.0, 1.0, 0.65 if is_proj else 0.45)
            lens.rotation_euler = fwd_quat.to_euler()
            finalize_mesh_transforms(lens)
            ensure_material_slots(lens, [mats["headlight"]])
            set_smooth_shading(lens)
            objs.append(lens)

        # Swept amber turn signal strip tucked inside outer corner
        y_a = -2.055 + 0.385 * 0.80
        ax_a, ay_a, az_a = eval_fender_corner_point(y_a, 0.32)
        amber_pos = Vector((sx_sign * ax_a, ay_a, az_a)) - n_out * 0.018
        bpy.ops.mesh.primitive_uv_sphere_add(
            segments=14,
            ring_count=8,
            radius=0.024,
            location=amber_pos,
        )
        amb = bpy.context.active_object
        amb.name = f"HeadlampAmber_{side}"
        amb.scale = (0.7, 1.8, 0.45)
        amb.rotation_euler = (math.radians(15), 0.0, math.radians(-20 * sx_sign))
        finalize_mesh_transforms(amb)
        ensure_material_slots(amb, [mats["amber"]])
        set_smooth_shading(amb)
        objs.append(amb)

        # 3c) Flush Clear Polycarbonate Cover Lens with crisp gloss-black perimeter gasket
        bm_cov = bmesh.new()
        cov_grid = []
        for iu in range(u_steps):
            u = iu / (u_steps - 1)
            y_pos = -2.058 + 0.392 * u
            w_env = math.sin(u * math.pi) ** 0.62
            u_mid = 0.42 + 0.08 * u
            u_span = 0.66 * max(0.10, w_env)
            c_row = []
            for iv in range(v_steps):
                v = iv / (v_steps - 1) - 0.5
                ua = max(0.04, min(0.95, u_mid + v * u_span))
                fx, fy, fz = eval_fender_corner_point(y_pos, ua)
                edge_fade = max(0.0, 1.0 - 4.0 * v * v) * math.sin(u * math.pi)
                offset = -0.002 + 0.004 * edge_fade
                c_row.append(bm_cov.verts.new(Vector((sx_sign * fx, fy, fz)) + n_out * offset))
            cov_grid.append(c_row)

        cov_mats = {}
        for iu in range(u_steps - 1):
            for iv in range(v_steps - 1):
                if sx_sign > 0:
                    f = bm_cov.faces.new(
                        (cov_grid[iu][iv], cov_grid[iu + 1][iv], cov_grid[iu + 1][iv + 1], cov_grid[iu][iv + 1])
                    )
                else:
                    f = bm_cov.faces.new(
                        (cov_grid[iu][iv + 1], cov_grid[iu + 1][iv + 1], cov_grid[iu + 1][iv], cov_grid[iu][iv])
                    )
                if iu == 0 or iu == u_steps - 2 or iv == 0 or iv == v_steps - 2:
                    cov_mats[f] = 0  # gloss_black perimeter gasket
                else:
                    cov_mats[f] = 1  # clear polycarbonate cover

        bmesh.ops.recalc_face_normals(bm_cov, faces=bm_cov.faces)
        bm_cov.faces.ensure_lookup_table()
        cov_idx_map = {f.index: m for f, m in cov_mats.items() if f.is_valid}
        m_cov = bpy.data.meshes.new(f"HeadlampCover_{side}")
        bm_cov.to_mesh(m_cov)
        bm_cov.free()
        cov = bpy.data.objects.new(f"HeadlampCover_{side}", m_cov)
        bpy.context.scene.collection.objects.link(cov)
        ensure_material_slots(cov, [mats["gloss_black"], mats["clear_lens"]])
        for idx, poly in enumerate(cov.data.polygons):
            poly.material_index = cov_idx_map.get(idx, 1)
        set_smooth_shading(cov)
        objs.append(cov)

    # 4) Subtle chrome front nose badge sitting cleanly on nose
    _, fy_b, fz_b = eval_fender_corner_point(-2.085, 0.99)
    bpy.ops.mesh.primitive_cylinder_add(
        vertices=16,
        radius=0.025,
        depth=0.010,
        location=(0.0, -2.092, fz_b + 0.005),
        rotation=(math.radians(68.0), 0.0, 0.0),
    )
    badge = bpy.context.active_object
    badge.name = "FrontBadge"
    badge.scale = (1.25, 1.0, 0.85)
    finalize_mesh_transforms(badge)
    ensure_material_slots(badge, [mats["chrome"]])
    set_smooth_shading(badge)
    objs.append(badge)

    return objs


# ---------------------------------------------------------------------------
# Side & Rear Details: Recessed Multi-Chamber Taillights, CHMSL, Spoiler, Diffuser
# ---------------------------------------------------------------------------
def build_side_and_rear_details(mats):
    objs = []

    # 1) Matte-black lower rocker skirt trim neatly between front & rear arches
    for side, sx_sign in [("L", 1.0), ("R", -1.0)]:
        bpy.ops.mesh.primitive_cube_add(
            size=1.0, location=(sx_sign * 0.785, 0.0, 0.145)
        )
        skirt = bpy.context.active_object
        skirt.name = f"RockerSkirt_{side}"
        skirt.scale = (0.065, 1.66, 0.034)
        finalize_mesh_transforms(skirt)
        bev = skirt.modifiers.new("Bevel", "BEVEL")
        bev.width = 0.008
        bev.segments = 2
        bpy.context.view_layer.objects.active = skirt
        bpy.ops.object.modifier_apply(modifier=bev.name)
        ensure_material_slots(skirt, [mats["trim"]])
        set_smooth_shading(skirt)
        objs.append(skirt)

    # 2) Integrated subtle rear decklid lip spoiler + recessed CHMSL stop bar
    bm_sp = bmesh.new()
    sp_xs = [-0.64, -0.42, 0.0, 0.42, 0.64]
    sp_rings = []
    for x in sp_xs:
        ax = abs(x)
        y_edge = 2.09 - 0.065 * (ax / 0.64) ** 2
        z_base = 0.844 - 0.015 * (ax / 0.64) ** 2
        pts = [
            Vector((x, y_edge - 0.12, z_base)),
            Vector((x, y_edge, z_base + 0.044)),
            Vector((x, y_edge + 0.022, z_base + 0.036)),
            Vector((x, y_edge - 0.02, z_base - 0.012)),
        ]
        sp_rings.append([bm_sp.verts.new(p) for p in pts])
    for i in range(len(sp_rings) - 1):
        r0, r1 = sp_rings[i], sp_rings[i + 1]
        for k in range(4):
            kn = (k + 1) % 4
            bm_sp.faces.new((r0[k], r0[kn], r1[kn], r1[k]))
    bm_sp.faces.new(sp_rings[0][::-1])
    bm_sp.faces.new(sp_rings[-1])
    bmesh.ops.recalc_face_normals(bm_sp, faces=bm_sp.faces)
    m_sp = bpy.data.meshes.new("RearLipSpoiler")
    bm_sp.to_mesh(m_sp)
    bm_sp.free()
    spoiler = bpy.data.objects.new("RearLipSpoiler", m_sp)
    bpy.context.scene.collection.objects.link(spoiler)
    ensure_material_slots(spoiler, [mats["paint"]])
    bev = spoiler.modifiers.new("Bevel", "BEVEL")
    bev.width = 0.008
    bev.segments = 2
    bpy.context.view_layer.objects.active = spoiler
    bpy.ops.object.modifier_apply(modifier=bev.name)
    set_smooth_shading(spoiler)
    objs.append(spoiler)

    bpy.ops.mesh.primitive_cube_add(size=1.0, location=(0.0, 2.110, 0.874))
    chmsl = bpy.context.active_object
    chmsl.name = "SpoilerCHMSL"
    chmsl.scale = (0.28, 0.016, 0.014)
    finalize_mesh_transforms(chmsl)
    ensure_material_slots(chmsl, [mats["taillight"]])
    objs.append(chmsl)

    # 3) Recessed Multi-Chamber 2000s Wraparound Taillights + Flush Smoked-Ruby Outer Lenses
    rear_quat = Vector((0.0, 1.0, 0.0)).to_track_quat("Z", "Y")
    for side, sx_sign in [("L", 1.0), ("R", -1.0)]:
        # 3a) Recessed dark chrome inner tray tucked inside pocket
        bm_tr = bmesh.new()
        xs = [0.34, 0.42, 0.51, 0.60, 0.67, 0.715]
        tr_rings = []
        for ix, ax in enumerate(xs):
            t = ix / (len(xs) - 1)
            x = sx_sign * ax
            y_surf = eval_rear_corner_point(ax, 0.715) - 0.012 * (t ** 2)
            n_dir = Vector((sx_sign * (0.10 + 0.48 * t), 1.0 - 0.18 * t, 0.04)).normalized()
            h_scale = 0.72 if ix in (0, len(xs) - 1) else 1.0
            z_mid = 0.715 + 0.012 * t
            hz = 0.046 * h_scale
            p_b = Vector((x, y_surf, z_mid - hz)) - n_dir * 0.026
            p_t = Vector((x, y_surf, z_mid + hz)) - n_dir * 0.026
            tr_rings.append([bm_tr.verts.new(p_b), bm_tr.verts.new(p_t)])

        for i in range(len(tr_rings) - 1):
            r0, r1 = tr_rings[i], tr_rings[i + 1]
            if sx_sign > 0:
                bm_tr.faces.new((r0[0], r1[0], r1[1], r0[1]))
            else:
                bm_tr.faces.new((r0[1], r1[1], r1[0], r0[0]))
        bmesh.ops.recalc_face_normals(bm_tr, faces=bm_tr.faces)
        m_tr = bpy.data.meshes.new(f"TaillightTray_{side}")
        bm_tr.to_mesh(m_tr)
        bm_tr.free()
        tray = bpy.data.objects.new(f"TaillightTray_{side}", m_tr)
        bpy.context.scene.collection.objects.link(tray)
        ensure_material_slots(tray, [mats["dark_chrome"]])
        set_smooth_shading(tray)
        objs.append(tray)

        # 3b) Twin sports-coupe circular jewel brake/tail optics tucked cleanly inside pocket
        for c_idx, (ax_c, rad_c, z_c) in enumerate([(0.46, 0.035, 0.718), (0.57, 0.033, 0.722)]):
            y_c = eval_rear_corner_point(ax_c, z_c) - 0.024
            ring_pos = Vector((sx_sign * ax_c, y_c, z_c))
            ang_z = math.radians(-10.0 * sx_sign if c_idx == 0 else -18.0 * sx_sign)

            bpy.ops.mesh.primitive_cylinder_add(
                vertices=24,
                radius=rad_c + 0.006,
                depth=0.020,
                location=ring_pos,
            )
            bezel = bpy.context.active_object
            bezel.name = f"TaillightBezel_{side}_{c_idx}"
            bezel.rotation_euler = (rear_quat.to_euler().x, rear_quat.to_euler().y, ang_z)
            finalize_mesh_transforms(bezel)
            ensure_material_slots(bezel, [mats["chrome"]])
            set_smooth_shading(bezel)
            objs.append(bezel)

            bpy.ops.mesh.primitive_uv_sphere_add(
                segments=18,
                ring_count=10,
                radius=rad_c * 0.84,
                location=ring_pos + Vector((sx_sign * 0.002, 0.006, 0.0)),
            )
            bulb = bpy.context.active_object
            bulb.name = f"TaillightCore_{side}_{c_idx}"
            bulb.scale = (1.0, 0.42, 1.0)
            bulb.rotation_euler = (0.0, 0.0, ang_z)
            finalize_mesh_transforms(bulb)
            ensure_material_slots(bulb, [mats["taillight"]])
            set_smooth_shading(bulb)
            objs.append(bulb)

        # Inboard clear reverse lamp bar + outer amber indicator tucked cleanly behind cover
        y_rev = eval_rear_corner_point(0.375, 0.692) - 0.020
        bpy.ops.mesh.primitive_cube_add(
            size=1.0, location=(sx_sign * 0.380, y_rev, 0.692)
        )
        rev = bpy.context.active_object
        rev.name = f"ReverseLamp_{side}"
        rev.scale = (0.056, 0.016, 0.022)
        rev.rotation_euler = (0.0, 0.0, math.radians(-5.0 * sx_sign))
        finalize_mesh_transforms(rev)
        ensure_material_slots(rev, [mats["reverse"]])
        objs.append(rev)

        y_amb = eval_rear_corner_point(0.655, 0.726) - 0.026
        bpy.ops.mesh.primitive_cube_add(
            size=1.0, location=(sx_sign * 0.655, y_amb, 0.726)
        )
        amb = bpy.context.active_object
        amb.name = f"TailAmber_{side}"
        amb.scale = (0.052, 0.020, 0.024)
        amb.rotation_euler = (0.0, 0.0, math.radians(-26.0 * sx_sign))
        finalize_mesh_transforms(amb)
        ensure_material_slots(amb, [mats["amber"]])
        objs.append(amb)

        # 3c) Flush curved smoked-ruby polycarbonate outer cover lens with gloss-black perimeter seal
        bm_cov = bmesh.new()
        xs_c = [0.332, 0.42, 0.51, 0.60, 0.67, 0.718]
        v_steps = 5
        cov_grid = []
        for ix, ax in enumerate(xs_c):
            t = ix / (len(xs_c) - 1)
            x = sx_sign * ax
            y_surf = eval_rear_corner_point(ax, 0.715) - 0.012 * (t ** 2)
            n_dir = Vector((sx_sign * (0.10 + 0.48 * t), 1.0 - 0.18 * t, 0.04)).normalized()
            h_scale = 0.74 if ix in (0, len(xs_c) - 1) else (0.94 if ix in (1, 4) else 1.0)
            z_mid = 0.715 + 0.012 * t
            hz = 0.054 * h_scale
            col = []
            for iv in range(v_steps):
                v = iv / (v_steps - 1) - 0.5
                z_p = z_mid + 2.0 * v * hz
                bulge = -0.002 + 0.004 * max(0.0, 1.0 - 4.0 * v * v) * math.sin(t * math.pi)
                col.append(bm_cov.verts.new(Vector((x, y_surf, z_p)) + n_dir * bulge))
            cov_grid.append(col)

        cov_mats = {}
        for ix in range(len(xs_c) - 1):
            for iv in range(v_steps - 1):
                if sx_sign > 0:
                    f = bm_cov.faces.new(
                        (cov_grid[ix][iv], cov_grid[ix + 1][iv], cov_grid[ix + 1][iv + 1], cov_grid[ix][iv + 1])
                    )
                else:
                    f = bm_cov.faces.new(
                        (cov_grid[ix][iv + 1], cov_grid[ix + 1][iv + 1], cov_grid[ix + 1][iv], cov_grid[ix][iv])
                    )
                if ix == 0 or ix == len(xs_c) - 2 or iv == 0 or iv == v_steps - 2:
                    cov_mats[f] = 0  # gloss_black gasket
                elif ix == 1 and iv == 1:
                    cov_mats[f] = 2  # clear window over reverse lamp
                else:
                    cov_mats[f] = 1  # smoked ruby cover

        bmesh.ops.recalc_face_normals(bm_cov, faces=bm_cov.faces)
        bm_cov.faces.ensure_lookup_table()
        cov_idx_map = {f.index: m for f, m in cov_mats.items() if f.is_valid}
        m_cov = bpy.data.meshes.new(f"TaillightCover_{side}")
        bm_cov.to_mesh(m_cov)
        bm_cov.free()
        cov = bpy.data.objects.new(f"TaillightCover_{side}", m_cov)
        bpy.context.scene.collection.objects.link(cov)
        ensure_material_slots(cov, [mats["gloss_black"], mats["red_lens"], mats["clear_lens"]])
        for idx, poly in enumerate(cov.data.polygons):
            poly.material_index = cov_idx_map.get(idx, 1)
        set_smooth_shading(cov)
        objs.append(cov)

    # 4) Rear License Plate inside the recess
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=(0.0, 2.114, 0.495))
    plate = bpy.context.active_object
    plate.name = "RearLicensePlate"
    plate.scale = (0.34, 0.012, 0.105)
    finalize_mesh_transforms(plate)
    bev = plate.modifiers.new("Bevel", "BEVEL")
    bev.width = 0.004
    bev.segments = 1
    bpy.context.view_layer.objects.active = plate
    bpy.ops.object.modifier_apply(modifier=bev.name)
    ensure_material_slots(plate, [mats["plate"]])
    set_smooth_shading(plate)
    objs.append(plate)

    # 5) Curved Rear Lower Diffuser + Twin Chrome Exhaust Tips
    bm_df = bmesh.new()
    df_xs = [-0.54, -0.36, -0.18, 0.0, 0.18, 0.36, 0.54]
    df_rings = []
    for x in df_xs:
        ax = abs(x)
        y_back = 2.132 - 0.095 * (ax / 0.54) ** 2.0
        y_front = y_back - 0.18
        z_bot = 0.175 + 0.018 * (ax / 0.54) ** 2
        z_top = 0.275
        pts = [
            Vector((x, y_front, z_bot)),
            Vector((x, y_back, z_bot + 0.010)),
            Vector((x, y_back - 0.015, z_top)),
            Vector((x, y_front, z_top)),
        ]
        df_rings.append([bm_df.verts.new(p) for p in pts])
    for i in range(len(df_rings) - 1):
        r0, r1 = df_rings[i], df_rings[i + 1]
        for k in range(4):
            kn = (k + 1) % 4
            bm_df.faces.new((r0[k], r0[kn], r1[kn], r1[k]))
    bm_df.faces.new(df_rings[0][::-1])
    bm_df.faces.new(df_rings[-1])
    bmesh.ops.recalc_face_normals(bm_df, faces=bm_df.faces)
    m_df = bpy.data.meshes.new("RearDiffuser")
    bm_df.to_mesh(m_df)
    bm_df.free()
    diff = bpy.data.objects.new("RearDiffuser", m_df)
    bpy.context.scene.collection.objects.link(diff)
    ensure_material_slots(diff, [mats["trim"]])
    set_smooth_shading(diff)
    objs.append(diff)

    for fx in [-0.22, 0.0, 0.22]:
        bpy.ops.mesh.primitive_cube_add(size=1.0, location=(fx, 2.125, 0.215))
        fin = bpy.context.active_object
        fin.name = f"DiffuserFin_{fx:.2f}"
        fin.scale = (0.016, 0.045, 0.068)
        finalize_mesh_transforms(fin)
        ensure_material_slots(fin, [mats["trim"]])
        objs.append(fin)

    for side, sx in [("L", 0.39), ("R", -0.39)]:
        bpy.ops.mesh.primitive_cylinder_add(
            vertices=18,
            radius=0.040,
            depth=0.10,
            location=(sx, 2.115, 0.215),
            rotation=(math.radians(90.0), 0.0, 0.0),
        )
        tip = bpy.context.active_object
        tip.name = f"ExhaustTip_{side}"
        finalize_mesh_transforms(tip)
        ensure_material_slots(tip, [mats["chrome"]])
        set_smooth_shading(tip)
        objs.append(tip)

        bpy.ops.mesh.primitive_cylinder_add(
            vertices=14,
            radius=0.030,
            depth=0.02,
            location=(sx, 2.158, 0.215),
            rotation=(math.radians(90.0), 0.0, 0.0),
        )
        bore = bpy.context.active_object
        bore.name = f"ExhaustBore_{side}"
        finalize_mesh_transforms(bore)
        ensure_material_slots(bore, [mats["trim"]])
        objs.append(bore)

    return objs


# ---------------------------------------------------------------------------
# Cabin Interior, Steering Wheel & Seated Low-Poly Driver
# ---------------------------------------------------------------------------
def build_cabin_interior(mats):
    """Build low-poly cockpit interior: floor tub, center console, dashboard, gauges,
    2 bucket seats, headliner, and French Vanilla coffee cup."""
    objs = []

    # 1) Cabin floor + raised transmission tunnel + rear parcel shelf + dark headliner
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=(0.0, 0.08, 0.225))
    floor = bpy.context.active_object
    floor.name = "CabinFloor"
    floor.scale = (1.42, 1.24, 0.025)
    finalize_mesh_transforms(floor)
    ensure_material_slots(floor, [mats["interior_dark"]])
    objs.append(floor)

    bpy.ops.mesh.primitive_cube_add(size=1.0, location=(0.0, 0.06, 0.310))
    tunnel = bpy.context.active_object
    tunnel.name = "CenterConsole"
    tunnel.scale = (0.24, 1.18, 0.165)
    finalize_mesh_transforms(tunnel)
    bev = tunnel.modifiers.new("Bevel", "BEVEL")
    bev.width = 0.025
    bev.segments = 2
    bpy.context.view_layer.objects.active = tunnel
    bpy.ops.object.modifier_apply(modifier=bev.name)
    ensure_material_slots(tunnel, [mats["interior_dark"]])
    set_smooth_shading(tunnel)
    objs.append(tunnel)

    bpy.ops.mesh.primitive_cube_add(size=1.0, location=(0.0, 0.92, 0.720))
    shelf = bpy.context.active_object
    shelf.name = "RearShelf"
    shelf.scale = (1.36, 0.44, 0.060)
    finalize_mesh_transforms(shelf)
    ensure_material_slots(shelf, [mats["interior_dark"]])
    objs.append(shelf)

    # Roof headliner shell tucked strictly inside roof skin
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=(0.0, 0.34, 1.205))
    liner = bpy.context.active_object
    liner.name = "RoofHeadliner"
    liner.scale = (0.80, 0.50, 0.020)
    finalize_mesh_transforms(liner)
    ensure_material_slots(liner, [mats["interior_dark"]])
    objs.append(liner)

    # 2) 2000s Dashboard + Driver Gauge Binnacle + Glowing Gauges + Center Radio & Shifter
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=(0.0, -0.40, 0.650))
    dash = bpy.context.active_object
    dash.name = "Dashboard"
    dash.scale = (1.40, 0.28, 0.230)
    finalize_mesh_transforms(dash)
    bev = dash.modifiers.new("Bevel", "BEVEL")
    bev.width = 0.035
    bev.segments = 2
    bpy.context.view_layer.objects.active = dash
    bpy.ops.object.modifier_apply(modifier=bev.name)
    ensure_material_slots(dash, [mats["interior_dark"]])
    set_smooth_shading(dash)
    objs.append(dash)

    bpy.ops.mesh.primitive_cylinder_add(
        vertices=16,
        radius=0.14,
        depth=0.22,
        location=(0.36, -0.36, 0.745),
        rotation=(math.radians(90.0), 0.0, 0.0),
    )
    hood = bpy.context.active_object
    hood.name = "GaugeHood"
    hood.scale = (1.25, 0.62, 1.0)
    finalize_mesh_transforms(hood)
    ensure_material_slots(hood, [mats["interior_dark"]])
    set_smooth_shading(hood)
    objs.append(hood)

    bpy.ops.mesh.primitive_cube_add(size=1.0, location=(0.36, -0.255, 0.735))
    cluster = bpy.context.active_object
    cluster.name = "GaugeCluster"
    cluster.scale = (0.24, 0.015, 0.075)
    finalize_mesh_transforms(cluster)
    ensure_material_slots(cluster, [mats["dash_accent"]])
    objs.append(cluster)

    bpy.ops.mesh.primitive_cube_add(size=1.0, location=(0.0, -0.255, 0.625))
    radio = bpy.context.active_object
    radio.name = "RadioDeck"
    radio.scale = (0.18, 0.02, 0.09)
    finalize_mesh_transforms(radio)
    ensure_material_slots(radio, [mats["dash_accent"]])
    objs.append(radio)

    # Shifter stalk & knob
    bpy.ops.mesh.primitive_cylinder_add(
        vertices=10, radius=0.012, depth=0.14, location=(0.0, -0.10, 0.45),
        rotation=(math.radians(-12.0), 0.0, 0.0),
    )
    stalk = bpy.context.active_object
    stalk.name = "GearShifter"
    finalize_mesh_transforms(stalk)
    ensure_material_slots(stalk, [mats["chrome"]])
    objs.append(stalk)

    bpy.ops.mesh.primitive_uv_sphere_add(
        segments=12, ring_count=8, radius=0.024, location=(0.0, -0.085, 0.52)
    )
    knob = bpy.context.active_object
    knob.name = "GearKnob"
    finalize_mesh_transforms(knob)
    ensure_material_slots(knob, [mats["gloss_black"]])
    set_smooth_shading(knob)
    objs.append(knob)

    # Cozy French Vanilla coffee cup sitting in console cup holder
    bpy.ops.mesh.primitive_cone_add(
        vertices=14,
        radius1=0.032,
        radius2=0.040,
        depth=0.115,
        location=(CUP_POS.x, CUP_POS.y, CUP_POS.z + 0.058),
    )
    cup = bpy.context.active_object
    cup.name = "FrenchVanillaCup"
    finalize_mesh_transforms(cup)
    ensure_material_slots(cup, [mats["cup_white"]])
    set_smooth_shading(cup)
    objs.append(cup)

    bpy.ops.mesh.primitive_cylinder_add(
        vertices=14,
        radius=0.042,
        depth=0.016,
        location=(CUP_POS.x, CUP_POS.y, CUP_POS.z + 0.118),
    )
    lid = bpy.context.active_object
    lid.name = "FrenchVanillaLid"
    finalize_mesh_transforms(lid)
    ensure_material_slots(lid, [mats["trim"]])
    set_smooth_shading(lid)
    objs.append(lid)

    # 3) Driver & Passenger Sport Bucket Seats
    for side, sx in [("Driver", 0.36), ("Passenger", -0.36)]:
        bpy.ops.mesh.primitive_cube_add(size=1.0, location=(sx, 0.12, 0.305))
        base = bpy.context.active_object
        base.name = f"SeatBase_{side}"
        base.scale = (0.44, 0.46, 0.11)
        finalize_mesh_transforms(base)
        bev = base.modifiers.new("Bevel", "BEVEL")
        bev.width = 0.028
        bev.segments = 2
        bpy.context.view_layer.objects.active = base
        bpy.ops.object.modifier_apply(modifier=bev.name)
        ensure_material_slots(base, [mats["seat_fabric"]])
        set_smooth_shading(base)
        objs.append(base)

        bpy.ops.mesh.primitive_cube_add(size=1.0, location=(sx, 0.36, 0.590))
        back = bpy.context.active_object
        back.name = f"SeatBack_{side}"
        back.scale = (0.43, 0.11, 0.54)
        back.rotation_euler = (math.radians(15.0), 0.0, 0.0)
        finalize_mesh_transforms(back)
        bev = back.modifiers.new("Bevel", "BEVEL")
        bev.width = 0.028
        bev.segments = 2
        bpy.context.view_layer.objects.active = back
        bpy.ops.object.modifier_apply(modifier=bev.name)
        ensure_material_slots(back, [mats["seat_fabric"]])
        set_smooth_shading(back)
        objs.append(back)

        bpy.ops.mesh.primitive_cube_add(size=1.0, location=(sx, 0.445, 0.925))
        hr = bpy.context.active_object
        hr.name = f"SeatHeadrest_{side}"
        hr.scale = (0.20, 0.085, 0.16)
        hr.rotation_euler = (math.radians(10.0), 0.0, 0.0)
        finalize_mesh_transforms(hr)
        bev = hr.modifiers.new("Bevel", "BEVEL")
        bev.width = 0.020
        bev.segments = 2
        bpy.context.view_layer.objects.active = hr
        bpy.ops.object.modifier_apply(modifier=bev.name)
        ensure_material_slots(hr, [mats["seat_fabric"]])
        set_smooth_shading(hr)
        objs.append(hr)

    interior = join_objects(objs, "CabinInterior")
    set_smooth_shading(interior)
    return interior


def build_steering_wheel(mats):
    """Build sporty 3-spoke steering wheel centered at STEER_HUB_POS so Godot can spin it."""
    parts = []
    tilt_euler = Euler((math.radians(68.0), 0.0, 0.0), "XYZ")

    bpy.ops.mesh.primitive_torus_add(
        major_segments=24,
        minor_segments=10,
        major_radius=0.155,
        minor_radius=0.017,
        location=(0.0, 0.0, 0.0),
    )
    rim = bpy.context.active_object
    rim.name = "SteerRim"
    ensure_material_slots(rim, [mats["trim"]])
    set_smooth_shading(rim)
    parts.append(rim)

    bpy.ops.mesh.primitive_cylinder_add(
        vertices=16, radius=0.048, depth=0.040, location=(0.0, 0.0, -0.012)
    )
    hub = bpy.context.active_object
    hub.name = "SteerHub"
    ensure_material_slots(hub, [mats["interior_dark"]])
    set_smooth_shading(hub)
    parts.append(hub)

    for ang_deg in (0.0, 180.0, 270.0):
        a = math.radians(ang_deg)
        bpy.ops.mesh.primitive_cube_add(
            size=1.0,
            location=(math.cos(a) * 0.082, math.sin(a) * 0.082, -0.005),
            rotation=(0.0, 0.0, a),
        )
        sp = bpy.context.active_object
        sp.name = f"SteerSpoke_{ang_deg}"
        sp.scale = (0.12, 0.026, 0.012)
        finalize_mesh_transforms(sp)
        ensure_material_slots(sp, [mats["alloy"]])
        parts.append(sp)

    wheel = join_objects(parts, "SteeringWheel")
    wheel.rotation_euler = tilt_euler
    wheel.location = STEER_HUB_POS
    set_smooth_shading(wheel)
    return wheel


def build_driver_avatar(mats):
    """Build clean low-poly seated driver visible through glass and open doors."""
    parts = []
    dx = 0.360

    def add_limb(name, p0, p1, r, mat):
        v0, v1 = Vector(p0), Vector(p1)
        mid = (v0 + v1) * 0.5
        vec = v1 - v0
        bpy.ops.mesh.primitive_cylinder_add(
            vertices=12, radius=r, depth=vec.length, location=mid
        )
        limb = bpy.context.active_object
        limb.name = name
        limb.rotation_euler = vec.normalized().to_track_quat("Z", "Y").to_euler()
        finalize_mesh_transforms(limb)
        ensure_material_slots(limb, [mat])
        set_smooth_shading(limb)
        parts.append(limb)

    # Torso + shoulders in cozy coastal jacket
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=(dx, 0.225, 0.625))
    torso = bpy.context.active_object
    torso.name = "DriverTorso"
    torso.scale = (0.34, 0.19, 0.40)
    torso.rotation_euler = (math.radians(14.0), 0.0, 0.0)
    finalize_mesh_transforms(torso)
    bev = torso.modifiers.new("Bevel", "BEVEL")
    bev.width = 0.045
    bev.segments = 2
    bpy.context.view_layer.objects.active = torso
    bpy.ops.object.modifier_apply(modifier=bev.name)
    ensure_material_slots(torso, [mats["driver_jacket"]])
    set_smooth_shading(torso)
    parts.append(torso)

    # Neck & head (comfortably below 1.28 m roof)
    add_limb("DriverNeck", (dx, 0.255, 0.815), (dx, 0.240, 0.925), 0.052, mats["driver_skin"])

    bpy.ops.mesh.primitive_uv_sphere_add(
        segments=16, ring_count=12, radius=0.098, location=(dx, 0.232, 0.995)
    )
    head = bpy.context.active_object
    head.name = "DriverHead"
    head.scale = (0.86, 0.96, 1.08)
    finalize_mesh_transforms(head)
    ensure_material_slots(head, [mats["driver_skin"]])
    set_smooth_shading(head)
    parts.append(head)

    bpy.ops.mesh.primitive_uv_sphere_add(
        segments=14, ring_count=10, radius=0.104, location=(dx, 0.244, 1.022)
    )
    hair = bpy.context.active_object
    hair.name = "DriverHair"
    hair.scale = (0.88, 1.00, 0.92)
    finalize_mesh_transforms(hair)
    ensure_material_slots(hair, [mats["driver_hair"]])
    set_smooth_shading(hair)
    parts.append(hair)

    # Legs (thighs on cushion, shins toward pedals)
    for side, sgn in [("L", 1.0), ("R", -1.0)]:
        hip = (dx + sgn * 0.095, 0.145, 0.415)
        knee = (dx + sgn * 0.105, -0.155, 0.410)
        foot = (dx + sgn * 0.095, -0.410, 0.245)
        add_limb(f"Thigh_{side}", hip, knee, 0.068, mats["interior_dark"])
        add_limb(f"Shin_{side}", knee, foot, 0.052, mats["interior_dark"])

    # Arms reaching cleanly to 9-and-3 positions on the steering wheel rim
    for side, sgn in [("L", 1.0), ("R", -1.0)]:
        sh = (dx + sgn * 0.175, 0.245, 0.770)
        elb = (dx + sgn * 0.205, 0.015, 0.625)
        hand = (dx + sgn * 0.148, -0.200, 0.715)
        add_limb(f"UpperArm_{side}", sh, elb, 0.052, mats["driver_jacket"])
        add_limb(f"Forearm_{side}", elb, hand, 0.042, mats["driver_jacket"])

        bpy.ops.mesh.primitive_uv_sphere_add(
            segments=10, ring_count=8, radius=0.032, location=hand
        )
        palm = bpy.context.active_object
        palm.name = f"Hand_{side}"
        finalize_mesh_transforms(palm)
        ensure_material_slots(palm, [mats["driver_skin"]])
        set_smooth_shading(palm)
        parts.append(palm)

    driver = join_objects(parts, "DriverAvatar")
    set_smooth_shading(driver)
    return driver


# ---------------------------------------------------------------------------
# 5-Spoke Alloy Wheel + Rounded Rubber Tire (separate child for VehicleWheel3D)
# ---------------------------------------------------------------------------
def build_wheel(name, loc, is_left, mats):
    """Build wheel centered at local (0,0,0), lowest point at local z = -TIRE_RADIUS."""
    sign = 1.0 if is_left else -1.0

    bm = bmesh.new()
    n_seg = 28

    hw = TIRE_WIDTH * 0.5
    r_rim = 0.224
    r_bead = 0.214
    tire_prof = [
        (sign * (hw - 0.024), r_bead),
        (sign * (hw - 0.015), r_rim),
        (sign * (hw + 0.005), 0.262),
        (sign * (hw + 0.006), 0.292),
        (sign * (hw - 0.006), 0.317),
        (sign * (hw - 0.024), 0.328),
        (sign * 0.0, TIRE_RADIUS),
        (-sign * (hw - 0.024), 0.328),
        (-sign * (hw - 0.006), 0.317),
        (-sign * (hw + 0.006), 0.292),
        (-sign * (hw + 0.005), 0.262),
        (-sign * (hw - 0.015), r_rim),
        (-sign * (hw - 0.024), r_bead),
    ]

    tire_rings = []
    for i in range(n_seg):
        a = 2.0 * math.pi * i / n_seg
        ca, sa = math.cos(a), math.sin(a)
        tire_rings.append(
            [bm.verts.new(Vector((px, ca * pr, sa * pr))) for (px, pr) in tire_prof]
        )

    face_mat_idx = {}
    for i in range(n_seg):
        inext = (i + 1) % n_seg
        r0, r1 = tire_rings[i], tire_rings[inext]
        for k in range(len(tire_prof) - 1):
            f = bm.faces.new((r0[k], r1[k], r1[k + 1], r0[k + 1]))
            face_mat_idx[f] = 0

    rim_prof = [
        (sign * (hw - 0.015), r_rim + 0.005),
        (sign * (hw - 0.012), r_rim - 0.014),
        (sign * (hw - 0.028), r_rim - 0.022),
        (sign * (hw - 0.070), r_rim - 0.032),
        (-sign * (hw - 0.018), r_rim - 0.032),
        (-sign * (hw - 0.015), r_rim + 0.003),
    ]
    rim_rings = []
    for i in range(n_seg):
        a = 2.0 * math.pi * i / n_seg
        ca, sa = math.cos(a), math.sin(a)
        rim_rings.append(
            [bm.verts.new(Vector((px, ca * pr, sa * pr))) for (px, pr) in rim_prof]
        )
    for i in range(n_seg):
        inext = (i + 1) % n_seg
        r0, r1 = rim_rings[i], rim_rings[inext]
        for k in range(len(rim_prof) - 1):
            f = bm.faces.new((r0[k], r1[k], r1[k + 1], r0[k + 1]))
            face_mat_idx[f] = 1

    hub_prof = [
        (sign * 0.056, 0.004),
        (sign * 0.078, 0.004),
        (sign * 0.078, 0.030),
        (sign * 0.066, 0.068),
        (sign * 0.042, 0.072),
        (sign * 0.010, 0.055),
        (-sign * 0.040, 0.055),
        (-sign * 0.040, 0.004),
    ]
    hub_rings = []
    for i in range(20):
        a = 2.0 * math.pi * i / 20
        ca, sa = math.cos(a), math.sin(a)
        hub_rings.append(
            [bm.verts.new(Vector((px, ca * pr, sa * pr))) for (px, pr) in hub_prof]
        )
    for i in range(20):
        inext = (i + 1) % 20
        r0, r1 = hub_rings[i], hub_rings[inext]
        for k in range(len(hub_prof) - 1):
            f = bm.faces.new((r0[k], r1[k], r1[k + 1], r0[k + 1]))
            face_mat_idx[f] = 1
    v_cap_out = bm.verts.new(Vector((sign * 0.079, 0.0, 0.0)))
    v_cap_in = bm.verts.new(Vector((-sign * 0.040, 0.0, 0.0)))
    for i in range(20):
        inext = (i + 1) % 20
        f_o = bm.faces.new((v_cap_out, hub_rings[i][0], hub_rings[inext][0]))
        f_i = bm.faces.new((v_cap_in, hub_rings[inext][-1], hub_rings[i][-1]))
        face_mat_idx[f_o] = 1
        face_mat_idx[f_i] = 1

    for sp_i in range(5):
        a_sp = 2.0 * math.pi * sp_i / 5.0
        ca, sa = math.cos(a_sp), math.sin(a_sp)
        ty, tz = -sa, ca
        sp_stations = [
            (0.058, 0.025, sign * 0.068, sign * 0.046),
            (0.115, 0.022, sign * 0.080, sign * 0.056),
            (0.170, 0.019, sign * 0.092, sign * 0.066),
            (0.208, 0.022, sign * 0.096, sign * 0.070),
        ]
        sp_rings = []
        for r_st, half_t, x_o, x_i in sp_stations:
            cy, cz = ca * r_st, sa * r_st
            pts = [
                Vector((x_o, cy - ty * half_t * 0.85, cz - tz * half_t * 0.85)),
                Vector((x_o, cy + ty * half_t * 0.85, cz + tz * half_t * 0.85)),
                Vector((x_i, cy + ty * half_t * 1.05, cz + tz * half_t * 1.05)),
                Vector((x_i, cy - ty * half_t * 1.05, cz - tz * half_t * 1.05)),
            ]
            sp_rings.append([bm.verts.new(p) for p in pts])
        for k in range(len(sp_rings) - 1):
            r0, r1 = sp_rings[k], sp_rings[k + 1]
            for j in range(4):
                jn = (j + 1) % 4
                f = bm.faces.new((r0[j], r0[jn], r1[jn], r1[j]))
                face_mat_idx[f] = 1
        f_end0 = bm.faces.new(sp_rings[0][::-1])
        f_end1 = bm.faces.new(sp_rings[-1])
        face_mat_idx[f_end0] = 1
        face_mat_idx[f_end1] = 1

    for lg_i in range(5):
        a_lg = 2.0 * math.pi * lg_i / 5.0 + math.pi / 5.0
        ly, lz = math.cos(a_lg) * 0.046, math.sin(a_lg) * 0.046
        ret = bmesh.ops.create_icosphere(
            bm,
            subdivisions=1,
            radius=0.0085,
            matrix=Matrix.Translation((sign * 0.070, ly, lz)),
        )
        for v in ret["verts"]:
            for f in v.link_faces:
                face_mat_idx[f] = 3

    disc_prof = [
        (sign * 0.025, 0.068),
        (sign * 0.025, 0.165),
        (-sign * 0.002, 0.165),
        (-sign * 0.002, 0.068),
    ]
    disc_rings = []
    for i in range(20):
        a = 2.0 * math.pi * i / 20
        ca, sa = math.cos(a), math.sin(a)
        disc_rings.append(
            [bm.verts.new(Vector((px, ca * pr, sa * pr))) for (px, pr) in disc_prof]
        )
    for i in range(20):
        inext = (i + 1) % 20
        r0, r1 = disc_rings[i], disc_rings[inext]
        for k in range(len(disc_prof)):
            kn = (k + 1) % len(disc_prof)
            f = bm.faces.new((r0[k], r1[k], r1[kn], r0[kn]))
            face_mat_idx[f] = 2

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.faces.ensure_lookup_table()
    idx_map = {f.index: m for f, m in face_mat_idx.items() if f.is_valid}

    mesh = bpy.data.meshes.new(name)
    bm.to_mesh(mesh)
    bm.free()

    wheel = bpy.data.objects.new(name, mesh)
    bpy.context.scene.collection.objects.link(wheel)
    wheel.location = loc
    ensure_material_slots(
        wheel, [mats["rubber"], mats["alloy"], mats["brake"], mats["chrome"]]
    )
    for idx, poly in enumerate(wheel.data.polygons):
        poly.material_index = idx_map.get(idx, 0)
    set_smooth_shading(wheel)
    return wheel


# ---------------------------------------------------------------------------
# Named Interaction & Attachment Data Points
# ---------------------------------------------------------------------------
def add_anchor_empty(name, loc, parent, display_type="PLAIN_AXES", display_size=0.14):
    emp = bpy.data.objects.new(name, None)
    emp.empty_display_type = display_type
    emp.empty_display_size = display_size
    emp.location = Vector(loc)
    bpy.context.scene.collection.objects.link(emp)
    emp.parent = parent
    return emp


# ---------------------------------------------------------------------------
# Assemble full vehicle hierarchy
# ---------------------------------------------------------------------------
def build_car():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    mats = create_materials()

    root = bpy.data.objects.new("Car2000s", None)
    root.empty_display_type = "PLAIN_AXES"
    root.empty_display_size = 0.5
    bpy.context.scene.collection.objects.link(root)

    # Lower body + door skins
    lower_body, door_skins = build_lower_body_and_doors(mats)
    body_parts = [lower_body]
    body_parts.append(build_greenhouse(mats))
    body_parts.extend(build_arch_liners_and_lips(mats))
    body_parts.extend(build_front_details(mats))
    body_parts.extend(build_side_and_rear_details(mats))

    car_body = join_objects(body_parts, "CarBody")
    car_body.parent = root

    # Interior, SteeringWheel & toggleable DriverAvatar
    interior = build_cabin_interior(mats)
    interior.parent = root

    steering_wheel = build_steering_wheel(mats)
    steering_wheel.parent = root

    driver = build_driver_avatar(mats)
    driver.parent = root

    # Articulated Doors on Hinge Pivots
    hinge_l = add_anchor_empty("DoorHinge_L", HINGE_POS_L, root, "ARROWS", 0.16)
    door_l = build_door_assembly("L", 1.0, door_skins["L"], HINGE_POS_L, mats)
    door_l.parent = hinge_l

    hinge_r = add_anchor_empty("DoorHinge_R", HINGE_POS_R, root, "ARROWS", 0.16)
    door_r = build_door_assembly("R", -1.0, door_skins["R"], HINGE_POS_R, mats)
    door_r.parent = hinge_r

    # Wheels (separate children for Godot VehicleWheel3D)
    wheel_specs = [
        ("WheelFL", (WHEEL_X, Y_FRONT_AXLE, TIRE_RADIUS), True),
        ("WheelFR", (-WHEEL_X, Y_FRONT_AXLE, TIRE_RADIUS), False),
        ("WheelRL", (WHEEL_X, Y_REAR_AXLE, TIRE_RADIUS), True),
        ("WheelRR", (-WHEEL_X, Y_REAR_AXLE, TIRE_RADIUS), False),
    ]
    wheels = []
    for w_name, w_loc, is_left in wheel_specs:
        w = build_wheel(w_name, w_loc, is_left, mats)
        w.parent = root
        wheels.append(w)

    # Interaction, Seat, Camera & Lamp Anchor Data Points
    anchor_specs = [
        ("Seat_Driver", (0.36, 0.14, 0.34), "CUBE"),
        ("Seat_Passenger", (-0.36, 0.14, 0.34), "CUBE"),
        ("ExitPoint_L", (1.45, 0.08, 0.00), "CIRCLE"),
        ("ExitPoint_R", (-1.45, 0.08, 0.00), "CIRCLE"),
        ("DoorInteract_L", (0.94, 0.28, 0.72), "SPHERE"),
        ("DoorInteract_R", (-0.94, 0.28, 0.72), "SPHERE"),
        ("Cam_Interior", (0.36, 0.08, 1.03), "SINGLE_ARROW"),
        ("CupHolder_Mount", (CUP_POS.x, CUP_POS.y, CUP_POS.z), "CUBE"),
        ("Headlight_L", (0.62, -1.98, 0.55), "SPHERE"),
        ("Headlight_R", (-0.62, -1.98, 0.55), "SPHERE"),
        ("Taillight_L", (0.58, 2.12, 0.72), "SPHERE"),
        ("Taillight_R", (-0.58, 2.12, 0.72), "SPHERE"),
    ]
    for a_name, a_loc, a_disp in anchor_specs:
        add_anchor_empty(a_name, a_loc, root, a_disp, 0.12)

    for obj in root.children_recursive:
        if obj.type == "MESH":
            clean_mesh(obj)

    return root, car_body, hinge_l, hinge_r, wheels


# ---------------------------------------------------------------------------
# Stats & Verification
# ---------------------------------------------------------------------------
def compute_mesh_stats(root):
    depsgraph = bpy.context.evaluated_depsgraph_get()
    total_tris = 0
    min_pt = Vector((1e9, 1e9, 1e9))
    max_pt = Vector((-1e9, -1e9, -1e9))

    for obj in [root] + list(root.children_recursive):
        if obj.type != "MESH":
            continue
        ev = obj.evaluated_get(depsgraph)
        m = ev.to_mesh()
        m.calc_loop_triangles()
        tris = len(m.loop_triangles)
        total_tris += tris
        for v in m.vertices:
            wp = obj.matrix_world @ v.co
            min_pt.x = min(min_pt.x, wp.x)
            min_pt.y = min(min_pt.y, wp.y)
            min_pt.z = min(min_pt.z, wp.z)
            max_pt.x = max(max_pt.x, wp.x)
            max_pt.y = max(max_pt.y, wp.y)
            max_pt.z = max(max_pt.z, wp.z)
        print(f"  Mesh {obj.name}: {len(m.vertices)} verts, {tris} tris")
        ev.to_mesh_clear()

    dims = max_pt - min_pt
    print(f"Total triangles: {total_tris}")
    print(
        f"Bounding box min=({min_pt.x:.4f}, {min_pt.y:.4f}, {min_pt.z:.4f}), "
        f"max=({max_pt.x:.4f}, {max_pt.y:.4f}, {max_pt.z:.4f})"
    )
    print(
        f"Dimensions (W x L x H): {dims.x:.4f} m x {dims.y:.4f} m x {dims.z:.4f} m"
    )
    return total_tris, min_pt, max_pt, dims


def export_car_glb(root, glb_path):
    os.makedirs(os.path.dirname(glb_path), exist_ok=True)
    bpy.ops.object.select_all(action="DESELECT")
    root.select_set(True)
    for child in root.children_recursive:
        child.select_set(True)

    bpy.ops.export_scene.gltf(
        filepath=glb_path,
        export_format="GLB",
        use_selection=True,
        export_yup=True,
        export_apply=True,
        export_materials="EXPORT",
    )

    with open(glb_path, "rb") as f:
        data = f.read()
    chunk_len, _ = struct.unpack("<II", data[12:20])
    gltf = json.loads(data[20 : 20 + chunk_len].decode("utf-8"))
    print("GLB nodes exported:")
    for n in gltf.get("nodes", []):
        print(f"  {n.get('name')}: translation={n.get('translation')} children={n.get('children')}")


# ---------------------------------------------------------------------------
# Studio Lighting & Multi-angle Verification Renders
# ---------------------------------------------------------------------------
def setup_studio_and_render(render_dir, hinge_l, samples=20):
    os.makedirs(render_dir, exist_ok=True)
    scene = bpy.context.scene
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.samples = samples
    scene.cycles.use_denoising = True
    scene.render.resolution_x = 800
    scene.render.resolution_y = 500
    scene.render.image_settings.file_format = "PNG"

    try:
        scene.view_settings.view_transform = "Filmic"
        scene.view_settings.look = "Medium High Contrast"
    except Exception:
        pass

    world = bpy.data.worlds.new("StudioWorld")
    scene.world = world
    world.use_nodes = True
    bg = world.node_tree.nodes["Background"]
    bg.inputs["Color"].default_value = (0.14, 0.17, 0.22, 1.0)
    bg.inputs["Strength"].default_value = 0.85

    bpy.ops.mesh.primitive_plane_add(size=28.0, location=(0.0, 0.0, 0.0))
    floor = bpy.context.active_object
    floor.name = "_StudioFloor"
    floor_mat = make_material(
        "_StudioFloorMat", base_color=(0.09, 0.095, 0.105), roughness=0.72, specular=0.3
    )
    ensure_material_slots(floor, [floor_mat])

    def add_area_light(name, loc, target, energy, size, color=(1.0, 0.98, 0.95)):
        ld = bpy.data.lights.new(name, "AREA")
        ld.energy = energy
        ld.size = size
        ld.color = color
        lo = bpy.data.objects.new(name, ld)
        scene.collection.objects.link(lo)
        lo.location = Vector(loc)
        direction = Vector(target) - lo.location
        lo.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()
        return lo

    key_l = add_area_light("KeyLight", (-5.4, -5.0, 3.8), (0.0, 0.0, 0.55), 1000.0, 4.2, (1.0, 0.94, 0.88))
    key_l.visible_glossy = False
    fill_l = add_area_light("FillLight", (5.5, -3.5, 2.8), (0.0, 0.0, 0.55), 520.0, 5.0, (0.78, 0.88, 1.0))
    fill_l.visible_glossy = False
    rim_l = add_area_light("RimLight", (3.6, 5.2, 3.4), (0.0, 0.0, 0.65), 780.0, 4.8, (1.0, 0.92, 0.84))
    rim_l.visible_glossy = False
    spec_l = add_area_light("RimSpecSmall", (-4.2, -5.5, 6.2), (0.0, 0.0, 0.65), 140.0, 0.8, (1.0, 0.96, 0.92))
    spec_l.visible_glossy = True
    top_soft = add_area_light("TopSoftbox", (0.0, 0.0, 9.0), (0.0, 0.0, 0.60), 95.0, 8.0, (0.90, 0.94, 1.0))
    top_soft.visible_glossy = False
    # Subtle cabin interior fill so driver & dash read crisply through tinted glass
    add_area_light("CabinGlow", (0.32, 0.0, 1.15), (0.32, 0.0, 0.40), 14.0, 0.45, (1.0, 0.92, 0.82))

    cam_data = bpy.data.cameras.new("_VerifyCam")
    cam_data.lens = 50.0
    cam = bpy.data.objects.new("_VerifyCam", cam_data)
    scene.collection.objects.link(cam)
    scene.camera = cam

    views = [
        ("coupe_front34.png", (-3.55, -4.35, 1.42), (0.0, -0.18, 0.58), 0.0),
        ("coupe_side.png", (-7.15, 0.00, 0.88), (0.0, 0.00, 0.56), 0.0),
        ("coupe_rear34.png", (3.55, 4.35, 1.44), (0.0, 0.18, 0.58), 0.0),
        ("coupe_door_open.png", (3.35, -2.55, 1.48), (0.28, -0.05, 0.66), -55.0),
    ]

    for filename, cam_loc, target, door_deg in views:
        hinge_l.rotation_euler.z = math.radians(door_deg)
        cam.location = Vector(cam_loc)
        direction = Vector(target) - cam.location
        cam.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()
        out_path = os.path.join(render_dir, filename)
        scene.render.filepath = out_path
        bpy.ops.render.render(write_still=True)
        print(f"Rendered: {out_path}")

    hinge_l.rotation_euler.z = 0.0


def main():
    args = parse_args()
    root, car_body, hinge_l, hinge_r, wheels = build_car()
    compute_mesh_stats(root)

    os.makedirs(os.path.dirname(args.blend), exist_ok=True)
    bpy.ops.wm.save_as_mainfile(filepath=args.blend)
    print(f"Saved blend: {args.blend}")

    export_car_glb(root, args.glb)
    print(f"Exported glb: {args.glb}")

    if not args.skip_renders:
        setup_studio_and_render(args.render_dir, hinge_l, samples=args.samples)


if __name__ == "__main__":
    main()
