"""Grams of filament per feature type in Bambu Studio G-code.
usage: gcode_features.py plate_1.gcode [plate_2.gcode ...] [--diameter 1.75] [--density 1.24]
Each extrusion block starts with '; FEATURE: <name>'. This sums the positive E per block, per tool.
Bambu G-code uses relative extrusion (M83); absolute mode (M82) is handled too."""
import sys, re, math, argparse, collections
ap = argparse.ArgumentParser(); ap.add_argument('files', nargs='+'); ap.add_argument('--diameter', type=float, default=1.75); ap.add_argument('--density', type=float, default=1.24)
a = ap.parse_args(); g = lambda mm: mm * math.pi * (a.diameter / 2) ** 2 * a.density / 1000
for p in a.files:
    feat, tool, rel, last = 'none', 0, True, 0.0; tot = collections.Counter(); per_tool = collections.Counter()
    for l in open(p, encoding='utf8', errors='ignore'):
        if l.startswith('; FEATURE: '): feat = l[11:].strip(); continue
        m = re.match(r'T(\d+)(?:\s+H-?\d+)?\s*$', l)          # H2C writes 'T7 H-1'; T1000+ are not filament tools
        if m and int(m.group(1)) < 64: tool = int(m.group(1)); continue
        if l.startswith('M82'): rel = False
        elif l.startswith('M83'): rel = True
        elif l.startswith('G92') and ' E' in l: last = 0.0
        elif l[:3] in ('G1 ', 'G2 ', 'G3 '):
            m = re.search(r' E(-?[\d.]+)', l)
            if m:
                e = float(m.group(1)); d = e if rel else e - last
                if not rel: last = e
                if d > 0: tot[feat] += d; per_tool[tool] += d
    s = sum(tot.values()) or 1
    print(f'{p}: {g(s):.0f} g  (by tool: ' + ', '.join(f'T{t} = slot {t + 1}: {g(v):.1f} g' for t, v in sorted(per_tool.items())) + ')')
    for k, v in tot.most_common(): print(f'   {k:28s} {g(v):7.1f} g  {100 * v / s:5.1f}%')
