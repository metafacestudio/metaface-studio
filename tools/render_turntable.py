"""Render the finished demo head as a short turntable for the website (Blender, run in background).

blender -b -P website/tools/render_turntable.py -- <export dir> <name> <out dir>
Writes RGBA PNG frames f_0000.png ... with a transparent background.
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
    nt.links.new(data_map("Roughness"), bsdf.inputs["Roughness"])
    nt.links.new(data_map("Specular"), bsdf.inputs["Specular IOR Level"])
    rgb = nt.nodes.new("ShaderNodeSeparateColor"); flip = nt.nodes.new("ShaderNodeInvert"); com = nt.nodes.new("ShaderNodeCombineColor")
    nt.links.new(data_map("Normal"), rgb.inputs[0])            # DirectX normal map: Blender wants green the other way up
    nt.links.new(rgb.outputs[0], com.inputs[0]); nt.links.new(rgb.outputs[2], com.inputs[2])
    nt.links.new(rgb.outputs[1], flip.inputs["Color"]); nt.links.new(flip.outputs[0], com.inputs[1])
    nm = nt.nodes.new("ShaderNodeNormalMap"); nt.links.new(com.outputs[0], nm.inputs["Color"])
    nt.links.new(nm.outputs[0], bsdf.inputs["Normal"])
else:
    bsdf.inputs["Roughness"].default_value = 0.52
bsdf.inputs["Subsurface Weight"].default_value = 0.08
bsdf.inputs["Subsurface Radius"].default_value = (1.0, 0.35, 0.2)
bsdf.inputs["Subsurface Scale"].default_value = 0.4
head.data.materials.clear(); head.data.materials.append(m)

# eyes: sclera, brown iris and pupil from the direction each point faces (no UVs on the eyeballs)
for e in eyes:
    bpy.context.view_layer.objects.active = e
    e.select_set(True)
    bpy.ops.object.origin_set(type="ORIGIN_GEOMETRY", center="BOUNDS")
    e.select_set(False)
    em = bpy.data.materials.new("Eye_" + e.name); em.use_nodes = True
    n = em.node_tree.nodes; L = em.node_tree.links; b = n["Principled BSDF"]
    tc = n.new("ShaderNodeTexCoord"); nrm = n.new("ShaderNodeVectorMath"); nrm.operation = "NORMALIZE"
    sep = n.new("ShaderNodeSeparateXYZ"); neg = n.new("ShaderNodeMath"); neg.operation = "MULTIPLY"; neg.inputs[1].default_value = -1
    ramp = n.new("ShaderNodeValToRGB")
    L.new(tc.outputs["Object"], nrm.inputs[0]); L.new(nrm.outputs["Vector"], sep.inputs[0])
    L.new(sep.outputs["Y"], neg.inputs[0]); L.new(neg.outputs[0], ramp.inputs["Fac"])
    cr = ramp.color_ramp; cr.interpolation = "EASE"
    cr.elements[0].position, cr.elements[0].color = 0.86, (0.78, 0.75, 0.72, 1)
    cr.elements[1].position, cr.elements[1].color = 0.885, (0.09, 0.045, 0.02, 1)
    k = cr.elements.new(0.975); k.color = (0.05, 0.025, 0.012, 1)
    k = cr.elements.new(0.985); k.color = (0.005, 0.005, 0.005, 1)
    L.new(ramp.outputs["Color"], b.inputs["Base Color"])
    b.inputs["Roughness"].default_value = 0.08
    e.data.materials.clear(); e.data.materials.append(em)

# turn the head and eyes together around the head's centre
lo = Vector([min(v[i] for v in head.bound_box) for i in range(3)]); hi = Vector([max(v[i] for v in head.bound_box) for i in range(3)])
ctr = (lo + hi) / 2; size = hi - lo
pivot = bpy.data.objects.new("Pivot", None); sc.collection.objects.link(pivot); pivot.location = ctr
bpy.context.view_layer.update()
for o in [head, *eyes]:
    o.parent = pivot; o.matrix_parent_inverse = pivot.matrix_world.inverted()
for f in range(FRAMES):
    pivot.rotation_euler = (0, 0, SWING * math.sin(2 * math.pi * f / FRAMES))
    pivot.keyframe_insert("rotation_euler", frame=f)

# camera from the front (-Y), framing face and neck
cam_d = bpy.data.cameras.new("Cam"); cam_d.lens = 85; cam_d.clip_start = 1; cam_d.clip_end = 5000
cam = bpy.data.objects.new("Cam", cam_d); sc.collection.objects.link(cam); sc.camera = cam
look = ctr + Vector((0, 0, size.z * 0.08))
cam.location = look + Vector((0, -size.z * 3.1, size.z * 0.05))
cam.rotation_euler = (look - cam.location).to_track_quat("-Z", "Y").to_euler()

def light(kind, loc, energy, color=(1, 1, 1), size_=30):
    d = bpy.data.lights.new(kind, "AREA"); d.energy = energy; d.color = color; d.size = size_
    o = bpy.data.objects.new(kind, d); sc.collection.objects.link(o); o.location = ctr + Vector(loc)
    o.rotation_euler = (ctr - o.location).to_track_quat("-Z", "Y").to_euler()

light("Key", (-45, -60, 40), 90000)
light("Fill", (55, -50, 5), 18000, (0.9, 0.93, 1.0), 60)
light("RimL", (-40, 45, 25), 60000, (0.55, 0.65, 1.0), 20)   # cool rim, the app accent
light("RimR", (45, 45, 20), 45000, (0.55, 0.65, 1.0), 20)

world = bpy.data.worlds.new("W"); world.use_nodes = True
world.node_tree.nodes["Background"].inputs["Color"].default_value = (0.012, 0.014, 0.02, 1)
world.node_tree.nodes["Background"].inputs["Strength"].default_value = 0.6
sc.world = world

sc.render.engine = "CYCLES" if "CYC" in sys.argv else "BLENDER_EEVEE"
sc.cycles.samples = 48; sc.cycles.device = "GPU"
sc.eevee.taa_render_samples = 48
sc.render.film_transparent = True
sc.render.resolution_x, sc.render.resolution_y = 640, 720
sc.render.image_settings.file_format = "PNG"; sc.render.image_settings.color_mode = "RGBA"
sc.view_settings.view_transform = "AgX"; sc.view_settings.look = "AgX - Medium High Contrast"
sc.frame_start, sc.frame_end = 0, FRAMES - 1
sc.render.filepath = str(out_dir / "f_")
if "ONE" in sys.argv: sc.frame_end = 0
bpy.ops.render.render(animation=True)
print("RENDERED", FRAMES, "frames to", out_dir)
