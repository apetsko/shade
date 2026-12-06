"""
Parametric 3D-printable "Pebble" (Галька) enclosure generator for Shade LED controller.
Run with Blender 5.x headless:
  "/Applications/Blender.app/Contents/MacOS/Blender" --background --python case/generate_case.py

Outputs (in the same directory as this script, units = millimeters):
  - shade_base.stl   : Bottom shell with flat protected Li-Po bay, USB-C, switch & cable ports, M3 screw pockets
  - shade_shelf.stl  : Solid 1.8 mm protective barrier above Li-Po with mounts for Pro Mini & TP4056
  - shade_lid.stl    : Top pebble dome lid (print upside down, no supports) with TTP223 pocket, TP4056 vents & M3 bosses
"""

import math
import os
import sys
import bpy
import bmesh
from mathutils import Vector, Matrix

# ===================== PARAMETRIC DIMENSIONS (mm) =====================
# Outer Pebble Envelope (superellipse in XY with smooth-blended flat rear wall at +Y)
RX = 60.0               # Half-width X (total width = 120.0 mm)
RY = 50.0               # Half-depth Y
FLAT_Y = 43.0           # Flat rear face at +Y (total depth = 50 + 43 = 93.0 mm)
FLAT_BLEND_K = 2.8      # Smooth shoulder fillet radius into flat rear wall
SUPER_P = 2.6           # Superellipse exponent (smooth organic pebble)
WALL = 2.6              # Side wall thickness
FLOOR_Z = 2.4           # Solid flat bottom under Li-Po battery (zero protrusions!)

SPLIT_Z = 20.0          # Base / Lid split plane (all ports stay completely in base!)
TOTAL_H = 30.0          # Total assembled height (30.0 mm)
LID_LIP_H = 2.0         # Alignment lip extending down from lid
LID_CLEARANCE = 0.25    # Radial fit clearance for lip & shelf

# Li-Po Battery (actual 85 x 65 x 7 mm -> padded bay 88 x 68 x 8.2 mm, shifted -2 mm forward for rear wire space)
BAT_X = 88.0
BAT_Y = 68.0
BAT_H = 8.2
BAT_CY = -2.0           # Slight forward offset leaves extra room behind battery
BAT_TOP_Z = FLOOR_Z + BAT_H  # 10.6 mm

# Protective Divider Shelf (separates fragile Li-Po from electronics above)
SHELF_Z0 = BAT_TOP_Z         # 10.6 mm
SHELF_THICK = 1.8
SHELF_TOP_Z = SHELF_Z0 + SHELF_THICK  # 12.4 mm

# 4x M3x18 Screw Bosses (strictly OUTSIDE battery bay: 49.2 - 3.8 = 45.4 > 44.0!)
SCREW_POS = [(-49.2, -20.0), (49.2, -20.0), (-49.2, 20.0), (49.2, 20.0)]
BOSS_R = 3.8
M3_CLEAR_R = 1.7        # Ø3.4 mm through hole in base
M3_HEAD_R = 3.2         # Ø6.4 mm counterbore for M3 socket/pan head
M3_HEAD_DEPTH = 6.0     # Screw head seat at Z=6.0 -> M3x18 reaches Z=24.0 inside lid (flush bottom!)
M3_TAP_R = 1.38         # Ø2.76 mm self-tapping hole in lid (ideal for PLA/PETG M3)

# Rear Flat Wall Ports (all on Y = FLAT_Y = +43.0, inner wall at Y = 40.4)
# 1) TP4056 USB-C Charger (28 x 17.5 x 4.5 mm)
TP_X = -17.0
TP_LEN = 28.5
TP_WID = 18.0
USBC_W = 10.6
USBC_H = 5.4
USBC_ZC = SHELF_TOP_Z + 2.8  # 15.2 mm (PCB 1.2 + half USB-C 1.6)
LED_HOLE_X = -9.5
LED_HOLE_Z = 15.4
LED_HOLE_R = 1.15            # Ø2.3 mm charge indicator peephole

# 2) Slide Switch (flange 20 x 5 mm, two Ø2 mm holes @ 15 mm pitch, depth 4 mm + 3 mm pins)
SW_X = 9.0
SW_ZC = 15.5
SW_WIN_W = 9.6               # Center slider opening width (with 45° bridge-free top chamfers)
SW_WIN_H = 4.6               # Center slider opening height
SW_HOLE_PITCH = 15.0         # Center-to-center distance between M2 holes
SW_HOLE_R = 1.05             # Ø2.1 mm M2 mounting holes (use M2 screws + nuts inside)

# 3) Garland Cable Exit (top-open U-slot at split line + internal strain relief posts)
CABLE_X = 25.5
CABLE_W = 3.6
CABLE_Z0 = 16.4

# Arduino Pro Mini (35 x 20 x 4 mm -> cradle 37 x 22 mm on top of shelf)
PRO_X = -16.0
PRO_Y = -9.5
PRO_W = 37.0
PRO_D = 22.0

# TTP223 Touch Sensor (15 x 10 x 2.5-3 mm -> pocket 15.8 x 10.8 mm under top lid)
TTP_W = 15.8
TTP_D = 10.8
TTP_TOP_WALL = 1.0           # Thin 1.0 mm plastic over sensor for crisp touch sensitivity
TTP_WALL_H = 3.4             # Retention rim height inside lid

# TP4056 Cooling Vents on flat top plateau of lid (directly above TP4056 chip, safe for PLA!)
VENT_COUNT = 4
VENT_W = 11.5                # Slot width (X)
VENT_H = 1.8                 # Slot thickness (Y)
VENT_PITCH = 3.5             # Center-to-center Y spacing
VENT_Y0 = 19.5               # Starting Y (covers Y = 19.5..30.0 directly above TP4056)

SEGMENTS = 128               # Smooth perimeter resolution


# ===================== GEOMETRY HELPERS =====================
def clear_scene():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.unit_settings.system = 'METRIC'
    scene.unit_settings.scale_length = 0.001  # 1 Blender unit = 1 mm


def smooth_min(a, b, k):
    if k <= 0.0:
        return min(a, b)
    h = max(k - abs(a - b), 0.0) / k
    return min(a, b) - h * h * k * 0.25


def superellipse_ring(rx, ry, z, flat_y=None, n=SEGMENTS, p=SUPER_P, blend_k=FLAT_BLEND_K):
    pts = []
    for i in range(n):
        a = (2.0 * math.pi * i) / n
        ca, sa = math.cos(a), math.sin(a)
        x = math.copysign(abs(ca) ** (2.0 / p), ca) * rx
        y = math.copysign(abs(sa) ** (2.0 / p), sa) * ry
        if flat_y is not None:
            y = smooth_min(y, flat_y, blend_k)
        pts.append(Vector((x, y, z)))
    return pts


def create_loft_object(name, rings):
    """Build a closed, outward-normal watertight manifold mesh from stacked XY rings."""
    mesh = bpy.data.meshes.new(name)
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.collection.objects.link(obj)

    bm = bmesh.new()
    ring_verts = []
    for ring in rings:
        verts = [bm.verts.new(v) for v in ring]
        ring_verts.append(verts)

    n = len(ring_verts[0])
    for r in range(len(ring_verts) - 1):
        a = ring_verts[r]
        b = ring_verts[r + 1]
        for i in range(n):
            j = (i + 1) % n
            bm.faces.new((a[i], a[j], b[j], b[i]))

    bm.faces.new(list(reversed(ring_verts[0])))
    bm.faces.new(ring_verts[-1])

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(mesh)
    bm.free()
    return obj


def create_box(name, cx, cy, z0, sx, sy, sz):
    mesh = bpy.data.meshes.new(name)
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.collection.objects.link(obj)
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    for v in bm.verts:
        v.co.x = v.co.x * sx + cx
        v.co.y = v.co.y * sy + cy
        v.co.z = (v.co.z + 0.5) * sz + z0
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(mesh)
    bm.free()
    return obj


def create_rounded_box(name, cx, cy, z0, sx, sy, sz, rad, segs=8):
    rad = min(rad, sx * 0.49, sy * 0.49)
    hx = sx / 2.0 - rad
    hy = sy / 2.0 - rad
    corners = [(hx, hy, 0.0), (-hx, hy, math.pi / 2), (-hx, -hy, math.pi), (hx, -hy, 3 * math.pi / 2)]
    ring_bot = []
    ring_top = []
    for ox, oy, a0 in corners:
        for k in range(segs + 1):
            a = a0 + (math.pi / 2.0) * (k / segs)
            x = cx + ox + math.cos(a) * rad
            y = cy + oy + math.sin(a) * rad
            ring_bot.append(Vector((x, y, z0)))
            ring_top.append(Vector((x, y, z0 + sz)))
    return create_loft_object(name, [ring_bot, ring_top])


def create_cylinder(name, cx, cy, z0, r, h, segs=48, axis='Z'):
    mesh = bpy.data.meshes.new(name)
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.collection.objects.link(obj)
    bm = bmesh.new()
    bmesh.ops.create_cone(
        bm, cap_ends=True, cap_tris=False, segments=segs,
        radius1=r, radius2=r, depth=h
    )
    if axis == 'Z':
        mat = Matrix.Translation((cx, cy, z0 + h / 2.0))
    elif axis == 'Y':
        mat = Matrix.Translation((cx, cy, z0)) @ Matrix.Rotation(math.pi / 2.0, 4, 'X')
    elif axis == 'X':
        mat = Matrix.Translation((cx, cy, z0)) @ Matrix.Rotation(math.pi / 2.0, 4, 'Y')
    bmesh.ops.transform(bm, matrix=mat, verts=bm.verts)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(mesh)
    bm.free()
    return obj


def create_stadium_y(name, cx, cy, zc, w, h, depth_y, segs=16):
    """Horizontal stadium (rounded slot) extruded along Y (for USB-C cutouts)."""
    r = min(h / 2.0, w / 2.0)
    hx = max(0.0, w / 2.0 - r)
    pts_xz = []
    for k in range(segs + 1):
        a = -math.pi / 2.0 + math.pi * (k / segs)
        pts_xz.append((cx + hx + math.cos(a) * r, zc + math.sin(a) * r))
    for k in range(segs + 1):
        a = math.pi / 2.0 + math.pi * (k / segs)
        pts_xz.append((cx - hx + math.cos(a) * r, zc + math.sin(a) * r))

    y0 = cy - depth_y / 2.0
    y1 = cy + depth_y / 2.0
    r0 = [Vector((x, y0, z)) for x, z in pts_xz]
    r1 = [Vector((x, y1, z)) for x, z in pts_xz]
    return create_loft_object(name, [r0, r1])


def create_chamfered_cut_y(name, cx, cy, zc, w, h, top_ch, depth_y):
    """Rectangular Y-cutout with 45° top corner chamfers for clean bridge-free FDM printing."""
    hw = w / 2.0
    hh = h / 2.0
    ch = min(top_ch, hw * 0.6, hh * 0.8)
    pts_xz = [
        (cx - hw,      zc - hh),
        (cx + hw,      zc - hh),
        (cx + hw,      zc + hh - ch),
        (cx + hw - ch, zc + hh),
        (cx - hw + ch, zc + hh),
        (cx - hw,      zc + hh - ch),
    ]
    y0 = cy - depth_y / 2.0
    y1 = cy + depth_y / 2.0
    r0 = [Vector((x, y0, z)) for x, z in pts_xz]
    r1 = [Vector((x, y1, z)) for x, z in pts_xz]
    return create_loft_object(name, [r0, r1])


def boolean_op(target, tool, operation='DIFFERENCE', delete_tool=True):
    mod = target.modifiers.new(name='Bool', type='BOOLEAN')
    mod.operation = operation
    mod.object = tool
    for solver in ('MANIFOLD', 'EXACT'):
        try:
            mod.solver = solver
            break
        except TypeError:
            continue

    bpy.context.view_layer.objects.active = target
    bpy.ops.object.modifier_apply(modifier=mod.name)
    if delete_tool:
        bpy.data.objects.remove(tool, do_unlink=True)


def verify_ray_clear(obj, origin, direction, max_dist, label):
    """Verify a port or cutout is genuinely open all the way through."""
    bpy.context.view_layer.update()
    hit, loc, _norm, _idx = obj.ray_cast(Vector(origin), Vector(direction).normalized(), distance=max_dist)
    if hit:
        raise RuntimeError(f"Port check FAILED for {label}: hit mesh at {loc}")
    print(f"[PORT OK]  {label}")


def verify_solid_wall(obj, origin, direction, min_thick, label):
    """Verify there is solid plastic (no poke-through) where expected."""
    bpy.context.view_layer.update()
    hit, loc, _norm, _idx = obj.ray_cast(Vector(origin), Vector(direction).normalized(), distance=min_thick)
    if not hit:
        raise RuntimeError(f"Wall check FAILED for {label}: ray missed wall within {min_thick} mm")
    print(f"[WALL OK]  {label} (hit at dist={(loc - Vector(origin)).length:.2f} mm)")


def validate_and_export(obj, filepath):
    """Triangulate, validate watertight manifold geometry, and export binary STL."""
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    bmesh.ops.triangulate(bm, faces=bm.faces)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)

    non_manifold = [e for e in bm.edges if not e.is_manifold]
    boundary = [e for e in bm.edges if e.is_boundary]
    vol = bm.calc_volume(signed=True)

    xs = [v.co.x for v in bm.verts]
    ys = [v.co.y for v in bm.verts]
    zs = [v.co.z for v in bm.verts]
    dims = (max(xs) - min(xs), max(ys) - min(ys), max(zs) - min(zs))

    bm.to_mesh(obj.data)
    bm.free()
    obj.data.update()

    print(
        f"[VALIDATE] {obj.name:12s} | dims=({dims[0]:.2f} x {dims[1]:.2f} x {dims[2]:.2f} mm) "
        f"| vol={vol/1000.0:.2f} cm³ | non_manifold={len(non_manifold)} | boundary={len(boundary)}"
    )
    if non_manifold or boundary or vol <= 0:
        raise RuntimeError(
            f"Mesh {obj.name} failed watertight check! "
            f"non_manifold={len(non_manifold)}, boundary={len(boundary)}, vol={vol}"
        )

    bpy.ops.object.select_all(action='DESELECT')
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj
    bpy.ops.wm.stl_export(
        filepath=filepath,
        export_selected_objects=True,
        global_scale=1.0,
        ascii_format=False,
    )
    print(f"[EXPORTED] {filepath}")


# ===================== PART 1: BASE SHELL =====================
def build_base():
    # Outer profile from Z=0 to SPLIT_Z=20.0 with support-free ~42° bottom bevel (Z=0..4.8)
    profile = [
        (0.0,    -3.6),
        (1.0,    -2.5),
        (2.2,    -1.4),
        (3.5,    -0.5),
        (4.8,     0.0),
        (SPLIT_Z, 0.0),
    ]
    outer_rings = [superellipse_ring(RX + dr, RY + dr, z, flat_y=FLAT_Y + dr) for z, dr in profile]
    base = create_loft_object('shade_base', outer_rings)

    # Main upper cavity (from SHELF_Z0=10.6 up through SPLIT_Z+2)
    upper_cav = create_loft_object('upper_cav', [
        superellipse_ring(RX - WALL, RY - WALL, SHELF_Z0, flat_y=FLAT_Y - WALL),
        superellipse_ring(RX - WALL, RY - WALL, SPLIT_Z + 2.0, flat_y=FLAT_Y - WALL),
    ])
    boolean_op(base, upper_cav, 'DIFFERENCE')

    # Protected flat Li-Po battery bay (88 x 68 x 8.2 mm) shifted -2 mm forward, floor Z = 2.4 mm
    bat_cav = create_rounded_box(
        'bat_cav', 0.0, BAT_CY, FLOOR_Z, BAT_X, BAT_Y, SHELF_Z0 - FLOOR_Z + 1.0, rad=5.0, segs=10
    )
    boolean_op(base, bat_cav, 'DIFFERENCE')

    # Add 4 solid M3 screw bosses in base (strictly outside battery bay)
    for idx, (sx, sy) in enumerate(SCREW_POS):
        boss = create_cylinder(f'boss_{idx}', sx, sy, FLOOR_Z - 0.5, BOSS_R, SPLIT_Z - FLOOR_Z + 0.5)
        boolean_op(base, boss, 'UNION')

    # Internal cable strain-relief posts (labyrinth) inside rear right corner above shelf
    sr_ledge = create_box('sr_ledge', CABLE_X, FLAT_Y - WALL - 5.5, SHELF_Z0 - 0.5, 13.0, 12.0, SHELF_THICK + 0.5)
    post1 = create_cylinder('sr1', CABLE_X - 3.6, FLAT_Y - WALL - 4.0, SHELF_TOP_Z - 0.4, 1.8, 7.2, segs=24)
    post2 = create_cylinder('sr2', CABLE_X + 3.2, FLAT_Y - WALL - 8.0, SHELF_TOP_Z - 0.4, 1.8, 7.2, segs=24)
    boolean_op(base, sr_ledge, 'UNION')
    boolean_op(base, post1, 'UNION')
    boolean_op(base, post2, 'UNION')

    # Drill 4 M3 screw through-holes + bottom counterbores (heads sit flush inside base!)
    for idx, (sx, sy) in enumerate(SCREW_POS):
        thru = create_cylinder(f'm3_thru_{idx}', sx, sy, -1.0, M3_CLEAR_R, SPLIT_Z + 3.0)
        cbore = create_cylinder(f'm3_cbore_{idx}', sx, sy, -1.0, M3_HEAD_R, M3_HEAD_DEPTH + 1.0)
        boolean_op(base, thru, 'DIFFERENCE')
        boolean_op(base, cbore, 'DIFFERENCE')

    # --- REAR FLAT WALL CUTOUTS (Y = FLAT_Y = 43.0, inner = 40.4) ---
    # 1) USB-C port stadium cutout + outer relief pocket for chunky USB-C plug boot
    usbc_hole = create_stadium_y('usbc_hole', TP_X, FLAT_Y - WALL / 2.0, USBC_ZC, USBC_W, USBC_H, WALL + 8.0)
    usbc_relief = create_stadium_y('usbc_rel', TP_X, FLAT_Y + 0.6, USBC_ZC, USBC_W + 2.4, USBC_H + 1.8, 2.2)
    boolean_op(base, usbc_hole, 'DIFFERENCE')
    boolean_op(base, usbc_relief, 'DIFFERENCE')

    # Charge status LED peephole next to USB-C
    led_hole = create_cylinder('led_hole', LED_HOLE_X, FLAT_Y - WALL / 2.0, LED_HOLE_Z, LED_HOLE_R, WALL + 8.0, axis='Y')
    boolean_op(base, led_hole, 'DIFFERENCE')

    # 2) Slide Switch cutout (9.6 x 4.6 mm with 45° bridge-free top chamfers!) + two M2 holes (pitch 15.0 mm)
    sw_win = create_chamfered_cut_y('sw_win', SW_X, FLAT_Y - WALL / 2.0, SW_ZC, SW_WIN_W, SW_WIN_H, 1.2, WALL + 8.0)
    sw_h1 = create_cylinder('sw_h1', SW_X - SW_HOLE_PITCH / 2.0, FLAT_Y - WALL / 2.0, SW_ZC, SW_HOLE_R, WALL + 8.0, axis='Y')
    sw_h2 = create_cylinder('sw_h2', SW_X + SW_HOLE_PITCH / 2.0, FLAT_Y - WALL / 2.0, SW_ZC, SW_HOLE_R, WALL + 8.0, axis='Y')
    boolean_op(base, sw_win, 'DIFFERENCE')
    boolean_op(base, sw_h1, 'DIFFERENCE')
    boolean_op(base, sw_h2, 'DIFFERENCE')

    # 3) Garland Cable U-slot (open to top split line so cable drops right in!)
    cab_box = create_box('cab_box', CABLE_X, FLAT_Y - WALL / 2.0, CABLE_Z0 + CABLE_W / 2.0, CABLE_W, WALL + 8.0, SPLIT_Z - CABLE_Z0 + 3.0)
    cab_cyl = create_cylinder('cab_cyl', CABLE_X, FLAT_Y - WALL / 2.0, CABLE_Z0 + CABLE_W / 2.0, CABLE_W / 2.0, WALL + 8.0, axis='Y')
    boolean_op(base, cab_box, 'DIFFERENCE')
    boolean_op(base, cab_cyl, 'DIFFERENCE')

    # Automated verification: ports open + front battery wall solid at bottom bevel
    verify_ray_clear(base, (TP_X, FLAT_Y + 4.0, USBC_ZC), (0, -1, 0), 10.0, "USB-C port")
    verify_ray_clear(base, (LED_HOLE_X, FLAT_Y + 4.0, LED_HOLE_Z), (0, -1, 0), 10.0, "Charge LED hole")
    verify_ray_clear(base, (SW_X, FLAT_Y + 4.0, SW_ZC), (0, -1, 0), 10.0, "Switch window")
    verify_ray_clear(base, (SW_X - SW_HOLE_PITCH / 2.0, FLAT_Y + 4.0, SW_ZC), (0, -1, 0), 10.0, "Switch M2 hole L")
    verify_ray_clear(base, (SW_X + SW_HOLE_PITCH / 2.0, FLAT_Y + 4.0, SW_ZC), (0, -1, 0), 10.0, "Switch M2 hole R")
    verify_ray_clear(base, (CABLE_X, FLAT_Y + 4.0, CABLE_Z0 + CABLE_W / 2.0), (0, -1, 0), 10.0, "Garland cable slot")
    verify_solid_wall(base, (38.0, -31.0, FLOOR_Z + 0.5), (1, -1, 0), 25.0, "Front-right Li-Po corner wall")
    verify_solid_wall(base, (-38.0, -31.0, FLOOR_Z + 0.5), (-1, -1, 0), 25.0, "Front-left Li-Po corner wall")

    return base


# ===================== PART 2: PROTECTIVE DIVIDER SHELF =====================
def build_shelf():
    gap = WALL + LID_CLEARANCE + 0.15
    shelf = create_loft_object('shade_shelf', [
        superellipse_ring(RX - gap, RY - gap, 0.0, flat_y=FLAT_Y - gap),
        superellipse_ring(RX - gap, RY - gap, SHELF_THICK, flat_y=FLAT_Y - gap),
    ])

    # Open-corner cutouts around the 4 screw bosses (no thin fragile plastic wisps!)
    for idx, (sx, sy) in enumerate(SCREW_POS):
        cut_c = create_cylinder(f'sh_boss_c_{idx}', sx, sy, -1.0, BOSS_R + 0.55, SHELF_THICK + 3.0)
        # Open outward toward X edge cleanly so there are zero thin slivers
        out_x = sx + (5.0 if sx > 0 else -5.0)
        cut_b = create_box(f'sh_boss_b_{idx}', out_x, sy, -1.0, 10.0, (BOSS_R + 0.55) * 2.0, SHELF_THICK + 3.0)
        boolean_op(shelf, cut_c, 'DIFFERENCE')
        boolean_op(shelf, cut_b, 'DIFFERENCE')

    # Relief notch for strain-relief ledge at X=CABLE_X
    sr_cut = create_box('sh_sr_cut', CABLE_X, FLAT_Y - WALL - 5.5, -1.0, 14.0, 13.0, SHELF_THICK + 3.0)
    boolean_op(shelf, sr_cut, 'DIFFERENCE')

    # Rounded wire pass-through slot for battery leads (near TP4056 B+/B-, X=-34, Y=+20)
    wire_slot = create_rounded_box('wire_slot', -34.0, 20.0, -1.0, 7.0, 14.0, SHELF_THICK + 3.0, rad=3.0, segs=8)
    boolean_op(shelf, wire_slot, 'DIFFERENCE')

    # On-top cradle rims
    rim_h = 2.2
    rim_t = 1.6

    # 1) TP4056 cradle with strong rear backstop
    tp_y_front = FLAT_Y - WALL - 0.5
    tp_y_back = tp_y_front - TP_LEN
    tp_cy = (tp_y_front + tp_y_back) / 2.0
    tp_l = create_box('tp_l', TP_X - TP_WID / 2.0 - rim_t / 2.0, tp_cy, SHELF_THICK - 0.3, rim_t, TP_LEN, rim_h + 0.3)
    tp_r = create_box('tp_r', TP_X + TP_WID / 2.0 + rim_t / 2.0, tp_cy, SHELF_THICK - 0.3, rim_t, TP_LEN, rim_h + 0.3)
    tp_back = create_box('tp_back', TP_X, tp_y_back - rim_t / 2.0, SHELF_THICK - 0.3, TP_WID + 2 * rim_t, rim_t + 0.6, rim_h + 0.8)
    for part in (tp_l, tp_r, tp_back):
        boolean_op(shelf, part, 'UNION')

    # 2) Arduino Pro Mini cradle (37 x 22 mm)
    p_l = create_box('pro_l', PRO_X - PRO_W / 2.0 - rim_t / 2.0, PRO_Y, SHELF_THICK - 0.3, rim_t, PRO_D - 4.0, rim_h + 0.3)
    p_r = create_box('pro_r', PRO_X + PRO_W / 2.0 + rim_t / 2.0, PRO_Y, SHELF_THICK - 0.3, rim_t, PRO_D - 4.0, rim_h + 0.3)
    p_f = create_box('pro_f', PRO_X, PRO_Y - PRO_D / 2.0 - rim_t / 2.0, SHELF_THICK - 0.3, PRO_W - 8.0, rim_t, rim_h + 0.3)
    p_b = create_box('pro_b', PRO_X, PRO_Y + PRO_D / 2.0 + rim_t / 2.0, SHELF_THICK - 0.3, PRO_W - 8.0, rim_t, rim_h + 0.3)
    for part in (p_l, p_r, p_f, p_b):
        boolean_op(shelf, part, 'UNION')

    return shelf


# ===================== PART 3: TOP PEBBLE LID =====================
def build_lid():
    # Vertical lower skirt 20.0..22.6 mm, then smooth support-free ~45° pebble dome 22.6..30.0 mm
    lid_profile = [
        (SPLIT_Z,        0.0),
        (SPLIT_Z + 2.6,  0.0),
        (SPLIT_Z + 4.0, -0.55),
        (SPLIT_Z + 5.6, -1.65),
        (SPLIT_Z + 7.2, -3.20),
        (SPLIT_Z + 8.7, -5.20),
        (TOTAL_H,       -7.40),
    ]
    outer_rings = [superellipse_ring(RX + dr, RY + dr, z, flat_y=FLAT_Y + dr) for z, dr in lid_profile]
    lid = create_loft_object('shade_lid', outer_rings)

    # Mask volume slightly inset from outer dome (starts at SPLIT_Z - 1.0 to avoid coplanar boolean faces)
    mask_rings = [superellipse_ring(RX - 0.4, RY - 0.4, SPLIT_Z - 1.0, flat_y=FLAT_Y - 0.4)] + [
        superellipse_ring(RX + dr - 0.4, RY + dr - 0.4, min(z, TOTAL_H - 0.6), flat_y=FLAT_Y + dr - 0.4)
        for z, dr in lid_profile
    ]
    boss_mask = create_loft_object('boss_mask', mask_rings)

    # Hollow out interior, leaving 2.4 mm roof thickness (Z_ceiling = 27.6 mm)
    inner_profile = [
        (SPLIT_Z - 1.0,  0.0),
        (SPLIT_Z + 2.6,  0.0),
        (SPLIT_Z + 4.4, -0.8),
        (SPLIT_Z + 6.0, -2.0),
        (TOTAL_H - 2.4, -4.4),
    ]
    inner_rings = [
        superellipse_ring(RX - WALL + dr, RY - WALL + dr, z, flat_y=FLAT_Y - WALL + dr)
        for z, dr in inner_profile
    ]
    lid_cav = create_loft_object('lid_cav', inner_rings)
    boolean_op(lid, lid_cav, 'DIFFERENCE')

    # Add inner alignment lip extending 2.0 mm below SPLIT_Z
    lip_outer_inset = WALL + LID_CLEARANCE
    lip_inner_inset = lip_outer_inset + 1.4
    lip_outer = create_loft_object('lip_o', [
        superellipse_ring(RX - lip_outer_inset, RY - lip_outer_inset, SPLIT_Z - LID_LIP_H, flat_y=FLAT_Y - lip_outer_inset),
        superellipse_ring(RX - lip_outer_inset, RY - lip_outer_inset, SPLIT_Z + 0.8, flat_y=FLAT_Y - lip_outer_inset),
    ])
    lip_inner = create_loft_object('lip_i', [
        superellipse_ring(RX - lip_inner_inset, RY - lip_inner_inset, SPLIT_Z - LID_LIP_H - 1.0, flat_y=FLAT_Y - lip_inner_inset),
        superellipse_ring(RX - lip_inner_inset, RY - lip_inner_inset, SPLIT_Z + 1.8, flat_y=FLAT_Y - lip_inner_inset),
    ])
    boolean_op(lip_outer, lip_inner, 'DIFFERENCE')

    for idx, (sx, sy) in enumerate(SCREW_POS):
        trim = create_cylinder(f'lip_trim_{idx}', sx, sy, SPLIT_Z - LID_LIP_H - 1.0, BOSS_R + 0.6, LID_LIP_H + 3.0)
        boolean_op(lip_outer, trim, 'DIFFERENCE')
    rear_trim = create_box('lip_rear_trim', 4.0, FLAT_Y - WALL, SPLIT_Z - LID_LIP_H - 1.0, 58.0, 6.0, LID_LIP_H + 3.0)
    boolean_op(lip_outer, rear_trim, 'DIFFERENCE')
    boolean_op(lid, lip_outer, 'UNION')

    # Add 4 M3 self-tapping bosses inside lid, cleanly clipped to boss_mask so ZERO poke-through!
    for idx, (sx, sy) in enumerate(SCREW_POS):
        boss = create_cylinder(f'lid_boss_{idx}', sx, sy, SPLIT_Z, BOSS_R, 8.2)
        boolean_op(boss, boss_mask, 'INTERSECT', delete_tool=False)
        boolean_op(lid, boss, 'UNION')
    bpy.data.objects.remove(boss_mask, do_unlink=True)

    # Drill 4 M3 self-tapping pilot holes (Ø2.76 mm, depth 5.5 mm up from SPLIT_Z -> Z=25.5)
    for idx, (sx, sy) in enumerate(SCREW_POS):
        tap = create_cylinder(f'lid_tap_{idx}', sx, sy, SPLIT_Z - 0.5, M3_TAP_R, 6.0)
        boolean_op(lid, tap, 'DIFFERENCE')
        bpy.context.view_layer.update()
        hit, loc, _, _ = lid.ray_cast(Vector((sx + 2.5, sy, SPLIT_Z - 3.0)), Vector((0, 0, 1)), distance=5.0)
        if not hit or abs(loc.z - SPLIT_Z) > 0.25:
            raise RuntimeError(f"Lid boss #{idx} at ({sx},{sy}) failed height check: hit={hit}, loc={loc}")
        print(f"[BOSS OK]  lid_boss_{idx} @ ({sx}, {sy}) face Z={loc.z:.2f}")

    # --- TTP223 TOUCH SENSOR POCKET (centered at X=0, Y=0) ---
    ttp_roof_z = TOTAL_H - TTP_TOP_WALL  # 29.0 mm (1.0 mm plastic above sensor)
    ttp_recess = create_box('ttp_recess', 0.0, 0.0, TOTAL_H - 3.0, TTP_W, TTP_D, ttp_roof_z - (TOTAL_H - 3.0))
    boolean_op(lid, ttp_recess, 'DIFFERENCE')

    collar_t = 1.6
    collar_z0 = ttp_roof_z - TTP_WALL_H  # 25.6 mm
    collar_o = create_box('ttp_col_o', 0.0, 0.0, collar_z0, TTP_W + 2 * collar_t, TTP_D + 2 * collar_t, TOTAL_H - 1.8 - collar_z0)
    collar_i = create_box('ttp_col_i', 0.0, 0.0, collar_z0 - 1.0, TTP_W, TTP_D, TOTAL_H - 1.0 - collar_z0)
    collar_slot = create_box('ttp_slot', -(TTP_W / 2.0 + collar_t / 2.0), 0.0, collar_z0 - 0.5, collar_t + 2.0, 6.0, TTP_WALL_H + 0.5)
    boolean_op(collar_o, collar_i, 'DIFFERENCE')
    boolean_op(collar_o, collar_slot, 'DIFFERENCE')
    boolean_op(lid, collar_o, 'UNION')

    # Subtle tactile ring on outer top surface (0.4 mm deep, Ø14 mm outer, Ø11.6 mm inner)
    ring_o = create_cylinder('ring_o', 0.0, 0.0, TOTAL_H - 0.4, 7.0, 1.0, segs=64)
    ring_i = create_cylinder('ring_i', 0.0, 0.0, TOTAL_H - 0.6, 5.8, 1.4, segs=64)
    boolean_op(ring_o, ring_i, 'DIFFERENCE')
    boolean_op(lid, ring_o, 'DIFFERENCE')

    # --- TP4056 COOLING VENT SLOTS (4 slim pill slots directly above TP4056 chip, PLA-safe!) ---
    for i in range(VENT_COUNT):
        vy = VENT_Y0 + i * VENT_PITCH
        vent = create_rounded_box(f'vent_{i}', TP_X, vy, TOTAL_H - 4.5, VENT_W, VENT_H, 6.0, rad=VENT_H * 0.48, segs=6)
        boolean_op(lid, vent, 'DIFFERENCE')
        verify_ray_clear(lid, (TP_X, vy, TOTAL_H + 2.0), (0, 0, -1), 8.0, f"TP4056 vent slot #{i+1}")

    # 2 gentle shelf-hold-down pins inside lid (keep protective shelf snug without rattle)
    for idx, (px, py) in enumerate([(28.0, -21.0), (-34.0, -25.0)]):
        pin_h = (TOTAL_H - 2.0) - (SHELF_TOP_Z + 0.25)
        pin = create_cylinder(f'hold_pin_{idx}', px, py, SHELF_TOP_Z + 0.25, 2.0, pin_h, segs=24)
        boolean_op(lid, pin, 'UNION')

    return lid


def orient_lid_for_printing(lid):
    """Flip lid upside down (flat top face on Z=0) for zero-support FDM printing."""
    bm = bmesh.new()
    bm.from_mesh(lid.data)
    bmesh.ops.transform(bm, matrix=Matrix.Rotation(math.pi, 4, 'X'), verts=bm.verts)
    min_z = min(v.co.z for v in bm.verts)
    bmesh.ops.transform(bm, matrix=Matrix.Translation((0.0, 0.0, -min_z)), verts=bm.verts)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(lid.data)
    bm.free()
    lid.data.update()


def render_previews(base, shelf, lid_assembled, lid_print, out_dir_png):
    """Render two verification images: exploded 3/4 view + lid interior view."""
    def make_mat(name, rgba):
        m = bpy.data.materials.new(name)
        m.diffuse_color = rgba
        return m

    base.data.materials.append(make_mat('BaseMat', (0.85, 0.82, 0.76, 1.0)))
    shelf.data.materials.append(make_mat('ShelfMat', (0.35, 0.56, 0.72, 1.0)))
    lid_assembled.data.materials.append(make_mat('LidMat', (0.93, 0.91, 0.87, 1.0)))
    lid_print.data.materials.append(make_mat('LidPrintMat', (0.93, 0.91, 0.87, 1.0)))

    cam_data = bpy.data.cameras.new('Cam')
    cam_data.lens = 55
    cam = bpy.data.objects.new('Cam', cam_data)
    bpy.context.collection.objects.link(cam)
    bpy.context.scene.camera = cam

    scene = bpy.context.scene
    scene.render.engine = 'BLENDER_WORKBENCH'
    scene.display.shading.light = 'STUDIO'
    scene.display.shading.color_type = 'MATERIAL'
    scene.display.shading.show_cavity = True
    scene.render.resolution_x = 1200
    scene.render.resolution_y = 820
    scene.world = bpy.data.worlds.new('World')
    scene.world.color = (0.14, 0.16, 0.20)

    # View 1: Exploded 3/4 rear view (shows ports, chamfered switch cut, open-corner shelf, TP4056 lid vents)
    lid_print.hide_render = True
    base.location = (0, 0, 0)
    shelf.location = (0, 0, SHELF_Z0 + 19.0)
    lid_assembled.location = (0, 0, 40.0)

    cam.location = (128.0, 162.0, 122.0)
    cam.rotation_euler = (Vector((0.0, 0.0, 36.0)) - cam.location).to_track_quat('-Z', 'Y').to_euler()
    p1 = os.path.join(out_dir_png, 'pebble_exploded.png')
    scene.render.filepath = p1
    bpy.ops.render.render(write_still=True)
    print(f"[PREVIEW]  {p1}")

    # View 2: Lid upside-down (print orientation, showing TTP223 pocket, TP4056 vents, M3 bosses)
    base.hide_render = True
    shelf.hide_render = True
    lid_assembled.hide_render = True
    lid_print.hide_render = False
    lid_print.location = (0, 0, 0)

    cam.location = (95.0, -120.0, 125.0)
    cam.rotation_euler = (Vector((0.0, 0.0, 6.0)) - cam.location).to_track_quat('-Z', 'Y').to_euler()
    p2 = os.path.join(out_dir_png, 'pebble_lid_inside.png')
    scene.render.filepath = p2
    bpy.ops.render.render(write_still=True)
    print(f"[PREVIEW]  {p2}")


def main():
    out_dir = os.path.dirname(os.path.abspath(__file__))
    preview_dir = None
    if '--' in sys.argv:
        extra = sys.argv[sys.argv.index('--') + 1:]
        if extra:
            preview_dir = extra[0]

    clear_scene()

    print("Building Pebble enclosure parts...")
    base = build_base()
    shelf = build_shelf()
    lid = build_lid()

    lid_assembled = None
    if preview_dir:
        lid_assembled = lid.copy()
        lid_assembled.data = lid.data.copy()
        bpy.context.collection.objects.link(lid_assembled)

    orient_lid_for_printing(lid)

    validate_and_export(base, os.path.join(out_dir, 'shade_base.stl'))
    validate_and_export(shelf, os.path.join(out_dir, 'shade_shelf.stl'))
    validate_and_export(lid, os.path.join(out_dir, 'shade_lid.stl'))

    if preview_dir and lid_assembled:
        render_previews(base, shelf, lid_assembled, lid, preview_dir)

    print("All STL parts built and validated successfully!")


if __name__ == '__main__':
    main()
