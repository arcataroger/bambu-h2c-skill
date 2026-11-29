"""Compare two Bambu Studio projects: settings, the keys Studio will keep, and where each object sits.
usage: project_diff.py a.3mf b.3mf
Use it after the owner changes settings by hand and saves: it shows exactly which keys and values the app wrote."""
import sys, re, json, zipfile, numpy as np
def info(path):
    z = zipfile.ZipFile(path); model = z.read('3D/3dmodel.model').decode(); cfg = z.read('Metadata/model_settings.config').decode()
    names = {m.group(1): m.group(2) for m in re.finditer(r'<object id="(\d+)">\s*<metadata key="name" value="([^"]+)"/>', cfg)}
    items = {m.group(1): np.array(m.group(2).split(), float) for m in re.finditer(r'<item objectid="(\d+)"[^>]*transform="([^"]+)"', model)}
    out = {}
    for i, p in enumerate(re.findall(r'<plate>(.*?)</plate>', cfg, re.S)):
        for o in re.findall(r'key="object_id" value="(\d+)"', p):
            if o in items: out[names.get(o, o)] = (i + 1, items[o])
    return out, json.loads(z.read('Metadata/project_settings.config'))
A, pa = info(sys.argv[1]); B, pb = info(sys.argv[2])
print('== settings that differ')
for k in sorted(set(pa) | set(pb)):
    if k == 'different_settings_to_system' or pa.get(k) == pb.get(k): continue
    print(f'  {k}:\n     a: {str(pa.get(k))[:200]}\n     b: {str(pb.get(k))[:200]}')
print('== different_settings_to_system (entry 0 = process, entry k = filament slot k)')
da, db = pa.get('different_settings_to_system', []), pb.get('different_settings_to_system', [])
for i in range(max(len(da), len(db))):
    x = set(filter(None, (da[i] if i < len(da) else '').split(';'))); y = set(filter(None, (db[i] if i < len(db) else '').split(';')))
    if x or y: print(f'  [{i}] only a: {sorted(x - y)}  only b: {sorted(y - x)}  both: {len(x & y)}')
print('== objects that moved, turned or changed plate')
for n in sorted(set(A) | set(B)):
    x, y = A.get(n), B.get(n)
    if x is None or y is None: print(f'  {n}: only in {"b" if x is None else "a"}'); continue
    if x[0] != y[0] or not np.allclose(x[1], y[1], atol=1e-3):
        ang = lambda t: float(np.degrees(np.arctan2(t[1], t[0]))) % 360
        print(f'  {n}: plate {x[0]} -> {y[0]}, xy ({x[1][9]:.1f}, {x[1][10]:.1f}) -> ({y[1][9]:.1f}, {y[1][10]:.1f}), z {x[1][11]:.2f} -> {y[1][11]:.2f}, angle {ang(x[1]):.0f} -> {ang(y[1]):.0f}')
