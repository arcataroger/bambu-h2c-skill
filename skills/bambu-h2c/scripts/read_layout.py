"""Read where the owner put each object on one plate of a saved Bambu project.
usage: read_layout.py project.3mf out.json [plate=1]
It writes {"parts": {name: [angle, x, y]}, "wipe_tower": [x, y]}. x, y is the centre of the part's bounding box on its plate.
build_project.py reads that file through PLATE_LAYOUT and places those parts the same way."""
import sys, re, json, zipfile, numpy as np
SRC, OUT = sys.argv[1:3]; PL = int(sys.argv[3]) if len(sys.argv) > 3 else 1
z = zipfile.ZipFile(SRC); F = {n: z.read(n) for n in z.namelist() if n.endswith(('.model', '.config'))}
model = F['3D/3dmodel.model'].decode(); cfg = F['Metadata/model_settings.config'].decode(); ps = json.loads(F['Metadata/project_settings.config'])
def xf(s): a = np.array(s.split(), float); return a[:9].reshape(3, 3), a[9:]          # 3MF transform: v' = v @ M + t
names = {m.group(1): m.group(2) for m in re.finditer(r'<object id="(\d+)">\s*<metadata key="name" value="([^"]+)"/>', cfg)}
wrap = {m.group(1): m.group(2) for m in re.finditer(r'<object id="(\d+)"[^>]*type="model">\s*<components>(.*?)</components>', model, re.S)}
item = {m.group(1): xf(m.group(2)) for m in re.finditer(r'<item objectid="(\d+)"[^>]*transform="([^"]+)"', model)}
plate = re.findall(r'<plate>(.*?)</plate>', cfg, re.S)[PL - 1]; parts = {}; cen = []
for o in re.findall(r'key="object_id" value="(\d+)"', plate):
    path, oid, tr = re.findall(r'<component p:path="([^"]+)" objectid="(\d+)"[^>]*transform="([^"]+)"', wrap[o])[0]     # the main part
    t = F[path.lstrip('/')].decode(); t = t[t.index(f'<object id="{oid}"'):]; t = t[:t.index('</object>')]
    v = np.array(re.findall(r'<vertex x="([^"]+)" y="([^"]+)" z="([^"]+)"', t), float); Mc, tc = xf(tr); M, tt = item[o]
    w = (v @ Mc + tc) @ M + tt; R = Mc @ M; ang = float(np.degrees(np.arctan2(R[0, 1], R[0, 0]))) % 360
    assert abs(R[2, 2] - 1) < 1e-6, f'{names[o]} is tilted off the bed'
    parts[names[o]] = [round(ang, 3), *((w[:, :2].min(0) + w[:, :2].max(0)) / 2)]; cen.append(parts[names[o]][1:])
org = np.floor(np.mean(cen, 0) / [396, 384]) * [396, 384]                              # plates repeat every 1.2 beds (330 x 320)
for k in parts: parts[k] = [parts[k][0], round(parts[k][1] - org[0], 3), round(parts[k][2] - org[1], 3)]
out = dict(parts=parts, wipe_tower=[float(ps['wipe_tower_x'][PL - 1]), float(ps['wipe_tower_y'][PL - 1])])
json.dump(out, open(OUT, 'w'), indent=1); print(json.dumps(out))
