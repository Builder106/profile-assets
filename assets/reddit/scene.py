"""Blender scene: SQUID_INK level-2 order book (IMC Prosperity round 2).

Run:
    Blender -b --factory-startup --python scene.py -- \
        <prices.csv> <trades.csv> <out.png> <width> <samples>
"""

import csv
import sys

import bmesh
import bpy
from mathutils import Matrix, Vector

argv = sys.argv[sys.argv.index("--") + 1 :]
PRICES, TRADES, OUT = argv[0], argv[1], argv[2]
WIDTH, SAMPLES = int(argv[3]), int(argv[4])
PRODUCT = "SQUID_INK"

DX = 0.025  # world units per snapshot
DY = 0.24  # world units per price tick
P0 = 1870.0  # price at y = 0
TRADE_Z = 0.62  # height of the mid line and the trade beads
SMOOTH = 21  # rolling mean window for the mid price, in snapshots

# Camera: offset past the last snapshot, look-at distance, lens, f-stop,
# focus distance behind the last snapshot, and lens shift.
CAM_BACK, CAM_SIDE, CAM_UP = 2.2, -0.6, 2.5
CAM_LOOK, CAM_LENS, CAM_FSTOP, CAM_FOCUS = 9.0, 22.0, 2.8, 4.0
CAM_SHIFT_X = 0.22

GREEN = (0.04, 0.92, 0.26)
BLUE = (0.04, 0.52, 1.0)


def height(vol):
    return 0.03 + 0.022 * vol**0.85


def emission_mat(name, build):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    build(nt, out)
    return m


def glow(color, strength):
    def build(nt, out):
        e = nt.nodes.new("ShaderNodeEmission")
        e.inputs[0].default_value = color
        e.inputs[1].default_value = strength
        nt.links.new(e.outputs[0], out.inputs[0])

    return build


def book_shader(nt, out):
    n = nt.nodes.new
    attr = n("ShaderNodeAttribute")
    attr.attribute_name = "col"

    geo = n("ShaderNodeNewGeometry")
    sep = n("ShaderNodeSeparateXYZ")
    nt.links.new(geo.outputs["Normal"], sep.inputs[0])

    # top faces glow, side faces stay dark glass
    top = n("ShaderNodeMath")
    top.operation = "POWER"
    top.inputs[1].default_value = 6
    nt.links.new(sep.outputs["Z"], top.inputs[0])

    strength = n("ShaderNodeMapRange")
    strength.inputs["To Min"].default_value = 0.015
    strength.inputs["To Max"].default_value = 9.0
    nt.links.new(top.outputs[0], strength.inputs["Value"])

    # fade with distance from camera so time recedes into the dark
    cam = n("ShaderNodeCameraData")
    fade = n("ShaderNodeMapRange")
    fade.inputs["From Min"].default_value = 3
    fade.inputs["From Max"].default_value = 26
    fade.inputs["To Min"].default_value = 1.0
    fade.inputs["To Max"].default_value = 0.04
    nt.links.new(cam.outputs["View Distance"], fade.inputs["Value"])

    mul = n("ShaderNodeMath")
    mul.operation = "MULTIPLY"
    nt.links.new(strength.outputs[0], mul.inputs[0])
    nt.links.new(fade.outputs[0], mul.inputs[1])

    bsdf = n("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Base Color"].default_value = (0.01, 0.012, 0.016, 1)
    bsdf.inputs["Roughness"].default_value = 0.08
    nt.links.new(attr.outputs["Color"], bsdf.inputs["Emission Color"])
    nt.links.new(mul.outputs[0], bsdf.inputs["Emission Strength"])
    nt.links.new(bsdf.outputs[0], out.inputs[0])


with open(PRICES) as f:
    rows = [r for r in csv.DictReader(f, delimiter=";") if r["product"] == PRODUCT]
rows.sort(key=lambda r: int(r["timestamp"]))
t_index = {int(r["timestamp"]): i for i, r in enumerate(rows)}

bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene

# ---------- order book blocks ----------
verts, faces, cols = [], [], []


def box(x, y, h, w, d, col):
    b = len(verts)
    for dz in (0, h):
        for dx, dy in ((-w, -d), (w, -d), (w, d), (-w, d)):
            verts.append((x + dx, y + dy, dz))
            cols.append(col)
    faces.extend(
        [
            (b, b + 3, b + 2, b + 1),
            (b + 4, b + 5, b + 6, b + 7),
            (b, b + 1, b + 5, b + 4),
            (b + 1, b + 2, b + 6, b + 5),
            (b + 2, b + 3, b + 7, b + 6),
            (b + 3, b, b + 4, b + 7),
        ]
    )


mid_pts = []
for i, r in enumerate(rows):
    x = i * DX
    for side, base in (("bid", GREEN), ("ask", BLUE)):
        for lvl in (1, 2, 3):
            p, v = r[f"{side}_price_{lvl}"], r[f"{side}_volume_{lvl}"]
            if not p:
                continue
            vol = abs(int(v))
            level_glow = 1.0 / lvl**0.6  # inside quotes glow hardest
            col = (*(c * level_glow for c in base), 1.0)
            box(x, (float(p) - P0) * DY, height(vol), DX * 0.34, DY * 0.42, col)
    mid_pts.append((x, (float(r["mid_price"]) - P0) * DY, TRADE_Z))

# smooth the mid price so it reads as a trend, not the bid/ask zigzag
ys = [p[1] for p in mid_pts]
half = SMOOTH // 2


def window_mean(i):
    lo, hi = max(0, i - half), i + half + 1
    return sum(ys[lo:hi]) / len(ys[lo:hi])


mid_pts = [(x, window_mean(i), z) for i, (x, _, z) in enumerate(mid_pts)]

mesh = bpy.data.meshes.new("book")
mesh.from_pydata(verts, [], faces)
color_attr = mesh.color_attributes.new("col", "FLOAT_COLOR", "POINT")
color_attr.data.foreach_set("color", [c for col in cols for c in col])
book = bpy.data.objects.new("book", mesh)
scene.collection.objects.link(book)
book.data.materials.append(emission_mat("book", book_shader))

# ---------- mid price thread ----------
curve = bpy.data.curves.new("mid", "CURVE")
curve.dimensions = "3D"
curve.bevel_depth = 0.006
curve.bevel_resolution = 3
spline = curve.splines.new("POLY")
spline.points.add(len(mid_pts) - 1)
for pt, (x, y, z) in zip(spline.points, mid_pts, strict=True):
    pt.co = (x, y, z, 1)
mid = bpy.data.objects.new("mid", curve)
scene.collection.objects.link(mid)
mid.data.materials.append(emission_mat("mid", glow((1.0, 0.55, 0.18, 1), 2.2)))

# ---------- every trade as a bead ----------
bm = bmesh.new()
with open(TRADES) as f:
    for r in csv.DictReader(f, delimiter=";"):
        if r["symbol"] != PRODUCT or int(r["timestamp"]) not in t_index:
            continue
        x = t_index[int(r["timestamp"])] * DX
        y = (float(r["price"]) - P0) * DY
        rad = 0.010 + 0.007 * int(r["quantity"]) ** 0.5
        bmesh.ops.create_icosphere(
            bm,
            subdivisions=2,
            radius=rad,
            matrix=Matrix.Translation((x, y, TRADE_Z)),
        )
trade_mesh = bpy.data.meshes.new("trades")
bm.to_mesh(trade_mesh)
bm.free()
trades = bpy.data.objects.new("trades", trade_mesh)
scene.collection.objects.link(trades)
trades.data.materials.append(emission_mat("trades", glow((1.0, 0.62, 0.26, 1), 3.0)))

# ---------- floor ----------
bpy.ops.mesh.primitive_plane_add(size=400, location=(12, 0, 0))
floor = bpy.context.active_object
floor_mat = bpy.data.materials.new("floor")
floor_mat.use_nodes = True
floor_bsdf = floor_mat.node_tree.nodes["Principled BSDF"]
floor_bsdf.inputs["Base Color"].default_value = (0.004, 0.005, 0.007, 1)
floor_bsdf.inputs["Roughness"].default_value = 0.12
floor.data.materials.append(floor_mat)

# ---------- world and light ----------
world = bpy.data.worlds.new("w")
scene.world = world
world.use_nodes = True
world.node_tree.nodes["Background"].inputs[0].default_value = (0.004, 0.006, 0.009, 1)

rim_data = bpy.data.lights.new("rim", "AREA")
rim_data.energy = 0
rim_data.size = 20
rim_data.color = (0.75, 0.85, 1.0)
rim = bpy.data.objects.new("rim", rim_data)
scene.collection.objects.link(rim)
rim.location = (8, 18, 10)
rim.visible_glossy = False
rim.rotation_euler = (Vector((12, 0, 0)) - rim.location).to_track_quat("-Z", "Y").to_euler()

# ---------- camera ----------
# Sits past the latest snapshot and looks back down the time axis, so price
# moves read as bends in a river that recedes to the horizon.
end_x = mid_pts[-1][0]


def mid_at(x):
    return mid_pts[min(len(mid_pts) - 1, max(0, round(x / DX)))][1]


cam_data = bpy.data.cameras.new("cam")
cam_data.lens = CAM_LENS
cam = bpy.data.objects.new("cam", cam_data)
scene.collection.objects.link(cam)
cam.location = (end_x + CAM_BACK, mid_at(end_x) + CAM_SIDE, CAM_UP)
target = Vector((end_x - CAM_LOOK, mid_at(end_x - CAM_LOOK), 0.0))
cam.rotation_euler = (target - cam.location).to_track_quat("-Z", "Y").to_euler()
cam_data.dof.use_dof = True
focus_x = end_x - CAM_FOCUS
cam_data.dof.focus_distance = (Vector((focus_x, mid_at(focus_x), 0.1)) - cam.location).length
cam_data.dof.aperture_fstop = CAM_FSTOP
cam_data.shift_x = CAM_SHIFT_X
scene.camera = cam

# ---------- render ----------
scene.render.engine = "CYCLES"
prefs = bpy.context.preferences.addons["cycles"].preferences
prefs.compute_device_type = "METAL"
prefs.get_devices()
for device in prefs.devices:
    device.use = True
scene.cycles.device = "GPU"
scene.cycles.samples = SAMPLES
scene.cycles.use_denoising = True
scene.render.resolution_x = WIDTH
scene.render.resolution_y = WIDTH // 3
scene.view_settings.view_transform = "AgX"
scene.view_settings.look = "AgX - Punchy"
scene.render.filepath = OUT
scene.render.image_settings.file_format = "PNG"
scene.render.image_settings.color_depth = "16"
bpy.ops.render.render(write_still=True)
