"""Blender scene: SQUID_INK L2 order book (IMC Prosperity round 2) as a lit landscape.

Run: Blender -b --python scene.py -- <prices.csv> <trades.csv> <out.png> <width> <samples>
"""
import csv, math, sys
import bpy, bmesh
from mathutils import Matrix, Vector

argv = sys.argv[sys.argv.index("--") + 1:]
PRICES, TRADES, OUT, WIDTH, SAMPLES = argv[0], argv[1], argv[2], int(argv[3]), int(argv[4])
PRODUCT = "SQUID_INK"

import os
DX = 0.025                                   # world units per snapshot
DY = float(os.environ.get("DY", "0.24"))    # world units per price tick
P0 = 1870.0         # price at y = 0
HSCALE = float(os.environ.get("HSCALE", "1"))  # block height multiplier

def height(vol):
    return HSCALE * (0.03 + 0.022 * vol ** 0.85)

rows = [r for r in csv.DictReader(open(PRICES), delimiter=";") if r["product"] == PRODUCT]
rows.sort(key=lambda r: int(r["timestamp"]))
t_index = {int(r["timestamp"]): i for i, r in enumerate(rows)}

bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene

# ---------- order book blocks ----------
verts, faces, cols = [], [], []
GREEN = (0.04, 0.92, 0.26)
BLUE = (0.04, 0.52, 1.0)

def box(x, y, h, w, d, col):
    b = len(verts)
    for dz in (0, h):
        for dx, dy in ((-w, -d), (w, -d), (w, d), (-w, d)):
            verts.append((x + dx, y + dy, dz))
            cols.append(col)
    faces.extend([(b, b + 3, b + 2, b + 1), (b + 4, b + 5, b + 6, b + 7),
                  (b, b + 1, b + 5, b + 4), (b + 1, b + 2, b + 6, b + 5),
                  (b + 2, b + 3, b + 7, b + 6), (b + 3, b, b + 4, b + 7)])

mid_pts = []
for i, r in enumerate(rows):
    x = i * DX
    for side, base in (("bid", GREEN), ("ask", BLUE)):
        for lvl in (1, 2, 3):
            p, v = r[f"{side}_price_{lvl}"], r[f"{side}_volume_{lvl}"]
            if not p:
                continue
            vol = abs(int(v))
            glow = 1.0 / lvl ** 0.6          # inside quotes glow hardest
            col = tuple(c * glow for c in base) + (1.0,)
            box(x, (float(p) - P0) * DY, height(vol), DX * 0.34, DY * 0.42, col)
    mid_pts.append((x, (float(r["mid_price"]) - P0) * DY, 0.62 * HSCALE))

W_SMOOTH = 21  # rolling mean of the mid price, in snapshots
ys = [p[1] for p in mid_pts]
mid_pts = [(x, sum(ys[max(0, i - W_SMOOTH // 2):i + W_SMOOTH // 2 + 1]) / len(ys[max(0, i - W_SMOOTH // 2):i + W_SMOOTH // 2 + 1]), z)
           for i, (x, _, z) in enumerate(mid_pts)]

mesh = bpy.data.meshes.new("book")
mesh.from_pydata(verts, [], faces)
attr = mesh.color_attributes.new("col", "FLOAT_COLOR", "POINT")
attr.data.foreach_set("color", [c for col in cols for c in col])
book = bpy.data.objects.new("book", mesh)
scene.collection.objects.link(book)

def emission_mat(name, build):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    build(nt, out)
    return m

def book_shader(nt, out):
    n = nt.nodes.new
    a = n("ShaderNodeAttribute"); a.attribute_name = "col"
    geo = n("ShaderNodeNewGeometry")
    sep = n("ShaderNodeSeparateXYZ")
    nt.links.new(geo.outputs["Normal"], sep.inputs[0])
    # top faces glow, side faces stay dark glass
    top = n("ShaderNodeMath"); top.operation = "POWER"; top.inputs[1].default_value = 6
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
    mul = n("ShaderNodeMath"); mul.operation = "MULTIPLY"
    nt.links.new(strength.outputs[0], mul.inputs[0]); nt.links.new(fade.outputs[0], mul.inputs[1])
    bsdf = n("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Base Color"].default_value = (0.01, 0.012, 0.016, 1)
    bsdf.inputs["Roughness"].default_value = 0.08
    nt.links.new(a.outputs["Color"], bsdf.inputs["Emission Color"])
    nt.links.new(mul.outputs[0], bsdf.inputs["Emission Strength"])
    nt.links.new(bsdf.outputs[0], out.inputs[0])

book.data.materials.append(emission_mat("book", book_shader))

def glow(color, strength):
    def build(nt, out):
        e = nt.nodes.new("ShaderNodeEmission")
        e.inputs[0].default_value = color
        e.inputs[1].default_value = strength
        nt.links.new(e.outputs[0], out.inputs[0])
    return build

# ---------- mid price thread ----------
cd = bpy.data.curves.new("mid", "CURVE"); cd.dimensions = "3D"
cd.bevel_depth = 0.006; cd.bevel_resolution = 3
sp = cd.splines.new("POLY"); sp.points.add(len(mid_pts) - 1)
for pt, (x, y, z) in zip(sp.points, mid_pts):
    pt.co = (x, y, z, 1)
mid = bpy.data.objects.new("mid", cd); scene.collection.objects.link(mid)
mid.data.materials.append(emission_mat("mid", glow((1.0, 0.55, 0.18, 1), 2.2)))

# ---------- every trade as a bead ----------
bm = bmesh.new()
for r in csv.DictReader(open(TRADES), delimiter=";"):
    if r["symbol"] != PRODUCT or int(r["timestamp"]) not in t_index:
        continue
    x = t_index[int(r["timestamp"])] * DX
    y = (float(r["price"]) - P0) * DY
    rad = 0.010 + 0.007 * int(r["quantity"]) ** 0.5
    bmesh.ops.create_icosphere(bm, subdivisions=2, radius=rad,
                               matrix=Matrix.Translation((x, y, 0.62 * HSCALE)))
tm = bpy.data.meshes.new("trades"); bm.to_mesh(tm); bm.free()
trades = bpy.data.objects.new("trades", tm); scene.collection.objects.link(trades)
trades.data.materials.append(emission_mat("trades", glow((1.0, 0.62, 0.26, 1), 3.0)))

# ---------- floor ----------
bpy.ops.mesh.primitive_plane_add(size=400, location=(12, 0, 0))
floor = bpy.context.active_object
fm = bpy.data.materials.new("floor"); fm.use_nodes = True
fb = fm.node_tree.nodes["Principled BSDF"]
fb.inputs["Base Color"].default_value = (0.004, 0.005, 0.007, 1)
fb.inputs["Roughness"].default_value = 0.12
floor.data.materials.append(fm)

# ---------- world, light, camera ----------
w = bpy.data.worlds.new("w"); scene.world = w; w.use_nodes = True
w.node_tree.nodes["Background"].inputs[0].default_value = (0.004, 0.006, 0.009, 1)

ld = bpy.data.lights.new("rim", "AREA"); ld.energy = 0; ld.size = 20
ld.color = (0.75, 0.85, 1.0)
rim = bpy.data.objects.new("rim", ld); scene.collection.objects.link(rim)
rim.location = (8, 18, 10); rim.visible_glossy = False
rim.rotation_euler = (Vector((12, 0, 0)) - rim.location).to_track_quat("-Z", "Y").to_euler()

# Camera sits past the latest snapshot and looks back down the time axis,
# so price moves read as bends in a river that recedes to the horizon.
import os
back, side, up, look, lens, fstop, focus = (float(v) for v in os.environ.get(
    "CAM", "2.2,-0.6,2.5,9,22,2.8,4").split(","))
end_x = mid_pts[-1][0]
def mid_at(x):
    return mid_pts[min(len(mid_pts) - 1, max(0, round(x / DX)))][1]
cam_d = bpy.data.cameras.new("cam"); cam_d.lens = lens
cam = bpy.data.objects.new("cam", cam_d); scene.collection.objects.link(cam)
cam.location = (end_x + back, mid_at(end_x) + side, up)
target = Vector((end_x - look, mid_at(end_x - look), 0.0))
cam.rotation_euler = (target - cam.location).to_track_quat("-Z", "Y").to_euler()
cam_d.dof.use_dof = True
fx = end_x - focus
cam_d.dof.focus_distance = (Vector((fx, mid_at(fx), 0.1)) - cam.location).length
cam_d.dof.aperture_fstop = fstop
cam_d.shift_x = float(os.environ.get("SHIFT_X", "0.22"))  # slide the river sideways in frame
scene.camera = cam

# Side view: time runs left to right along the bottom of the frame,
# leaving the upper frame dark for large type.
if os.environ.get("SIDE"):
    dist, up, lens, shift = (float(v) for v in os.environ["SIDE"].split(","))
    ys = [p[1] for p in mid_pts]
    yc = (min(ys) + max(ys)) / 2
    cam.location = (end_x / 2, min(ys) - dist, up)
    cam.rotation_euler = (Vector((end_x / 2, yc, 0)) - cam.location).to_track_quat("-Z", "Y").to_euler()
    cam_d.lens = lens
    cam_d.shift_y = shift
    cam_d.dof.focus_distance = (Vector((end_x / 2, yc, 0)) - cam.location).length

# Optional: write screen positions of real data points for the 2D callouts.
if os.environ.get("ANCHORS"):
    import json
    from bpy_extras.object_utils import world_to_camera_view
    scene.render.resolution_x, scene.render.resolution_y = WIDTH, WIDTH // 3
    bpy.context.view_layer.update()
    def px(p):
        v = world_to_camera_view(scene, cam, Vector(p))
        return [round(v.x * WIDTH, 1), round((1 - v.y) * WIDTH / 3, 1), round(v.z, 2)]
    pts = {}
    for i in range(0, len(rows), 10):
        r = rows[i]
        x = i * DX
        pts[i] = {
            "ts": int(r["timestamp"]),
            "bid": px((x, (float(r["bid_price_1"]) - P0) * DY, height(abs(int(r["bid_volume_1"]))))),
            "ask": px((x, (float(r["ask_price_1"]) - P0) * DY, height(abs(int(r["ask_volume_1"]))))),
            "mid": px(mid_pts[i]),
        }
    json.dump(pts, open(os.environ["ANCHORS"], "w"))
    sys.exit(0)

# ---------- render ----------
scene.render.engine = "CYCLES"
prefs = bpy.context.preferences.addons["cycles"].preferences
prefs.compute_device_type = "METAL"
prefs.get_devices()
for d in prefs.devices:
    d.use = True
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
