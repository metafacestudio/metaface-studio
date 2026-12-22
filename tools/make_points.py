"""Build website/assets/head.bin: a particle cloud of Google GNM's average head (Apache 2.0).

Only GNM's own template mesh is used (never Epic's MetaHuman head). Points are sampled on the outer
skin and eyes, kept only where a ray can escape (no mouth or eye-socket insides), and stored small:
int16 positions, int8 normals, uint8 face weight.

Run:  backend/.venv/Scripts/python.exe -I website/tools/make_points.py <gnm_head.npz>
"""
import json, sys
from pathlib import Path
import numpy as np
import open3d as o3d

N = 60000
d = np.load(sys.argv[1], allow_pickle=True)
V = d["template_vertex_positions"].astype(np.float64)
T = d["triangles"]
names = list(d["vertex_group_names"])
G = d["vertex_groups"]
g = lambda n: G[names.index(n)]
keep_v = (g("skin_exterior") > 0.5) | (g("eye_exteriors") > 0.5)
face_v = np.clip(g("hockey_mask"), 0, 1)
T = T[keep_v[T].all(1)]
a, b, c = V[T[:, 0]], V[T[:, 1]], V[T[:, 2]]
area = 0.5 * np.linalg.norm(np.cross(b - a, c - a), axis=1)
fw = face_v[T].mean(1)
rng = np.random.default_rng(7)
idx = rng.choice(len(T), size=int(N * 1.5), p=(w := area * (1 + 5 * fw)) / w.sum())
u, v = rng.random(len(idx)), rng.random(len(idx))
f = u + v > 1; u[f], v[f] = 1 - u[f], 1 - v[f]
P = a[idx] + u[:, None] * (b[idx] - a[idx]) + v[:, None] * (c[idx] - a[idx])
n = np.cross(b - a, c - a)[idx]; n /= np.linalg.norm(n, axis=1, keepdims=True) + 1e-12
if ((n * (P - V.mean(0))).sum(1) > 0).mean() < 0.5:     # GNM winds its triangles inward: point normals out
    n = -n

# outer surface only: a point stays if any of 10 hemisphere rays escapes the whole GNM mesh
scene = o3d.t.geometry.RaycastingScene()
scene.add_triangles(o3d.core.Tensor(d["template_vertex_positions"].astype(np.float32)),
                    o3d.core.Tensor(d["triangles"].astype(np.uint32)))
dirs = rng.normal(size=(10, 3)); dirs /= np.linalg.norm(dirs, axis=1, keepdims=True)
free = np.zeros(len(P), bool)
for dvec in dirs:
    dd = np.where((n @ dvec)[:, None] < 0, -dvec, dvec)
    rays = np.hstack([P + dd * 1e-4, dd]).astype(np.float32)
    free |= ~np.isfinite(scene.cast_rays(o3d.core.Tensor(rays))["t_hit"].numpy())
P, n, fwp = P[free][:N], n[free][:N], fw[idx][free][:N]

ctr = (P.min(0) + P.max(0)) / 2
P = (P - ctr) * 100.0                                   # metres -> centimetres, centred
half = float(np.abs(P).max())
out = Path(__file__).resolve().parents[1] / "assets"
blob = (np.round(P / half * 32767).astype("<i2").tobytes() + np.round(n * 127).astype("i1").tobytes()
        + np.round(fwp * 255).astype("u1").tobytes())
(out / "head.bin").write_bytes(blob)
(out / "head.json").write_text(json.dumps({"count": int(len(P)), "half": half,
                                           "size": (P.max(0) - P.min(0)).round(2).tolist()}))
print(len(P), "points", round(len(blob) / 1024), "KB", "size cm", (P.max(0) - P.min(0)).round(1))
