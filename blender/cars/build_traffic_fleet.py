"""
Procedural Blender 3.6 script: Sleek, Sculpted 4-Archetype Traffic Fleet for Midnight Relay
  - TrafficSedan : 4.44m late-90s/2000s executive sports sedan
  - TrafficCoupe : 4.30m sculpted coastal GT fastback coupe
  - TrafficHatch : 3.94m crisp modern-retro compact hatchback
  - TrafficSUV   : 4.58m contoured coastal 4x4 crossover SUV

Uses dense Hermite-interpolated automotive loft stations (no subsurf bleed!) +
auto-smooth crease control + separate painted A/B/C pillars over curved glass +
20-segment rounded tires & 5-spoke alloys.

Coordinates:
  - Blender: +X Left, -Y Forward, +Z Up
  - Godot glTF (`export_yup=True`): +X Left, +Z Forward, +Y Up (wheels rest cleanly at Y = 0.0)
"""

import argparse
import math
import os
import sys

import bmesh
import bpy
from mathutils import Matrix, Vector

ROOT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
OUT_GLB = os.path.join(ROOT_DIR, "godot_project", "assets", "models", "traffic_fleet.glb")
PREVIEW_PNG = os.path.join(os.environ.get("TMPDIR", "/tmp"), "midnight_relay_renders", "traffic_fleet_preview.png")


def parse_args():
    argv = sys.argv
    argv = argv[argv.index("--") + 1:] if "--" in argv else []
    p = argparse.ArgumentParser()
    p.add_argument("--skip-render", action="store_true")
    return p.parse_args(argv)


def clear_scene():
    bpy.ops.wm.read_factory_settings(use_empty=True)


def make_mat(name, base_col, roughness=0.45, metallic=0.15, emission=None, emit_strength=0.0, coat=0.0):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    bsdf = m.node_tree.nodes.get("Principled BSDF")
    if bsdf:
        bsdf.inputs["Base Color"].default_value = (*base_col, 1.0)
        bsdf.inputs["Roughness"].default_value = roughness
        bsdf.inputs["Metallic"].default_value = metallic
        for coat_key in ("Clearcoat", "Coat Weight"):
            if coat_key in bsdf.inputs:
                bsdf.inputs[coat_key].default_value = coat
                break
        if emission is not None:
            for e_key in ("Emission", "Emission Color"):
                if e_key in bsdf.inputs:
                    bsdf.inputs[e_key].default_value = (*emission, 1.0)
                    break
            if "Emission Strength" in bsdf.inputs:
                bsdf.inputs["Emission Strength"].default_value = emit_strength
    m.diffuse_color = (*base_col, 1.0)
    return m


def g2b(x_g, y_g, z_g):
    """Godot (x, y_up, z_fwd) -> Blender (x, -z_fwd, y_up)."""
    return (x_g, -z_g, y_g)


def hermite_interp(keys, t_val):
    if t_val <= keys[0][0]:
        return keys[0][1]
    if t_val >= keys[-1][0]:
        return keys[-1][1]
    for i in range(len(keys) - 1):
        x0, v0 = keys[i]
        x1, v1 = keys[i + 1]
        if x0 <= t_val <= x1:
            dx = max(1e-6, x1 - x0)
            u = (t_val - x0) / dx
            m0 = (v1 - v0) / dx if i == 0 else 0.5 * ((v1 - v0) / dx + (v0 - keys[i - 1][1]) / max(1e-6, x0 - keys[i - 1][0]))
            m1 = (v1 - v0) / dx if i + 2 >= len(keys) else 0.5 * ((keys[i + 2][1] - v1) / max(1e-6, keys[i + 2][0] - x1) + (v1 - v0) / dx)
            u2, u3 = u * u, u * u * u
            return (2*u3 - 3*u2 + 1)*v0 + (u3 - 2*u2 + u)*m0*dx + (-2*u3 + 3*u2)*v1 + (u3 - u2)*m1*dx
    return keys[-1][1]


def _finalize_bm_obj(name, bm, fm, mats, auto_smooth_deg=36.0):
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    for f, mi in fm:
        if f.is_valid:
            f.material_index = mi
            f.smooth = True
    bm.normal_update()

    me = bpy.data.meshes.new(name + "_mesh")
    bm.to_mesh(me)
    bm.free()
    for m in mats:
        me.materials.append(m)
    if hasattr(me, "use_auto_smooth"):
        me.use_auto_smooth = True
        me.auto_smooth_angle = math.radians(auto_smooth_deg)
    me.update()

    obj = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(obj)
    return obj


def _add_chamfered_box(bm, fm, mi, cx, cy, cz, sx, sy, sz, bev=0.02, rx_deg=0.0, ry_deg=0.0, curve_z=0.0):
    """Beveled automotive panel/lamp/bumper piece curved cleanly along X."""
    hx, hy, hz = sx * 0.5, sy * 0.5, sz * 0.5
    rx, ry = math.radians(rx_deg), math.radians(ry_deg)
    cxr, sxr = math.cos(rx), math.sin(rx)
    cyr, syr = math.cos(ry), math.sin(ry)

    # 8-point chamfered YZ profile extruded across 5 X stations for clean wraparound
    b_y = min(bev, hy * 0.42)
    b_z = min(bev, hz * 0.42)
    yz = [
        (-hy + b_y, -hz), (hy - b_y, -hz),
        (hy, -hz + b_z), (hy, hz - b_z),
        (hy - b_y, hz), (-hy + b_y, hz),
        (-hy, hz - b_z), (-hy, -hz + b_z),
    ]
    rings = []
    segs = 4
    for i in range(segs + 1):
        t = -1.0 + 2.0 * i / segs
        lx = t * hx
        dz_c = curve_z * (t * t)
        es = 0.88 if (i == 0 or i == segs) else 1.0
        ring = []
        for py, pz in yz:
            yy, zz = py * es, pz * es
            y1 = yy * cxr - zz * sxr
            z1 = yy * sxr + zz * cxr
            x2 = lx * cyr + (z1 + dz_c) * syr
            z2 = -lx * syr + (z1 + dz_c) * cyr
            ring.append(bm.verts.new(g2b(cx + x2, cy + y1, cz + z2)))
        rings.append(ring)

    n = len(yz)
    for i in range(segs):
        r0, r1 = rings[i], rings[i + 1]
        for k in range(n):
            kn = (k + 1) % n
            f = bm.faces.new((r0[k], r0[kn], r1[kn], r1[k]))
            f.smooth = True
            fm.append((f, mi))
    fm.append((bm.faces.new(tuple(rings[0][::-1])), mi))
    fm.append((bm.faces.new(tuple(rings[-1])), mi))


def _add_ellipsoid(bm, fm, mi, cx, cy, cz, rx, ry, rz, u_seg=10, v_seg=6):
    mat = Matrix.Translation(Vector(g2b(cx, cy, cz))) @ Matrix.Diagonal(Vector((rx, rz, ry, 1.0)))
    ret = bmesh.ops.create_uvsphere(bm, u_segments=u_seg, v_segments=v_seg, radius=1.0, matrix=mat)
    vset = set(ret["verts"])
    for f in bm.faces:
        if all(v in vset for v in f.verts):
            f.smooth = True
            fm.append((f, mi))


def _add_sculpted_wheel(bm, fm, tire_mi, rim_mi, trim_mi, cx, cy, cz, radius, width, sides=20):
    """Curved-shoulder tire + deeply recessed 5-spoke metallic alloy rim."""
    sign_out = 1.0 if cx >= 0.0 else -1.0
    hx = width * 0.5
    x_out = cx + sign_out * hx
    x_sh = cx + sign_out * (hx * 0.85)
    x_in = cx - sign_out * hx
    x_rim_face = cx + sign_out * (hx * 0.84)
    x_dish = cx + sign_out * (hx * 0.48)

    r_rim = radius * 0.64
    r_sh = radius * 0.94

    ring_in, ring_ti, ring_to, ring_sh, ring_ro, ring_rd = [], [], [], [], [], []
    for k in range(sides):
        th = 2.0 * math.pi * k / sides
        sy, sz = math.sin(th), math.cos(th)
        ring_in.append(bm.verts.new(g2b(x_in, cy + r_rim * 0.92 * sy, cz + r_rim * 0.92 * sz)))
        ring_ti.append(bm.verts.new(g2b(x_in + sign_out * 0.018, cy + radius * sy, cz + radius * sz)))
        ring_to.append(bm.verts.new(g2b(x_sh, cy + radius * sy, cz + radius * sz)))
        ring_sh.append(bm.verts.new(g2b(x_out, cy + r_sh * sy, cz + r_sh * sz)))
        ring_ro.append(bm.verts.new(g2b(x_rim_face, cy + r_rim * sy, cz + r_rim * sz)))
        ring_rd.append(bm.verts.new(g2b(x_dish, cy + (r_rim * 0.72) * sy, cz + (r_rim * 0.72) * sz)))

    for k in range(sides):
        kn = (k + 1) % sides
        for a, b, mi in (
            (ring_in, ring_ti, tire_mi),
            (ring_ti, ring_to, tire_mi),
            (ring_to, ring_sh, tire_mi),
            (ring_sh, ring_ro, tire_mi),
            (ring_ro, ring_rd, rim_mi),
        ):
            f = bm.faces.new((a[k], b[k], b[kn], a[kn]))
            f.smooth = True
            fm.append((f, mi))

    fm.append((bm.faces.new(tuple(ring_in[::-1])), trim_mi))
    fm.append((bm.faces.new(tuple(ring_rd)), trim_mi))

    _add_ellipsoid(bm, fm, rim_mi, cx + sign_out * (hx * 0.72), cy, cz, 0.032, radius * 0.16, radius * 0.16, u_seg=10, v_seg=5)
    for sp in range(5):
        ang = 2.0 * math.pi * sp / 5.0
        dy_m = math.sin(ang) * (r_rim * 0.48)
        dz_m = math.cos(ang) * (r_rim * 0.48)
        _add_chamfered_box(
            bm, fm, rim_mi,
            cx + sign_out * (hx * 0.73), cy + dy_m, cz + dz_m,
            0.028, radius * 0.44, 0.044, bev=0.008, rx_deg=math.degrees(-ang),
        )


def build_vehicle(name, mats, spec):
    bm = bmesh.new()
    fm = []
    mm = {
        "paint": 0, "glass": 1, "trim": 2, "tire": 3,
        "rim": 4, "head": 5, "tail": 6, "chrome": 7,
    }

    z_rear = spec["z_rear"]
    z_front = spec["z_front"]
    af, ar = spec["axle_f"], spec["axle_r"]
    wr = spec["wheel_r"]

    # Dense 22-station loft of main lower chassis (hermite curves -> clean crisp creases!)
    n_st = 22
    rings = []
    half_widths_at_st = []
    belt_y_at_st = []

    for si in range(n_st):
        u = si / float(n_st - 1)
        z = z_rear + (z_front - z_rear) * u
        yb = hermite_interp(spec["yb_keys"], z)
        ym = hermite_interp(spec["ym_keys"], z)
        yt = hermite_interp(spec["yt_keys"], z)
        half_w = hermite_interp(spec["w_keys"], z)
        wb = half_w * 0.86
        wt = half_w * 0.90

        # Tighter sculpted wheel-well arch cutout centered on axle
        arch_r = wr + 0.055
        for ax in (af, ar):
            dz_ax = abs(z - ax)
            if dz_ax < arch_r:
                ang_arch = math.sqrt(max(0.0, arch_r * arch_r - dz_ax * dz_ax))
                t_arch = ang_arch / arch_r
                yb = max(yb, wr * 0.68 + ang_arch * 0.92)
                half_w += 0.028 * t_arch
                wb -= 0.015 * t_arch

        # Gentle wraparound corner rounding at front/rear 8% of car length
        nose_curve = 0.0
        if u > 0.92:
            nose_curve = -0.06 * ((u - 0.92) / 0.08) ** 2
        elif u < 0.08:
            nose_curve = 0.05 * ((0.08 - u) / 0.08) ** 2

        crown = spec.get("hood_crown", 0.030)
        # 14-point crisp automotive cross section (flat belly -> rocker -> lower hip -> beltline -> crowned deck/hood)
        pts = [
            (0.0, yb, z),
            (wb * 0.65, yb, z + nose_curve * 0.3),
            (wb, yb + (ym - yb) * 0.24, z + nose_curve * 0.6),
            (half_w, ym, z + nose_curve),
            (half_w * 0.985, yt - (yt - ym) * 0.28, z + nose_curve),
            (wt, yt, z + nose_curve * 0.8),
            (wt * 0.64, yt + crown * 0.55, z + nose_curve * 0.4),
            (0.0, yt + crown, z),
            (-wt * 0.64, yt + crown * 0.55, z + nose_curve * 0.4),
            (-wt, yt, z + nose_curve * 0.8),
            (-half_w * 0.985, yt - (yt - ym) * 0.28, z + nose_curve),
            (-half_w, ym, z + nose_curve),
            (-wb, yb + (ym - yb) * 0.24, z + nose_curve * 0.6),
            (-wb * 0.65, yb, z + nose_curve * 0.3),
        ]
        rings.append([bm.verts.new(g2b(px, py, pz)) for (px, py, pz) in pts])
        half_widths_at_st.append(half_w)
        belt_y_at_st.append(yt)

    n_p = 14
    for i in range(n_st - 1):
        r0, r1 = rings[i], rings[i + 1]
        for k in range(n_p):
            kn = (k + 1) % n_p
            f = bm.faces.new((r0[k], r0[kn], r1[kn], r1[k]))
            f.smooth = True
            # Bottom skid & rocker lower edge = dark trim (2), sides/fenders/hood = paint (0)
            mi = 2 if (k in (0, 1, 2, 11, 12, 13) and (i == 0 or i == n_st - 2 or k in (0, 1, 12, 13))) else 0
            fm.append((f, mi))

    # Solid rear & front end caps cleanly tiled across L/R symmetry (lower valance = trim, upper = paint)
    for end_ring, flip in ((rings[0], True), (rings[-1], False)):
        for st_idx, mi_cap in [
            ((0, 1, 13), 2),
            ((1, 2, 12, 13), 2),
            ((2, 3, 11, 12), 2),
            ((3, 4, 10, 11), 0),
            ((4, 5, 9, 10), 0),
            ((5, 6, 8, 9), 0),
            ((6, 7, 8), 0),
        ]:
            vs = [end_ring[j] for j in (st_idx[::-1] if flip else st_idx)]
            f = bm.faces.new(tuple(vs))
            f.smooth = True
            fm.append((f, mi_cap))

    # Separate Crisp Automotive Greenhouse:
    # 1) Dark tinted wraparound glass core (slightly inset so painted pillars cleanly frame it!)
    # 2) Solid painted roof cap + A-pillars + B-pillars + C-pillars + lower trim beltline!
    cab_z0, cab_z1 = spec["cab_z0"], spec["cab_z1"]
    n_cab = 14
    g_rings = []
    # Explicit station weights: first 3 slices = raked rear backglass, middle = roof crown, last 3 slices = raked windshield!
    cab_ts = [0.0, 0.09, 0.19, 0.28, 0.38, 0.48, 0.58, 0.68, 0.76, 0.84, 0.92, 1.0]
    n_cab = len(cab_ts)
    for uc in cab_ts:
        zc = cab_z0 + (cab_z1 - cab_z0) * uc
        yb_c = hermite_interp(spec["yt_keys"], zc) - 0.015
        yr_c = hermite_interp(spec["roof_y_keys"], zc)
        wb_c = hermite_interp(spec["w_keys"], zc) * 0.86
        wr_c = wb_c * spec.get("tumblehome", 0.78)
        # Taper crown gently near windshield/backglass base
        crown_r = 0.034 * math.sin(max(0.05, min(0.95, uc)) * math.pi)

        g_pts = [
            (0.0, yb_c),
            (wb_c, yb_c),
            ((wb_c + wr_c) * 0.52, yb_c + (yr_c - yb_c) * 0.52),
            (wr_c * 0.96, yr_c - 0.020),
            (0.0, yr_c + crown_r),
            (-wr_c * 0.96, yr_c - 0.020),
            (-(wb_c + wr_c) * 0.52, yb_c + (yr_c - yb_c) * 0.52),
            (-wb_c, yb_c),
        ]
        g_rings.append([bm.verts.new(g2b(px, py, zc)) for (px, py) in g_pts])

    for i in range(n_cab - 1):
        r0, r1 = g_rings[i], g_rings[i + 1]
        is_glass_slope = (i <= 2) or (i >= n_cab - 4)
        for k in range(8):
            kn = (k + 1) % 8
            f = bm.faces.new((r0[k], r0[kn], r1[kn], r1[k]))
            f.smooth = True
            if k in (3, 4):
                mi = 1 if is_glass_slope else 0  # Windshield & rear backglass = glass, flat center roof = body paint!
            else:
                mi = 1
            fm.append((f, mi))

    for end_ring, flip in ((g_rings[0], True), (g_rings[-1], False)):
        for st_idx in ((0, 1, 2, 6, 7), (2, 3, 5, 6), (3, 4, 5)):
            if len(st_idx) == 5:
                v0, v1, v2, v3, v4 = st_idx
                for q in ((v0, v1, v2, v3), (v0, v3, v4)):
                    vs = [end_ring[j] for j in (q[::-1] if flip else q)]
                    f = bm.faces.new(tuple(vs))
                    f.smooth = True
                    fm.append((f, 1))
            else:
                vs = [end_ring[j] for j in (st_idx[::-1] if flip else st_idx)]
                f = bm.faces.new(tuple(vs))
                f.smooth = True
                fm.append((f, 1))

    # Sculpted Painted A-Pillars, B-Pillars & C-Pillars bridging sills cleanly to roof edges!
    for p_side in (-1.0, 1.0):
        # A-pillar (front windshield frame) & C-pillar (rear pillar frame) + vertical B-pillar
        for z_bot, z_top, p_rad, p_mi in spec["pillar_beams"]:
            yb_p = hermite_interp(spec["yt_keys"], z_bot) - 0.01
            yt_p = hermite_interp(spec["roof_y_keys"], z_top) - 0.02
            xb_p = hermite_interp(spec["w_keys"], z_bot) * 0.855
            xt_p = hermite_interp(spec["w_keys"], z_top) * 0.86 * spec.get("tumblehome", 0.78) * 0.96
            p0 = Vector(g2b(p_side * xb_p, yb_p, z_bot))
            p1 = Vector(g2b(p_side * xt_p, yt_p, z_top))
            mid = (p0 + p1) * 0.5
            vec = p1 - p0
            length = vec.length
            if length > 0.05:
                rot_q = Vector((0.0, 0.0, 1.0)).rotation_difference(vec.normalized())
                mat = Matrix.Translation(mid) @ rot_q.to_matrix().to_4x4() @ Matrix.Scale(length, 4, (0.0, 0.0, 1.0))
                ret = bmesh.ops.create_cone(
                    bm, cap_ends=True, cap_tris=False, segments=8,
                    radius1=p_rad, radius2=p_rad * 0.92, depth=1.0, matrix=mat,
                )
                vset = set(ret["verts"])
                for f in bm.faces:
                    if all(v in vset for v in f.verts):
                        f.smooth = True
                        fm.append((f, p_mi))

    # Front & rear flush contoured bumper accents, splitter & grille (width strictly <= nose width * 0.88!)
    nose_hw = half_widths_at_st[-1]
    tail_hw = half_widths_at_st[0]
    nose_yb = hermite_interp(spec["yb_keys"], z_front)
    tail_yb = hermite_interp(spec["yb_keys"], z_rear)
    nose_yt = hermite_interp(spec["yt_keys"], z_front)
    tail_yt = hermite_interp(spec["yt_keys"], z_rear)

    # Flush lower front lip & rear diffuser tucked cleanly along bumper edge
    _add_chamfered_box(bm, fm, mm["trim"], 0.0, nose_yb + 0.03, z_front - 0.03, nose_hw * 1.62, 0.075, 0.14, bev=0.015, curve_z=-0.055)
    _add_chamfered_box(bm, fm, mm["trim"], 0.0, tail_yb + 0.04, z_rear + 0.03, tail_hw * 1.64, 0.09, 0.14, bev=0.018, curve_z=0.045)

    # Front grille opening + slim chrome accent bar cleanly centered in nose
    grille_cy = nose_yb + (nose_yt - nose_yb) * 0.52
    _add_chamfered_box(bm, fm, mm["trim"], 0.0, grille_cy - 0.02, z_front - 0.005, nose_hw * 1.10, 0.095, 0.05, bev=0.012, curve_z=-0.022)
    _add_chamfered_box(bm, fm, mm["chrome"], 0.0, grille_cy + 0.04, z_front - 0.002, nose_hw * 1.02, 0.026, 0.04, bev=0.008, curve_z=-0.020)

    # Flush wraparound headlights & taillights seated strictly inside nose_hw / tail_hw!
    hl_x = nose_hw * 0.72
    tl_x = tail_hw * 0.74
    hl_y = nose_yt - 0.06
    tl_y = tail_yt - 0.065
    for side in (-1.0, 1.0):
        _add_chamfered_box(
            bm, fm, mm["head"], side * hl_x, hl_y, z_front - 0.042,
            nose_hw * 0.42, 0.085, 0.085, bev=0.018, ry_deg=-side * 16.0, curve_z=-0.018,
        )
        _add_chamfered_box(
            bm, fm, mm["tail"], side * tl_x, tl_y, z_rear + 0.040,
            tail_hw * 0.46, 0.095, 0.085, bev=0.018, ry_deg=side * 14.0, curve_z=0.016,
        )
        # Sleek side mirrors directly anchored on the door shoulder
        mz = spec["mirror_z"]
        my = hermite_interp(spec["yt_keys"], mz) + 0.04
        mx = hermite_interp(spec["w_keys"], mz) * 0.90
        _add_chamfered_box(bm, fm, mm["trim"], side * (mx + 0.03), my - 0.015, mz, 0.075, 0.022, 0.032, bev=0.006)
        _add_ellipsoid(bm, fm, mm["paint"], side * (mx + 0.08), my + 0.01, mz, 0.072, 0.042, 0.062)

        # Chrome twin tailpipes tucked cleanly inside diffuser
        _add_ellipsoid(bm, fm, mm["chrome"], side * (tail_hw * 0.44), tail_yb + 0.04, z_rear + 0.01, 0.038, 0.038, 0.075)

        # Side rocker sill accent strip
        _add_chamfered_box(bm, fm, mm["trim"], side * (spec["mid_w"] * 0.89), spec["rocker_y"], 0.0, 0.055, 0.065, abs(af - ar) * 0.56, bev=0.012)

    # Integrated Ducktail / Wing anchored directly to deck/roof (zero floating!)
    if spec.get("ducktail"):
        dz = z_rear + 0.14
        dy = hermite_interp(spec["yt_keys"], dz) + 0.055
        dw = hermite_interp(spec["w_keys"], dz) * 1.48
        _add_chamfered_box(bm, fm, mm["paint"], 0.0, dy, dz, dw, 0.055, 0.14, bev=0.014, rx_deg=14.0, curve_z=0.022)
    elif spec.get("hatch_wing"):
        wz = cab_z0 + 0.04
        wy = hermite_interp(spec["roof_y_keys"], wz) + 0.025
        ww_s = hermite_interp(spec["w_keys"], wz) * spec.get("tumblehome", 0.78) * 1.42
        _add_chamfered_box(bm, fm, mm["paint"], 0.0, wy, wz, ww_s, 0.045, 0.15, bev=0.012, rx_deg=-6.0, curve_z=0.018)

    if spec.get("roof_rails"):
        for side in (-1.0, 1.0):
            rz0, rz1 = cab_z0 + 0.52, cab_z1 - 0.54
            rmid = (rz0 + rz1) * 0.5
            ry = hermite_interp(spec["roof_y_keys"], rmid) + 0.042
            rx = hermite_interp(spec["w_keys"], rmid) * spec.get("tumblehome", 0.78) * 0.72
            _add_chamfered_box(bm, fm, mm["chrome"], side * rx, ry, rmid, 0.036, 0.032, abs(rz1 - rz0), bev=0.010)
            for post_z in (rz0 + 0.06, rz1 - 0.06):
                py = hermite_interp(spec["roof_y_keys"], post_z) + 0.014
                _add_chamfered_box(bm, fm, mm["trim"], side * rx, py, post_z, 0.032, 0.055, 0.06, bev=0.008)

    # Four Grounded 20-Segment Rounded Alloy Wheels touching Y = 0.0
    ww = spec["wheel_w"]
    wx = spec["wheel_x"]
    for wz in (af, ar):
        _add_sculpted_wheel(bm, fm, mm["tire"], mm["rim"], mm["trim"], -wx, wr, wz, wr, ww, sides=20)
        _add_sculpted_wheel(bm, fm, mm["tire"], mm["rim"], mm["trim"], wx, wr, wz, wr, ww, sides=20)

    obj = _finalize_bm_obj(name, bm, fm, mats, auto_smooth_deg=36.0)
    obj.data.calc_loop_triangles()
    return obj, len(obj.data.loop_triangles)


def main():
    args = parse_args()
    clear_scene()

    mats = [
        make_mat("Mat_TrafficPaint", (0.14, 0.52, 0.64), roughness=0.22, metallic=0.38, coat=1.0),
        make_mat("Mat_TrafficGlass", (0.06, 0.09, 0.13), roughness=0.06, metallic=0.45, coat=0.9),
        make_mat("Mat_TrafficTrim", (0.09, 0.10, 0.12), roughness=0.62, metallic=0.08),
        make_mat("Mat_TrafficTire", (0.04, 0.04, 0.05), roughness=0.84, metallic=0.02),
        make_mat("Mat_TrafficRim", (0.76, 0.78, 0.82), roughness=0.24, metallic=0.88),
        make_mat("Mat_TrafficHeadlight", (1.0, 0.95, 0.82), roughness=0.12, emission=(1.0, 0.94, 0.78), emit_strength=2.2),
        make_mat("Mat_TrafficTaillight", (0.78, 0.10, 0.08), roughness=0.18, emission=(0.82, 0.10, 0.08), emit_strength=1.1),
        make_mat("Mat_TrafficChrome", (0.86, 0.88, 0.92), roughness=0.10, metallic=0.96),
    ]

    # 1. Executive Sports Sedan
    sedan_spec = {
        "z_rear": -2.20, "z_front": 2.22, "axle_f": 1.36, "axle_r": -1.32,
        "wheel_r": 0.32, "wheel_w": 0.22, "wheel_x": 0.78, "mid_w": 0.89, "rocker_y": 0.24,
        "mirror_z": 0.66, "tumblehome": 0.80, "hood_crown": 0.028,
        "yb_keys": [(-2.20, 0.29), (-1.40, 0.21), (1.35, 0.21), (2.22, 0.25)],
        "ym_keys": [(-2.20, 0.56), (-1.40, 0.54), (1.35, 0.52), (2.22, 0.43)],
        "yt_keys": [(-2.20, 0.82), (-1.45, 0.86), (0.65, 0.85), (1.60, 0.78), (2.22, 0.60)],
        "w_keys":  [(-2.20, 0.72), (-1.75, 0.85), (-0.90, 0.89), (0.80, 0.88), (1.75, 0.82), (2.22, 0.66)],
        "cab_z0": -1.42, "cab_z1": 0.92,
        "roof_y_keys": [(-1.42, 0.86), (-0.92, 1.32), (-0.15, 1.37), (0.42, 1.31), (0.92, 0.85)],
        "pillar_beams": [
            (0.90, 0.44, 0.032, 0),    # A-pillar (body paint)
            (-0.18, -0.18, 0.032, 2),  # B-pillar (gloss black trim)
            (-1.38, -0.92, 0.038, 0),  # C-pillar (body paint)
        ],
    }

    # 2. Sleek Coastal GT Fastback Coupe
    coupe_spec = {
        "z_rear": -2.12, "z_front": 2.16, "axle_f": 1.32, "axle_r": -1.26,
        "wheel_r": 0.32, "wheel_w": 0.24, "wheel_x": 0.80, "mid_w": 0.91, "rocker_y": 0.22,
        "mirror_z": 0.60, "tumblehome": 0.77, "hood_crown": 0.032, "ducktail": True,
        "yb_keys": [(-2.12, 0.26), (-1.30, 0.19), (1.30, 0.19), (2.16, 0.22)],
        "ym_keys": [(-2.12, 0.54), (-1.30, 0.52), (1.30, 0.49), (2.16, 0.39)],
        "yt_keys": [(-2.12, 0.80), (-1.35, 0.85), (0.55, 0.82), (1.55, 0.72), (2.16, 0.54)],
        "w_keys":  [(-2.12, 0.74), (-1.68, 0.89), (-0.90, 0.92), (0.75, 0.90), (1.70, 0.83), (2.16, 0.65)],
        "cab_z0": -1.58, "cab_z1": 0.90,
        "roof_y_keys": [(-1.58, 0.83), (-0.90, 1.25), (-0.18, 1.30), (0.36, 1.24), (0.90, 0.80)],
        "pillar_beams": [
            (0.88, 0.38, 0.030, 0),
            (-0.22, -0.22, 0.028, 2),
            (-1.54, -0.92, 0.036, 0),
        ],
    }

    # 3. Crisp Retro-Modern Compact Hatchback
    hatch_spec = {
        "z_rear": -1.90, "z_front": 1.94, "axle_f": 1.20, "axle_r": -1.16,
        "wheel_r": 0.30, "wheel_w": 0.21, "wheel_x": 0.74, "mid_w": 0.85, "rocker_y": 0.24,
        "mirror_z": 0.58, "tumblehome": 0.81, "hood_crown": 0.024, "hatch_wing": True,
        "yb_keys": [(-1.90, 0.28), (-1.20, 0.21), (1.20, 0.21), (1.94, 0.24)],
        "ym_keys": [(-1.90, 0.55), (-1.20, 0.52), (1.20, 0.50), (1.94, 0.42)],
        "yt_keys": [(-1.90, 0.81), (-1.25, 0.84), (0.55, 0.82), (1.42, 0.73), (1.94, 0.56)],
        "w_keys":  [(-1.90, 0.70), (-1.45, 0.83), (-0.70, 0.85), (0.70, 0.84), (1.50, 0.78), (1.94, 0.63)],
        "cab_z0": -1.68, "cab_z1": 0.86,
        "roof_y_keys": [(-1.68, 0.83), (-1.26, 1.34), (-0.15, 1.38), (0.38, 1.32), (0.86, 0.81)],
        "pillar_beams": [
            (0.84, 0.40, 0.030, 0),
            (-0.22, -0.22, 0.032, 2),
            (-1.62, -1.26, 0.038, 0),
        ],
    }

    # 4. Sculpted Coastal Crossover SUV
    suv_spec = {
        "z_rear": -2.22, "z_front": 2.26, "axle_f": 1.38, "axle_r": -1.34,
        "wheel_r": 0.37, "wheel_w": 0.25, "wheel_x": 0.84, "mid_w": 0.94, "rocker_y": 0.31,
        "mirror_z": 0.68, "tumblehome": 0.83, "hood_crown": 0.030, "roof_rails": True,
        "yb_keys": [(-2.22, 0.34), (-1.40, 0.28), (1.35, 0.28), (2.26, 0.32)],
        "ym_keys": [(-2.22, 0.66), (-1.40, 0.65), (1.35, 0.64), (2.26, 0.55)],
        "yt_keys": [(-2.22, 0.96), (-1.45, 1.00), (0.68, 0.98), (1.66, 0.90), (2.26, 0.72)],
        "w_keys":  [(-2.22, 0.78), (-1.70, 0.91), (-0.85, 0.94), (0.85, 0.93), (1.78, 0.86), (2.26, 0.70)],
        "cab_z0": -1.94, "cab_z1": 0.98,
        "roof_y_keys": [(-1.94, 0.98), (-1.45, 1.59), (-0.10, 1.64), (0.48, 1.58), (0.98, 0.96)],
        "pillar_beams": [
            (0.96, 0.50, 0.035, 0),
            (-0.16, -0.16, 0.036, 2),
            (-1.02, -1.02, 0.034, 2),
            (-1.88, -1.44, 0.044, 0),
        ],
    }

    s_obj, s_tris = build_vehicle("TrafficSedan", mats, sedan_spec)
    c_obj, c_tris = build_vehicle("TrafficCoupe", mats, coupe_spec)
    h_obj, h_tris = build_vehicle("TrafficHatch", mats, hatch_spec)
    u_obj, u_tris = build_vehicle("TrafficSUV", mats, suv_spec)

    for obj in (s_obj, c_obj, h_obj, u_obj):
        obj.location = (0.0, 0.0, 0.0)

    os.makedirs(os.path.dirname(OUT_GLB), exist_ok=True)
    bpy.ops.export_scene.gltf(
        filepath=OUT_GLB,
        export_format="GLB",
        export_yup=True,
        export_materials="EXPORT",
    )
    sz_kb = os.path.getsize(OUT_GLB) / 1024.0
    print(f"[traffic_fleet] Exported {OUT_GLB} ({sz_kb:.1f} KB) tris={{sedan:{s_tris}, coupe:{c_tris}, hatch:{h_tris}, suv:{u_tris}}}")

    if not args.skip_render:
        s_obj.location = (-4.5, 0.0, 0.0)
        c_obj.location = (-1.5, 0.0, 0.0)
        h_obj.location = (1.5, 0.0, 0.0)
        u_obj.location = (4.6, 0.0, 0.0)

        world = bpy.data.worlds.new("StudioWorld")
        bpy.context.scene.world = world
        world.use_nodes = True
        bg = world.node_tree.nodes.get("Background")
        if bg:
            bg.inputs["Color"].default_value = (0.16, 0.22, 0.30, 1.0)
            bg.inputs["Strength"].default_value = 1.1

        bpy.ops.mesh.primitive_plane_add(size=32.0, location=(0.0, 0.0, 0.0))
        floor = bpy.context.active_object
        floor_mat = make_mat("StudioFloor", (0.14, 0.16, 0.19), roughness=0.72, metallic=0.05)
        floor.data.materials.append(floor_mat)

        bpy.ops.object.light_add(type="SUN", location=(8.0, -10.0, 12.0))
        sun = bpy.context.active_object
        sun.rotation_euler = (math.radians(46.0), 0.0, math.radians(34.0))
        sun.data.energy = 3.5

        bpy.ops.object.light_add(type="AREA", location=(-6.0, -7.0, 6.0))
        fill = bpy.context.active_object
        fill.data.energy = 260.0
        fill.data.size = 6.0

        bpy.ops.object.camera_add(location=(7.4, -9.4, 3.6))
        cam = bpy.context.active_object
        direction = Vector((0.1, 0.0, 0.72)) - cam.location
        cam.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()
        cam.data.lens = 38.0
        bpy.context.scene.camera = cam

        sc = bpy.context.scene
        sc.render.engine = "CYCLES"
        sc.cycles.samples = 16
        sc.render.resolution_x = 1280
        sc.render.resolution_y = 640
        os.makedirs(os.path.dirname(PREVIEW_PNG), exist_ok=True)
        sc.render.filepath = PREVIEW_PNG
        bpy.ops.render.render(write_still=True)

    print("TRAFFIC_FLEET_DONE")


if __name__ == "__main__":
    main()
