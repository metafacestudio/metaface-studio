"""Morph several exported heads into each other for the website (Blender, run in background).

blender -b -P website/tools/render_morph.py -- <out dir> name=<export dir> name=<export dir> ... [res= samples= hold= move= only=a:b:step]
It works because every head MetaFace exports has the same vertices in the same order: each vertex simply travels to
its place on the next head, and a blue line shows the shared topology while the skin changes.  Loops back to the first head.
"""
import math, sys
from pathlib import Path
import bpy
import numpy as np
from mathutils import Vector
_a = sys.argv[sys.argv.index("--") + 1:]
out_dir = Path(_a[0]).resolve(); out_dir.mkdir(parents=True, exist_ok=True)
KEYS = {"res", "samples", "hold", "move", "only", "fill", "world", "rim", "keyx", "lens", "lift", "iris"}
pairs = [x.split("=", 1) for x in _a[1:]]
opt = {k: v for k, v in pairs if k in KEYS}; HEADS = [(k, Path(v)) for k, v in pairs if k not in KEYS]
FPS, HOLD, MOVE = 30, int(opt.get("hold", 24)), int(opt.get("move", 36))
bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene
def imp(p):
    before = set(bpy.data.objects)
    bpy.ops.wm.obj_import(filepath=str(p), forward_axis="Y", up_axis="Z")
    return sorted((o for o in bpy.data.objects if o not in before), key=lambda o: o.name)
def co(o):
    v = np.empty(len(o.data.vertices) * 3, np.float32); o.data.vertices.foreach_get("co", v); return v.reshape(-1, 3)
def faces(o):
    v = np.empty(len(o.data.loops), np.int32); o.data.loops.foreach_get("vertex_index", v); return v
shapes, eyes_at, head, eyes, topo = [], [], None, None, None
for n, d in HEADS:
    h = imp(d / f"{n}.obj")[0]; es = imp(d / f"{n}_Eyes.obj"); es.sort(key=lambda o: co(o)[:, 0].mean())
    v = co(h); f = faces(h)
    if topo is None: topo = f
    assert len(f) == len(topo) and (f == topo).all(), f"{n} has another topology"
    ec = [((co(e).min(0) + co(e).max(0)) / 2, np.ptp(co(e), 0).max()) for e in es]
    mid = np.mean([c for c, _ in ec], 0)                         # line the heads up at the eyes
    shapes.append(v - mid); eyes_at.append([(c - mid, r) for c, r in ec])
    if head is None: head, eyes = h, es
    else:
        for o in [h, *es]: bpy.data.objects.remove(o)
print("same topology in all heads:", [n for n, _ in HEADS], len(shapes[0]), "vertices")
for o in [head, *eyes]:
    bpy.context.view_layer.objects.active = o; o.select_set(True); bpy.ops.object.shade_smooth(); o.select_set(False)
# eyes: painted from the direction each point faces (the exported eyeballs have no UVs).  t = angle from the
# gaze axis / angle of the iris edge, so 0 = pupil centre, 1 = edge of the iris.
IRIS = math.radians(float(opt.get("iris", 30.5)))
def eye_material(name):
    em = bpy.data.materials.new(name); em.use_nodes = True
    n = em.node_tree.nodes; L = em.node_tree.links; b = n["Principled BSDF"]
    def math_(op, x, y=None, clamp=False):
        m_ = n.new("ShaderNodeMath"); m_.operation = op; m_.use_clamp = clamp
        for i, v in enumerate((x, y)):
            if v is None: continue
            if isinstance(v, (int, float)): m_.inputs[i].default_value = v
            else: L.new(v, m_.inputs[i])
        return m_.outputs[0]
    tc = n.new("ShaderNodeTexCoord"); nrm = n.new("ShaderNodeVectorMath"); nrm.operation = "NORMALIZE"
    sep = n.new("ShaderNodeSeparateXYZ"); L.new(tc.outputs["Object"], nrm.inputs[0]); L.new(nrm.outputs["Vector"], sep.inputs[0])
    t = math_("DIVIDE", math_("ARCCOSINE", math_("MULTIPLY", sep.outputs["Y"], -1.0)), IRIS)
    around = math_("ARCTAN2", sep.outputs["X"], sep.outputs["Z"])
    def ramp(stops, fac, ease="LINEAR"):
        r = n.new("ShaderNodeValToRGB"); r.color_ramp.interpolation = ease; e_ = r.color_ramp.elements
        while len(e_) < len(stops): e_.new(0.5)
        for el, (p, col) in zip(e_, stops): el.position = p; el.color = (*col, 1)
        L.new(fac, r.inputs["Fac"]); return r.outputs["Color"]
    def noise(vec, scale, detail):
        nz = n.new("ShaderNodeTexNoise"); nz.inputs["Scale"].default_value = scale; nz.inputs["Detail"].default_value = detail
        L.new(vec, nz.inputs["Vector"]); return nz.outputs[0]
    def mix(fac, x, y, mode="MIX"):
        m_ = n.new("ShaderNodeMix"); m_.data_type = "RGBA"; m_.blend_type = mode
        if isinstance(fac, (int, float)): m_.inputs[0].default_value = fac
        else: L.new(fac, m_.inputs[0])
        for i, v in ((6, x), (7, y)):
            if isinstance(v, tuple): m_.inputs[i].default_value = (*v, 1)
            else: L.new(v, m_.inputs[i])
        return m_.outputs[2]
    # iris: dark brown fibres running outwards, dark ring at the edge
    fib = n.new("ShaderNodeCombineXYZ"); L.new(math_("MULTIPLY", around, 9.0), fib.inputs[0]); L.new(math_("MULTIPLY", t, 1.1), fib.inputs[1])
    fibres = ramp([(0.30, (0.45,) * 3), (0.72, (1.75,) * 3)], noise(fib.outputs[0], 2.2, 5))
    iris = ramp([(0.0, (0.002,) * 3), (0.35, (0.002,) * 3), (0.40, (0.030, 0.013, 0.006)), (0.62, (0.062, 0.027, 0.012)),
                 (0.86, (0.034, 0.015, 0.008)), (1.0, (0.006, 0.004, 0.003))], t)
    iris = mix(1.0, iris, fibres, "MULTIPLY")
    # white of the eye: warm, redder towards the corners, a few soft veins
    corner = math_("MULTIPLY", math_("SUBTRACT", t, 1.25), 0.75, True)
    white = mix(corner, (0.56, 0.47, 0.41), (0.42, 0.20, 0.15))
    vein = ramp([(0.485, (1, 1, 1)), (0.5, (0.86, 0.50, 0.44)), (0.515, (1, 1, 1))], noise(tc.outputs["Object"], 2.6, 4))
    white = mix(corner, white, mix(1.0, white, vein, "MULTIPLY"))
    edge = math_("DIVIDE", math_("SUBTRACT", t, 0.94), 0.16, True)
    L.new(mix(edge, iris, white), b.inputs["Base Color"])
    b.inputs["Roughness"].default_value = 0.45; b.inputs["Specular IOR Level"].default_value = 0.2
    b.inputs["Coat Weight"].default_value = 1.0; b.inputs["Coat Roughness"].default_value = 0.03; b.inputs["Coat IOR"].default_value = 1.38
    return em

for i, e in enumerate(eyes):
    c = co(e); m0 = (c.min(0) + c.max(0)) / 2; e.data.vertices.foreach_set("co", (c - m0).ravel()); e.data.update()
    e.data.materials.clear(); e.data.materials.append(eye_material(f"Eye{i}"))

# skin: textures of this head and the next, changed over at a line that travels down the face
m = bpy.data.materials.new("Skin"); m.use_nodes = True; nt = m.node_tree; N, L = nt.nodes, nt.links; bsdf = N["Principled BSDF"]
geo = N.new("ShaderNodeNewGeometry"); sep = N.new("ShaderNodeSeparateXYZ"); L.new(geo.outputs["Position"], sep.inputs[0])
line = N.new("ShaderNodeValue")
def mth(op, *v):
    k = N.new("ShaderNodeMath"); k.operation = op
    for i, x in enumerate(v):
        if isinstance(x, (int, float)): k.inputs[i].default_value = x
        else: L.new(x, k.inputs[i])
    return k.outputs[0]
off = mth("SUBTRACT", sep.outputs["Z"], line.outputs[0])           # above the line = already the next head
new = N.new("ShaderNodeMapRange"); new.interpolation_type = "SMOOTHSTEP"; L.new(off, new.inputs["Value"])
new.inputs["From Min"].default_value, new.inputs["From Max"].default_value = -0.5, 0.5
def mix(f, a, b):
    k = N.new("ShaderNodeMix"); k.data_type = "RGBA"
    if isinstance(f, (int, float)): k.inputs[0].default_value = f
    else: L.new(f, k.inputs[0])
    for i, x in ((6, a), (7, b)):
        if isinstance(x, tuple): k.inputs[i].default_value = x
        else: L.new(x, k.inputs[i])
    return k.outputs[2]
imgs = {}
def tex(kind):
    A, B = N.new("ShaderNodeTexImage"), N.new("ShaderNodeTexImage")
    for n, d in HEADS:
        im = bpy.data.images.load(str(d / f"T_{n}_{kind}.png"))
        if kind != "BaseColor": im.colorspace_settings.name = "Non-Color"
        imgs[n, kind] = im
    A.image = B.image = imgs[HEADS[0][0], kind]
    nodes.append((kind, A, B)); return mix(new.outputs["Result"], A.outputs[0], B.outputs[0])
nodes = []
wire = N.new("ShaderNodeWireframe"); wire.use_pixel_size = True; wire.inputs[0].default_value = 1.2
band = N.new("ShaderNodeMapRange"); band.interpolation_type = "SMOOTHSTEP"; L.new(mth("ABSOLUTE", off), band.inputs["Value"])
band.inputs["From Min"].default_value, band.inputs["From Max"].default_value = 1.2, 5.0
band.inputs["To Min"].default_value, band.inputs["To Max"].default_value = 1.0, 0.0
col = mix(mth("MULTIPLY", band.outputs["Result"], 0.8), tex("BaseColor"), (0.62, 0.66, 0.74, 1))
glow = mth("MULTIPLY", band.outputs["Result"], wire.outputs[0])
L.new(mix(glow, col, (0.0, 0.0, 0.9, 1)), bsdf.inputs["Base Color"])
rr = N.new("ShaderNodeMapRange"); rr.inputs["To Min"].default_value, rr.inputs["To Max"].default_value = 0.42, 0.85
L.new(tex("Roughness"), rr.inputs["Value"]); L.new(rr.outputs["Result"], bsdf.inputs["Roughness"]); L.new(tex("Specular"), bsdf.inputs["Specular IOR Level"])
rgb, flip, com = N.new("ShaderNodeSeparateColor"), N.new("ShaderNodeInvert"), N.new("ShaderNodeCombineColor")
L.new(tex("Normal"), rgb.inputs[0]); L.new(rgb.outputs[0], com.inputs[0]); L.new(rgb.outputs[2], com.inputs[2])
L.new(rgb.outputs[1], flip.inputs["Color"]); L.new(flip.outputs[0], com.inputs[1])
nm = N.new("ShaderNodeNormalMap"); L.new(com.outputs[0], nm.inputs["Color"]); L.new(nm.outputs[0], bsdf.inputs["Normal"])
bsdf.inputs["Subsurface Weight"].default_value = 0.05; bsdf.inputs["Subsurface Radius"].default_value = (1.0, 0.35, 0.2); bsdf.inputs["Subsurface Scale"].default_value = 0.4
head.data.materials.clear(); head.data.materials.append(m)

lo, hi = shapes[0].min(0), shapes[0].max(0); size = Vector(hi - lo); ctr = Vector((lo + hi) / 2); ctr.x = 0
pivot = bpy.data.objects.new("Pivot", None); sc.collection.objects.link(pivot); pivot.location = ctr; bpy.context.view_layer.update()
for o in [head, *eyes]: o.parent = pivot; o.matrix_parent_inverse = pivot.matrix_world.inverted()
cam_d = bpy.data.cameras.new("Cam"); cam_d.lens = float(opt.get("lens", 104)); cam_d.clip_start = 1; cam_d.clip_end = 5000
cam = bpy.data.objects.new("Cam", cam_d); sc.collection.objects.link(cam); sc.camera = cam
look = ctr + Vector((0, 0, size.z * float(opt.get("lift", 0.08)))); cam.location = look + Vector((0, -size.z * 3.1, size.z * 0.05))
cam.rotation_euler = (look - cam.location).to_track_quat("-Z", "Y").to_euler()

def light(kind, loc, energy, color=(1, 1, 1), size_=30):
    d = bpy.data.lights.new(kind, "AREA"); d.energy = energy; d.color = color; d.size = size_
    o = bpy.data.objects.new(kind, d); sc.collection.objects.link(o); o.location = ctr + Vector(loc)
    o.rotation_euler = (ctr - o.location).to_track_quat("-Z", "Y").to_euler()

RIM = float(opt.get("rim", 1.0)); KX = float(opt.get("keyx", -38))
light("Key", (KX, -75, 42), 80000, (1.0, 0.98, 0.96), 30)
light("Fill", (55, -80, 0), 16000 * float(opt.get("fill", 1)), (0.95, 0.97, 1.0), 70)
light("RimL", (-62, 50, 30), 9000 * RIM, (0.70, 0.79, 1.0), 26)   # thin cool rim, the app accent
light("RimR", (62, 50, 25), 9000 * RIM, (0.70, 0.79, 1.0), 26)

world = bpy.data.worlds.new("W"); world.use_nodes = True
world.node_tree.nodes["Background"].inputs["Color"].default_value = (0.012, 0.014, 0.02, 1)
world.node_tree.nodes["Background"].inputs["Strength"].default_value = float(opt.get("world", 0.6))
sc.world = world

sc.render.engine = "CYCLES"
sc.cycles.samples = int(opt.get("samples", 64)); sc.cycles.use_denoising = True
try:                                                            # GPU when there is one
    pr = bpy.context.preferences.addons["cycles"].preferences
    pr.compute_device_type = "OPTIX"; pr.get_devices()
    for d in pr.devices: d.use = d.type == "OPTIX"
    sc.cycles.device = "GPU"
except Exception as ex:
    print("CPU render:", ex)
sc.render.film_transparent = True; sc.render.use_persistent_data = False
sc.render.resolution_x, sc.render.resolution_y = map(int, opt.get("res", "900x900").split("x"))
sc.render.image_settings.file_format = "PNG"; sc.render.image_settings.color_mode = "RGBA"
sc.view_settings.view_transform = "AgX"; sc.view_settings.look = "AgX - Medium High Contrast"
smooth = lambda x: x * x * (3 - 2 * x)
K, SEG = len(HEADS), HOLD + MOVE; TOTAL = K * SEG
r = [int(x) for x in opt.get("only", f"0:{TOTAL}:1").split(":")]
top, bot = max(s[:, 2].max() for s in shapes) + 6, min(s[:, 2].min() for s in shapes) - 6
cur = None
for f in range(r[0], min(r[1], TOTAL), r[2]):
    k, u = f // SEG, max(0.0, (f % SEG - HOLD) / MOVE); nxt = (k + 1) % K
    if cur != k:
        for kind, A, B in nodes: A.image, B.image = imgs[HEADS[k][0], kind], imgs[HEADS[nxt][0], kind]
        cur = k
    z = top + (bot - top) * smooth(u); line.outputs[0].default_value = z if u else 1e4
    a, b = shapes[k], shapes[nxt]
    w = np.clip(((a[:, 2] * .5 + b[:, 2] * .5) - z) / 7 + .5, 0, 1)[:, None] if u else np.zeros((len(a), 1)); w = smooth(w)
    head.data.vertices.foreach_set("co", (a + (b - a) * w).astype(np.float32).ravel()); head.data.update()
    we = float(smooth(np.clip((0 - z) / 7 + .5, 0, 1))) if u else 0
    yaw = math.radians(24) * math.sin(2 * math.pi * f / TOTAL - .9); pivot.rotation_euler = (0, 0, yaw)
    for i, e in enumerate(eyes):
        (ca, ra), (cb, rb) = eyes_at[k][i], eyes_at[nxt][i]
        e.location = Vector(ca + (cb - ca) * we); q = (ra + (rb - ra) * we) / eyes_at[0][i][1]; e.scale = (q, q, q); e.rotation_euler = (0, 0, -.6 * yaw)
    sc.render.filepath = str(out_dir / f"m_{f:04d}.png"); bpy.ops.render.render(write_still=True)
print("RENDERED morph", TOTAL, "frames")
