"""Render the finished demo head as a short turntable for the website (Blender, run in background).

blender -b -P website/tools/render_turntable.py -- <export dir> <name> <out dir>
Writes RGBA PNG frames f_0000.png ... with a transparent background.

Pictures for the page instead of the turntable: add site=1 and
  views=color,mesh,clay,relief,normal,cavity,roughness,specular,ao   what to show on the head
  yaw=-40:40:17                                               from : to : how many (or one angle)
Writes <view>_<number>.png.  Map views show the exported map itself, unlit apart from a little shading for form.
"""
import math
import sys
from pathlib import Path

import bpy
from mathutils import Vector

_a = sys.argv[sys.argv.index("--") + 1:]
exp_dir, name, out_dir = Path(_a[0]).resolve(), _a[1], Path(_a[2]).resolve()
out_dir.mkdir(parents=True, exist_ok=True)
FRAMES, SWING = 96, math.radians(30)
opt = {k: v for k, v in (x.split("=", 1) for x in _a[3:] if "=" in x)}       # res=1440x1620 frame=90 samples=96

SITE = "site" in opt
bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene

def imp(p):
    before = set(bpy.data.objects)
    bpy.ops.wm.obj_import(filepath=str(p), forward_axis="Y", up_axis="Z")
    return [o for o in bpy.data.objects if o not in before]

head = imp(exp_dir / f"{name}.obj")[0]
eyes = imp(exp_dir / f"{name}_Eyes.obj")
for o in [head, *eyes]:
    bpy.context.view_layer.objects.active = o
    o.select_set(True)
    bpy.ops.object.shade_smooth()
    o.select_set(False)

# skin: the baked photo texture
m = bpy.data.materials.new("Skin"); m.use_nodes = True
nt = m.node_tree; bsdf = nt.nodes["Principled BSDF"]
tex = nt.nodes.new("ShaderNodeTexImage"); tex.image = bpy.data.images.load(str(exp_dir / f"T_{name}_BaseColor.png"))
nt.links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])
def data_map(kind):
    t = nt.nodes.new("ShaderNodeTexImage"); t.image = bpy.data.images.load(str(exp_dir / f"T_{name}_{kind}.png"))
    t.image.colorspace_settings.name = "Non-Color"
    return t.outputs["Color"]
if (exp_dir / f"T_{name}_Roughness.png").exists() and "PLAIN" not in _a:
    rr = nt.nodes.new("ShaderNodeMapRange")                       # keep the pores, avoid wet-looking patches at the rim
    rr.inputs["To Min"].default_value, rr.inputs["To Max"].default_value = 0.42, 0.85
    nt.links.new(data_map("Roughness"), rr.inputs["Value"]); nt.links.new(rr.outputs["Result"], bsdf.inputs["Roughness"])
    nt.links.new(data_map("Specular"), bsdf.inputs["Specular IOR Level"])
    rgb = nt.nodes.new("ShaderNodeSeparateColor"); flip = nt.nodes.new("ShaderNodeInvert"); com = nt.nodes.new("ShaderNodeCombineColor")
    nt.links.new(data_map("Normal"), rgb.inputs[0])            # DirectX normal map: Blender wants green the other way up
    nt.links.new(rgb.outputs[0], com.inputs[0]); nt.links.new(rgb.outputs[2], com.inputs[2])
    nt.links.new(rgb.outputs[1], flip.inputs["Color"]); nt.links.new(flip.outputs[0], com.inputs[1])
    nm = nt.nodes.new("ShaderNodeNormalMap"); nt.links.new(com.outputs[0], nm.inputs["Color"])
    nt.links.new(nm.outputs[0], bsdf.inputs["Normal"])
else:
    bsdf.inputs["Roughness"].default_value = 0.52
bsdf.inputs["Subsurface Weight"].default_value = 0.05
bsdf.inputs["Subsurface Radius"].default_value = (1.0, 0.35, 0.2)
bsdf.inputs["Subsurface Scale"].default_value = 0.4
head.data.materials.clear(); head.data.materials.append(m)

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
for e in eyes:
    bpy.context.view_layer.objects.active = e
    e.select_set(True)
    bpy.ops.object.origin_set(type="ORIGIN_GEOMETRY", center="BOUNDS")
    e.select_set(False)
    e.data.materials.clear(); e.data.materials.append(eye_material("Eye_" + e.name))

# turn the head and eyes together around the head's centre
lo = Vector([min(v[i] for v in head.bound_box) for i in range(3)]); hi = Vector([max(v[i] for v in head.bound_box) for i in range(3)])
ctr = (lo + hi) / 2; size = hi - lo
pivot = bpy.data.objects.new("Pivot", None); sc.collection.objects.link(pivot); pivot.location = ctr
bpy.context.view_layer.update()
for o in [head, *eyes]:
    o.parent = pivot; o.matrix_parent_inverse = pivot.matrix_world.inverted()
for f in range(0 if SITE else FRAMES):
    pivot.rotation_euler = (0, 0, SWING * math.sin(2 * math.pi * f / FRAMES))
    pivot.keyframe_insert("rotation_euler", frame=f)
    for e in eyes:                                              # mostly follow the viewer, as a person would
        e.rotation_euler = (0, 0, -0.75 * pivot.rotation_euler.z)
        e.keyframe_insert("rotation_euler", frame=f)

# camera from the front (-Y), framing face and neck
cam_d = bpy.data.cameras.new("Cam"); cam_d.lens = float(opt.get("lens", 85)); cam_d.clip_start = 1; cam_d.clip_end = 5000
cam = bpy.data.objects.new("Cam", cam_d); sc.collection.objects.link(cam); sc.camera = cam
look = ctr + Vector((float(opt.get("shift", 0)) * size.x, 0, size.z * float(opt.get("lift", 0.08))))
cam.location = look + Vector((0, -size.z * 3.1, size.z * 0.05))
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
sc.render.film_transparent = True
sc.render.use_persistent_data = True
sc.render.resolution_x, sc.render.resolution_y = map(int, opt.get("res", "640x720").split("x"))
sc.render.image_settings.file_format = "PNG"; sc.render.image_settings.color_mode = "RGBA"
sc.view_settings.view_transform = "AgX"; sc.view_settings.look = opt.get("look", "AgX - Medium High Contrast")
sc.view_settings.exposure = float(opt.get("exposure", 0))
sc.frame_start, sc.frame_end = 0, FRAMES - 1
if "frame" in opt: sc.frame_start = sc.frame_end = int(opt["frame"])

def view_material(kind):
    if kind == "relief":                                         # grey like clay, with every map except the colour
        v = bpy.data.materials["Skin"].copy()
        b = v.node_tree.nodes["Principled BSDF"]
        v.node_tree.links.remove(b.inputs["Base Color"].links[0]); b.inputs["Base Color"].default_value = (0.42, 0.44, 0.48, 1)
        return v
    v = bpy.data.materials.new("V_" + kind); v.use_nodes = True
    n, L = v.node_tree.nodes, v.node_tree.links
    if kind in ("clay", "mesh"):
        b = n["Principled BSDF"]; b.inputs["Roughness"].default_value = 0.6
        grey, line = (0.42, 0.44, 0.48, 1), (0.0, 0.0, 0.9, 1)
        if kind == "clay":
            b.inputs["Base Color"].default_value = grey
            return v
        m_ = n.new("ShaderNodeMix"); m_.data_type = "RGBA"
        m_.inputs[6].default_value, m_.inputs[7].default_value = (0.62, 0.66, 0.74, 1), line
        t = n.new("ShaderNodeWireframe"); t.use_pixel_size = True; t.inputs[0].default_value = float(opt.get("wire", 1.1))
        L.new(t.outputs[0], m_.inputs[0]); L.new(m_.outputs[2], b.inputs["Base Color"])
        return v
    n.clear()
    out = n.new("ShaderNodeOutputMaterial"); em = n.new("ShaderNodeEmission"); L.new(em.outputs[0], out.inputs[0])
    t = n.new("ShaderNodeTexImage"); t.image = bpy.data.images.load(str(exp_dir / f"T_{name}_{MAPS[kind]}.png"))
    t.image.colorspace_settings.name = "sRGB"                    # shown exactly as the file looks
    lw = n.new("ShaderNodeLayerWeight"); lw.inputs[0].default_value = 0.5
    k = n.new("ShaderNodeMapRange"); k.inputs["To Min"].default_value, k.inputs["To Max"].default_value = 1.0, 0.45
    L.new(lw.outputs["Facing"], k.inputs["Value"])
    m_ = n.new("ShaderNodeVectorMath"); m_.operation = "SCALE"
    L.new(t.outputs[0], m_.inputs[0]); L.new(k.outputs["Result"], m_.inputs["Scale"]); L.new(m_.outputs[0], em.inputs[0])
    return v

MAPS = {"base": "BaseColor", "normal": "Normal", "cavity": "Cavity", "roughness": "Roughness", "specular": "Specular", "ao": "AO"}
if SITE:
    y = [float(x) for x in opt.get("yaw", "0").split(":")]
    yaws = [y[0] + (y[1] - y[0]) * i / (y[2] - 1) for i in range(int(y[2]))] if len(y) == 3 else y[:1]
    skin, eye_mats, vt = head.data.materials[0], [e.data.materials[0] for e in eyes], sc.view_settings.view_transform
    lk = sc.view_settings.look
    grey_eye = bpy.data.materials.new("GreyEye"); grey_eye.use_nodes = True
    grey_eye.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (0.55, 0.57, 0.6, 1)
    follow = float(opt.get("follow", 0.55))                      # how much the eyes keep looking at the visitor
    for view in opt.get("views", "color").split(","):
        full = view == "color"
        head.data.materials[0] = skin if full else view_material(view)
        for e, em_ in zip(eyes, eye_mats): e.data.materials[0] = em_ if full else grey_eye
        flat = view in MAPS
        sc.view_settings.look = "None" if flat else lk
        sc.view_settings.view_transform = "Standard" if flat else vt
        sc.view_settings.exposure = 0 if flat else float(opt.get("exposure", 0))
        for i, a_ in enumerate(yaws):
            pivot.rotation_euler = (0, 0, math.radians(a_))
            for e in eyes: e.rotation_euler = (0, 0, -follow * math.radians(a_))
            sc.render.filepath = str(out_dir / f"{view}_{i:02d}.png")
            bpy.ops.render.render(write_still=True)
    print("RENDERED site views in", out_dir)
    sys.exit(0)
sc.render.filepath = str(out_dir / "f_")
bpy.ops.render.render(animation=True)
print("RENDERED frames", sc.frame_start, "to", sc.frame_end, "in", out_dir)
