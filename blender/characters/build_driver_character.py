"""
Procedural Blender 3.6 script: Skinned, Seamless Stylized Protagonist (DriverCharacter)
  - Continuous single-piece jacket (shoulders/chest/collar/sleeves/cuffs) -> zero ball-joint seams!
  - Continuous single-piece slim denim trousers (hips/thighs/knees/shins/hem) -> zero knee cuts!
  - Full sculpted head, jawline, full back-covering swept hair, angular wayfarer sunglasses,
    and detailed multi-layer sneakers resting cleanly on Y = 0.0.
  - Rigged & vertex-weighted to a clean 11-bone Armature (exported to Godot Skeleton3D!):
      Hips -> Spine -> NeckHead / ShoulderL -> ForearmL / ShoulderR -> ForearmR
           -> ThighL -> ShinL / ThighR -> ShinR

Coordinates:
  - Blender: +X Left, -Y Forward, +Z Up
  - Godot glTF (`export_yup=True`, `export_skins=True`): +X Left, +Z Forward, +Y Up
"""

import math
import os

import bmesh
import bpy
from mathutils import Euler, Matrix, Vector

ROOT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
OUT_GLB = os.path.join(ROOT_DIR, "godot_project", "assets", "models", "driver_character.glb")
PREVIEW_PNG = os.path.join(os.environ.get("TMPDIR", "/tmp"), "midnight_relay_renders", "driver_preview.png")


def clear_scene():
    bpy.ops.wm.read_factory_settings(use_empty=True)


def g2b(x_g, y_g, z_g):
    """Godot (x_left, y_up, z_fwd) -> Blender (x, -z_fwd, y_up)."""
    return (x_g, -z_g, y_g)


def make_mat(name, col, roughness=0.65, metallic=0.05):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    bsdf = m.node_tree.nodes.get("Principled BSDF")
    if bsdf:
        bsdf.inputs["Base Color"].default_value = (*col, 1.0)
        bsdf.inputs["Roughness"].default_value = roughness
        bsdf.inputs["Metallic"].default_value = metallic
    m.diffuse_color = (*col, 1.0)
    return m


def _loft_tube(bm, fm, stations, n_ring=14, p_super=2.2, cap_start=True, cap_end=True, axis="Y", mat_fn=None):
    """Loft closed elliptical cross-sections.
    Each station along Y: (y, cx, cz, rx, rz, fbias, mi).
    Each station along limb vector (center_vec, rx, rz, dir_hint): use _loft_limb instead.
    """
    rings = []
    ring_mats = []
    for y, cx, cz, rx, rz, fbias, mi in stations:
        ring = []
        for k in range(n_ring):
            th = 2.0 * math.pi * k / n_ring
            ct, st_sin = math.cos(th), math.sin(th)
            sx = math.copysign(abs(ct) ** (2.0 / p_super), ct)
            sz = math.copysign(abs(st_sin) ** (2.0 / p_super), st_sin)
            px = cx + rx * sx
            pz = cz + rz * sz + (fbias * max(0.0, sz))
            ring.append((bm.verts.new(g2b(px, y, pz)), th))
        rings.append(ring)
        ring_mats.append(mi)

    for i in range(len(rings) - 1):
        r0, r1 = rings[i], rings[i + 1]
        for k in range(n_ring):
            kn = (k + 1) % n_ring
            v00, th = r0[k]
            v01, _ = r0[kn]
            v11, _ = r1[kn]
            v10, _ = r1[k]
            f = bm.faces.new((v00, v01, v11, v10))
            f.smooth = True
            mi = mat_fn(i, th, ring_mats[i + 1]) if mat_fn else ring_mats[i + 1]
            fm.append((f, mi))

    for do_cap, end_ring, flip, mi_cap in (
        (cap_start, rings[0], True, ring_mats[0]),
        (cap_end, rings[-1], False, ring_mats[-1]),
    ):
        if not do_cap:
            continue
        c_pos = Vector((0.0, 0.0, 0.0))
        for v, _ in end_ring:
            c_pos += v.co
        c_pos /= float(n_ring)
        cv = bm.verts.new(c_pos)
        for k in range(n_ring):
            kn = (k + 1) % n_ring
            vs = (end_ring[kn][0], end_ring[k][0], cv) if flip else (end_ring[k][0], end_ring[kn][0], cv)
            f = bm.faces.new(vs)
            f.smooth = True
            fm.append((f, mi_cap))


def _loft_spine_path(bm, fm, path_pts, n_ring=12, cap_start=True, cap_end=True):
    """Continuous loft along an arbitrary 3D path of (Vector_godot, rx, rz, mi)."""
    rings = []
    mats_r = []
    for i, (pt, rx, rz, mi) in enumerate(path_pts):
        if i == 0:
            tan = (path_pts[1][0] - pt).normalized()
        elif i == len(path_pts) - 1:
            tan = (pt - path_pts[i - 1][0]).normalized()
        else:
            tan = (path_pts[i + 1][0] - path_pts[i - 1][0]).normalized()
        fwd_hint = Vector((0.0, 0.0, 1.0))
        side_x = tan.cross(fwd_hint)
        if side_x.length_squared < 1e-5:
            side_x = Vector((1.0, 0.0, 0.0))
        else:
            side_x.normalize()
        fwd_z = side_x.cross(tan).normalized()
        ring = []
        for k in range(n_ring):
            th = 2.0 * math.pi * k / n_ring
            offset_g = side_x * (math.cos(th) * rx) + fwd_z * (math.sin(th) * rz)
            ring.append(bm.verts.new(g2b(*(pt + offset_g))))
        rings.append(ring)
        mats_r.append(mi)

    for i in range(len(rings) - 1):
        r0, r1 = rings[i], rings[i + 1]
        mi = mats_r[i + 1]
        for k in range(n_ring):
            kn = (k + 1) % n_ring
            f = bm.faces.new((r0[k], r0[kn], r1[kn], r1[k]))
            f.smooth = True
            fm.append((f, mi))

    for do_cap, end_ring, flip, mi_cap in (
        (cap_start, rings[0], True, mats_r[0]),
        (cap_end, rings[-1], False, mats_r[-1]),
    ):
        if not do_cap:
            continue
        c_pos = sum((v.co for v in end_ring), Vector((0.0, 0.0, 0.0))) / float(n_ring)
        cv = bm.verts.new(c_pos)
        for k in range(n_ring):
            kn = (k + 1) % n_ring
            vs = (end_ring[kn], end_ring[k], cv) if flip else (end_ring[k], end_ring[kn], cv)
            f = bm.faces.new(vs)
            f.smooth = True
            fm.append((f, mi_cap))


def _add_chamfer_slab(bm, fm, mi, cx, cy, cz, sx, sy, sz, curve_z=0.0, rx_deg=0.0):
    """Crisp curved slab (used for angular wayfarer shades & collar)."""
    hx, hy, hz = sx * 0.5, sy * 0.5, sz * 0.5
    rad = math.radians(rx_deg)
    ca, sa = math.cos(rad), math.sin(rad)
    yz = [(-hy, -hz), (hy, -hz), (hy, hz), (-hy, hz)]
    rings = []
    segs = 4
    for s in range(segs + 1):
        t = -1.0 + 2.0 * s / segs
        lx = t * hx
        dz = curve_z * (t * t)
        ring = []
        for py, pz in yz:
            ry = py * ca - pz * sa
            rz = py * sa + pz * ca + dz
            ring.append(bm.verts.new(g2b(cx + lx, cy + ry, cz + rz)))
        rings.append(ring)
    for s in range(segs):
        r0, r1 = rings[s], rings[s + 1]
        for k in range(4):
            kn = (k + 1) % 4
            f = bm.faces.new((r0[k], r0[kn], r1[kn], r1[k]))
            f.smooth = True
            fm.append((f, mi))
    fm.append((bm.faces.new(tuple(rings[0][::-1])), mi))
    fm.append((bm.faces.new(tuple(rings[-1])), mi))


def _dist_seg(p: Vector, a: Vector, b: Vector) -> float:
    ab = b - a
    l2 = ab.length_squared()
    if l2 < 1e-8:
        return (p - a).length
    u = max(0.0, min(1.0, (p - a).dot(ab) / l2))
    return (p - (a + ab * u)).length


def main():
    clear_scene()

    mats = [
        make_mat("Mat_Jacket", (0.075, 0.095, 0.145), roughness=0.48, metallic=0.08),   # 0 Deep charcoal-navy bomber jacket
        make_mat("Mat_Stripe", (0.14, 0.68, 0.64), roughness=0.38, metallic=0.14),     # 1 Racing teal chest band & sneaker heel tab
        make_mat("Mat_Sole",   (0.90, 0.89, 0.85), roughness=0.70, metallic=0.0),      # 2 Cream sneaker sole & undershirt tee
        make_mat("Mat_Denim",  (0.13, 0.19, 0.30), roughness=0.78, metallic=0.03),     # 3 Rich indigo denim trousers
        make_mat("Mat_Shoe",   (0.84, 0.83, 0.80), roughness=0.52, metallic=0.05),     # 4 Low-top court sneakers
        make_mat("Mat_Skin",   (0.76, 0.56, 0.43), roughness=0.56, metallic=0.0),      # 5 Warm natural skin
        make_mat("Mat_Hair",   (0.06, 0.045, 0.038), roughness=0.74, metallic=0.04),   # 6 Dark espresso hair
        make_mat("Mat_Shades", (0.025, 0.03, 0.045), roughness=0.08, metallic=0.82),   # 7 Glossy dark wayfarer shades & zipper
        make_mat("Mat_Cuff",   (0.045, 0.055, 0.085), roughness=0.72, metallic=0.06),  # 8 Ribbed collar/cuffs/waistband
    ]

    # 1. Build Unified Continuous Character Mesh with Part-Tagged Vertex Ranges
    bm = bmesh.new()
    fm = []

    def mark_part(prev_count, part_tag, ranges):
        bm.verts.ensure_lookup_table()
        cur_count = len(bm.verts)
        ranges.append((prev_count, cur_count, part_tag))
        return cur_count

    part_ranges = []
    v_idx0 = 0

    # 1a. Seamless Pelvis -> Ribbed Waist -> Tapered Torso -> Jacket Collar -> Neck Base
    _loft_tube(bm, fm, [
        (0.76, 0.0, -0.002, 0.098, 0.068, 0.000, 3),  # clean crotch/seat blend inside thighs!
        (0.83, 0.0,  0.000, 0.156, 0.100, 0.008, 3),  # sculpted hip denim (smoothly meets thigh top!)
        (0.89, 0.0,  0.000, 0.164, 0.104, 0.010, 3),  # denim waistband
        (0.92, 0.0,  0.002, 0.170, 0.110, 0.012, 8),  # ribbed bomber jacket hem
        (1.02, 0.0,  0.004, 0.164, 0.110, 0.014, 0),  # athletic waist
        (1.15, 0.0,  0.006, 0.178, 0.118, 0.018, 0),  # ribcage
        (1.26, 0.0,  0.004, 0.192, 0.124, 0.020, 0),  # chest / lats
        (1.33, 0.0,  0.002, 0.194, 0.122, 0.016, 1),  # clean teal chest stripe
        (1.39, 0.0, -0.004, 0.170, 0.110, 0.010, 0),  # rounded trapezius slope (blends seamlessly into deltoids!)
        (1.44, 0.0, -0.008, 0.126, 0.094, 0.006, 0),  # upper shoulder slope
        (1.47, 0.0, -0.010, 0.092, 0.084, 0.004, 8),  # ribbed bomber stand-collar
        (1.49, 0.0, -0.010, 0.062, 0.062, 0.000, 5),  # neck seat
    ], n_ring=24, p_super=2.4)

    # Crisp Cream Undershirt Tee Collar Wedge & Short Upper-Chest Zipper Pull (never sinks into chest!)
    _add_chamfer_slab(bm, fm, 2, 0.0, 1.458, 0.072, 0.082, 0.052, 0.032, curve_z=-0.018, rx_deg=22.0)
    _add_chamfer_slab(bm, fm, 7, 0.0, 1.385, 0.132, 0.011, 0.145, 0.012, rx_deg=-18.0)

    # Tailored Head & Neck
    _loft_tube(bm, fm, [
        (1.47, 0.0, -0.010, 0.056, 0.058, 0.000, 5),  # lower neck
        (1.54, 0.0, -0.004, 0.050, 0.054, 0.004, 5),  # upper neck
        (1.57, 0.0,  0.016, 0.046, 0.062, 0.022, 5),  # crisp jawline & chin
        (1.61, 0.0,  0.002, 0.068, 0.082, 0.018, 5),  # cheeks / jaw
        (1.66, 0.0, -0.004, 0.076, 0.088, 0.014, 5),  # temple / brow (front face reaches z=+0.098)
        (1.71, 0.0, -0.008, 0.074, 0.090, 0.008, 5),  # forehead / cranium
        (1.75, 0.0, -0.008, 0.054, 0.074, 0.004, 5),  # crown cap under hair
    ], n_ring=24, p_super=2.2)

    # Sculpted Full Back-Covering Swept Hair Cap + Natural Low-Profile Quiff
    _loft_tube(bm, fm, [
        (1.57, 0.0, -0.058, 0.052, 0.050, -0.006, 6),  # nape taper
        (1.63, 0.0, -0.022, 0.075, 0.080, -0.008, 6),  # rear/side wrap behind ears
        (1.69, 0.0, -0.008, 0.083, 0.096,  0.006, 6),  # temple & back volume
        (1.73, 0.0, -0.002, 0.080, 0.098,  0.014, 6),  # brushed crown band
        (1.765,0.0,  0.008, 0.064, 0.086,  0.018, 6),  # subtle front quiff silhouette
        (1.785,0.0,  0.012, 0.036, 0.052,  0.010, 6),  # crown top
    ], n_ring=24, p_super=2.2)

    # Sculpted Nose Bridge + Proud Front Wayfarer Sunglasses (clearly proud of z=0.098 face!)
    _add_chamfer_slab(bm, fm, 5, 0.0, 1.634, 0.098, 0.018, 0.036, 0.022, rx_deg=14.0)  # nose ridge
    _add_chamfer_slab(bm, fm, 7, 0.0, 1.674, 0.104, 0.146, 0.010, 0.014, curve_z=-0.018)  # sleek brow bar
    _add_chamfer_slab(bm, fm, 7, 0.0, 1.662, 0.106, 0.022, 0.012, 0.014)  # nose bridge
    for sx in (-1.0, 1.0):
        # Distinct angular left/right tinted lenses proud of face + temple arms back to ears
        _add_chamfer_slab(bm, fm, 7, sx * 0.036, 1.656, 0.104, 0.054, 0.030, 0.012, curve_z=-0.010)
        _add_chamfer_slab(bm, fm, 5, sx * 0.075, 1.646, -0.004, 0.016, 0.038, 0.022)  # ears
        _add_chamfer_slab(bm, fm, 7, sx * 0.075, 1.668,  0.048, 0.008, 0.010, 0.096)  # temple arms

    v_idx0 = mark_part(v_idx0, "TORSO", part_ranges)

    # 1b. Continuous Jacket Sleeves + Forearms + Sculpted Hands (embedded cleanly inside chest shoulders!)
    for sx in (1.0, -1.0):
        arm_path = [
            (Vector((sx * 0.140, 1.36, -0.008)), 0.056, 0.060, 0),  # deep inside chest cavity -> zero gap!
            (Vector((sx * 0.200, 1.34, -0.006)), 0.066, 0.066, 0),  # smooth rounded deltoid cap
            (Vector((sx * 0.238, 1.24, -0.002)), 0.054, 0.056, 0),  # bicep
            (Vector((sx * 0.258, 1.13,  0.006)), 0.048, 0.050, 0),  # elbow (relaxed slight bend)
            (Vector((sx * 0.270, 1.02,  0.024)), 0.044, 0.046, 0),  # forearm sleeve
            (Vector((sx * 0.278, 0.94,  0.038)), 0.041, 0.043, 8),  # ribbed bomber cuff
            (Vector((sx * 0.278, 0.91,  0.044)), 0.025, 0.031, 5),  # wrist
            (Vector((sx * 0.274, 0.85,  0.052)), 0.018, 0.036, 5),  # palm
            (Vector((sx * 0.270, 0.79,  0.058)), 0.013, 0.026, 5),  # fingers
        ]
        _loft_spine_path(bm, fm, arm_path, n_ring=16, cap_start=True, cap_end=True)
        # Subtle sculpted thumb contour
        _add_chamfer_slab(bm, fm, 5, sx * 0.258, 0.855, 0.070, 0.017, 0.040, 0.020, rx_deg=20.0)
        v_idx0 = mark_part(v_idx0, "ARM_L" if sx > 0.0 else "ARM_R", part_ranges)

    # 1c. Continuous Indigo Trousers Legs + Multi-Tone Sneakers (thigh roots tucked INSIDE 0.174 pelvis!)
    for sx in (1.0, -1.0):
        leg_path = [
            (Vector((sx * 0.088, 0.90, 0.000)), 0.068, 0.082, 3),  # 0.088+0.068=0.156 < 0.174 -> completely hidden inside pelvis!
            (Vector((sx * 0.095, 0.77, 0.004)), 0.080, 0.088, 3),  # sculpted upper thigh
            (Vector((sx * 0.100, 0.62, 0.006)), 0.068, 0.072, 3),  # lower thigh
            (Vector((sx * 0.102, 0.47, 0.010)), 0.056, 0.060, 3),  # seamless knee joint
            (Vector((sx * 0.104, 0.31,-0.004)), 0.058, 0.064, 3),  # athletic calf swell
            (Vector((sx * 0.104, 0.13,-0.012)), 0.044, 0.048, 3),  # tapered ankle jeans hem
            (Vector((sx * 0.104, 0.08,-0.010)), 0.043, 0.048, 4),  # sneaker collar
        ]
        _loft_spine_path(bm, fm, leg_path, n_ring=16, cap_start=True, cap_end=True)

        # Low-top sneaker grounded cleanly at Y = 0.00 + teal heel accent tab!
        _loft_tube(bm, fm, [
            (0.000, sx * 0.104, 0.042, 0.050, 0.124, 0.016, 2),  # cream rubber outsole bottom
            (0.026, sx * 0.104, 0.042, 0.051, 0.125, 0.016, 2),  # midsole sidewall
            (0.066, sx * 0.104, 0.026, 0.047, 0.104, 0.010, 4),  # leather vamp upper
            (0.094, sx * 0.104,-0.006, 0.044, 0.060, 0.004, 4),  # heel/tongue rim
        ], n_ring=16, p_super=2.8)
        _add_chamfer_slab(bm, fm, 1, sx * 0.104, 0.072, -0.062, 0.054, 0.032, 0.020)  # teal heel accent tag
        v_idx0 = mark_part(v_idx0, "LEG_L" if sx > 0.0 else "LEG_R", part_ranges)

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    for f, mi in fm:
        if f.is_valid:
            f.material_index = mi
            f.smooth = True
    bm.normal_update()

    # Create Blender Mesh Object
    me = bpy.data.meshes.new("DriverBody_mesh")
    bm.to_mesh(me)
    bm.free()
    for m in mats:
        me.materials.append(m)
    if hasattr(me, "use_auto_smooth"):
        me.use_auto_smooth = True
        me.auto_smooth_angle = math.radians(46.0)
    me.update()

    body_obj = bpy.data.objects.new("DriverBody", me)
    bpy.context.scene.collection.objects.link(body_obj)

    # Apply light Subdivision Surface ONLY once cleanly if low poly? No: 16-ring dense loft keeps creases sharp,
    # and clean bone weights bend every joint smoothly!
    # 2. Build Clean 11-Bone Skeleton (`Armature`) for natural Godot Skeleton3D skinning
    arm_data = bpy.data.armatures.new("DriverSkeleton")
    arm_obj = bpy.data.objects.new("DriverArmature", arm_data)
    bpy.context.scene.collection.objects.link(arm_obj)
    bpy.context.view_layer.objects.active = arm_obj
    bpy.ops.object.mode_set(mode="EDIT")

    bones_spec = [
        # (name, head_godot, tail_godot, parent_name)
        ("Hips",       (0.0, 0.90, 0.0),   (0.0, 1.04, 0.0),  None),
        ("Spine",      (0.0, 1.04, 0.0),   (0.0, 1.44, -0.01),"Hips"),
        ("NeckHead",   (0.0, 1.44, -0.01), (0.0, 1.76, 0.0),  "Spine"),
        ("ShoulderL",  (0.22, 1.37, -0.01),(0.29, 1.13, 0.004),"Spine"),
        ("ForearmL",   (0.29, 1.13, 0.004),(0.31, 0.84, 0.05),"ShoulderL"),
        ("ShoulderR",  (-0.22,1.37, -0.01),(-0.29,1.13, 0.004),"Spine"),
        ("ForearmR",   (-0.29,1.13, 0.004),(-0.31,0.84, 0.05),"ShoulderR"),
        ("ThighL",     (0.105,0.88, 0.0),  (0.11, 0.47, 0.01),"Hips"),
        ("ShinL",      (0.11, 0.47, 0.01), (0.11, 0.02, 0.0), "ThighL"),
        ("ThighR",     (-0.105,0.88, 0.0), (-0.11,0.47, 0.01),"Hips"),
        ("ShinR",      (-0.11,0.47, 0.01), (-0.11,0.02, 0.0), "ThighR"),
    ]

    ebones = arm_data.edit_bones
    created = {}
    for bname, h_g, t_g, par_name in bones_spec:
        eb = ebones.new(bname)
        eb.head = Vector(g2b(*h_g))
        eb.tail = Vector(g2b(*t_g))
        if par_name and par_name in created:
            eb.parent = created[par_name]
        created[bname] = eb

    bpy.ops.object.mode_set(mode="OBJECT")

    # Parent mesh to Armature & compute clean anatomical bone weights directly per vertex!
    body_obj.parent = arm_obj
    mod = body_obj.modifiers.new("Armature", "ARMATURE")
    mod.object = arm_obj

    vgroups = {bname: body_obj.vertex_groups.new(name=bname) for bname, _, _, _ in bones_spec}

    def add_w(vg_name, vi, w):
        if w > 0.001:
            vgroups[vg_name].add([vi], w, "ADD")

    part_tag_by_vert = {}
    for start_i, end_i, tag in part_ranges:
        for vi in range(start_i, end_i):
            part_tag_by_vert[vi] = tag

    for v in body_obj.data.vertices:
        # Convert Blender vertex (x, -z_fwd, y_up) -> Godot (x, y_up, z_fwd)
        gx, gy, _gz = v.co.x, v.co.z, -v.co.y
        tag = part_tag_by_vert.get(v.index, "TORSO")
        if tag == "TORSO":
            if gy >= 1.45:
                if gy < 1.50:
                    t = (gy - 1.45) / 0.05
                    add_w("Spine", v.index, 1.0 - t)
                    add_w("NeckHead", v.index, t)
                else:
                    add_w("NeckHead", v.index, 1.0)
            elif gy >= 0.88:
                if gy < 1.04:
                    u = (gy - 0.88) / 0.16
                    add_w("Hips", v.index, 1.0 - u)
                    add_w("Spine", v.index, u)
                else:
                    add_w("Spine", v.index, 1.0)
            else:
                add_w("Hips", v.index, 1.0)
        elif tag in ("ARM_L", "ARM_R"):
            side = "L" if tag == "ARM_L" else "R"
            if abs(gx) < 0.19:
                u = max(0.0, min(1.0, (abs(gx) - 0.140) / 0.050))
                add_w("Spine", v.index, 1.0 - u)
                add_w(f"Shoulder{side}", v.index, u)
            elif gy >= 1.16:
                add_w(f"Shoulder{side}", v.index, 1.0)
            elif gy >= 1.10:
                u = (1.16 - gy) / 0.06
                add_w(f"Shoulder{side}", v.index, 1.0 - u)
                add_w(f"Forearm{side}", v.index, u)
            else:
                add_w(f"Forearm{side}", v.index, 1.0)
        else:
            side = "L" if tag == "LEG_L" else "R"
            if gy >= 0.84:
                u = max(0.0, min(1.0, (0.90 - gy) / 0.06))
                add_w("Hips", v.index, 1.0 - u)
                add_w(f"Thigh{side}", v.index, u)
            elif gy >= 0.50:
                add_w(f"Thigh{side}", v.index, 1.0)
            elif gy >= 0.44:
                u = (0.50 - gy) / 0.06
                add_w(f"Thigh{side}", v.index, 1.0 - u)
                add_w(f"Shin{side}", v.index, u)
            else:
                add_w(f"Shin{side}", v.index, 1.0)

    os.makedirs(os.path.dirname(OUT_GLB), exist_ok=True)
    bpy.ops.export_scene.gltf(
        filepath=OUT_GLB,
        export_format="GLB",
        export_yup=True,
        export_skins=True,
        export_materials="EXPORT",
    )
    print(f"[driver_char] Exported Skinned {OUT_GLB} ({os.path.getsize(OUT_GLB) / 1024.0:.1f} KB) verts={len(body_obj.data.vertices)}")

    # Studio Preview Render (Side-by-side Front 3/4 + Back 3/4 so BOTH silhouette & camera view can be verified!)
    arm_copy = arm_obj.copy()
    body_copy = body_obj.copy()
    body_copy.data = body_obj.data.copy()
    bpy.context.scene.collection.objects.link(arm_copy)
    bpy.context.scene.collection.objects.link(body_copy)
    body_copy.parent = arm_copy
    for m in body_copy.modifiers:
        if m.type == "ARMATURE":
            m.object = arm_copy
    arm_obj.location = g2b(-0.55, 0.0, 0.0)
    arm_copy.location = g2b(0.55, 0.0, 0.0)
    arm_copy.rotation_euler = (0.0, 0.0, math.radians(155.0))  # Back 3/4 gameplay angle!

    world = bpy.data.worlds.new("CharWorld")
    bpy.context.scene.world = world
    world.use_nodes = True
    bg = world.node_tree.nodes.get("Background")
    if bg:
        bg.inputs["Color"].default_value = (0.16, 0.21, 0.28, 1.0)
        bg.inputs["Strength"].default_value = 1.05

    bpy.ops.mesh.primitive_plane_add(size=10.0, location=(0.0, 0.0, 0.0))
    floor = bpy.context.active_object
    floor.data.materials.append(make_mat("StudioFloor", (0.14, 0.16, 0.19), roughness=0.72))

    bpy.ops.object.light_add(type="SUN", location=(4.0, -5.0, 6.0))
    sun = bpy.context.active_object
    sun.rotation_euler = (math.radians(46.0), 0.0, math.radians(32.0))
    sun.data.energy = 3.2

    bpy.ops.object.light_add(type="AREA", location=(-3.0, -4.0, 3.0))
    fill = bpy.context.active_object
    fill.data.energy = 150.0
    fill.data.size = 4.5

    bpy.ops.object.camera_add(location=(0.5, -3.1, 1.25))
    cam = bpy.context.active_object
    cam.rotation_euler = (Vector((0.0, 0.0, 0.92)) - cam.location).to_track_quat("-Z", "Y").to_euler()
    cam.data.lens = 42.0
    bpy.context.scene.camera = cam

    sc = bpy.context.scene
    sc.render.engine = "CYCLES"
    sc.cycles.samples = 16
    sc.render.resolution_x = 1024
    sc.render.resolution_y = 768
    os.makedirs(os.path.dirname(PREVIEW_PNG), exist_ok=True)
    sc.render.filepath = PREVIEW_PNG
    bpy.ops.render.render(write_still=True)
    print("DRIVER_CHAR_DONE")


if __name__ == "__main__":
    main()
