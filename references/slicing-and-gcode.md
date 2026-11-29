# Slicing from the command line, and proving results

## The command

```bash
"C:/Program Files/Bambu Studio/bambu-studio.exe" --slice 0 --outputdir "D:/abs/path/slice" --export-3mf sliced.3mf "D:/abs/path/project.3mf"
```

1. `--slice 0` slices every plate; `--slice N` slices plate N only.
2. Pass absolute paths. On Windows from Git Bash, pass `C:/...` style paths, not `/c/...`.
3. macOS: `/Applications/BambuStudio.app/Contents/MacOS/BambuStudio`.
4. Read `result.json` in the output folder. Expect `"return_code": 0`, and read each plate's `warning_message`.
5. The log prints "Invalid T command" on every H2C slice. It is harmless.
6. A large kit took about seven minutes per slice. Two slices can run in parallel.
7. `plate_N.gcode` files land in the output folder. `sliced.3mf` holds per-plate time and filament totals in `Metadata/slice_info.config`.

## Errors seen

| Message | Cause | Fix |
|---|---|---|
| -102, "G-code in unprintable area of multi-extruder printers" | A move outside x = 25 to 325 on a plate that uses both nozzles. Often tree supports spreading past a part. | Keep parts at least 10 mm inside the band. Tall parts with supports need more. |
| "Empty layer between z1 and z2" | A part has a thin crest that vanishes in one layer and returns in the next. | Trim top layers whose cross-section stays under about 2 mm². |
| Non-manifold edges reported for a part | Vertices merged or rounded when the part was written. | Write `float32` vertices exactly; merge only bit-identical ones. |

## Tool numbers in the G-code

H2C G-code switches filament with lines like `T7 H-1`. `T0` is slot 1, `T7` is slot 8. `T1000` and up are not filament tools. Map tools back through `filament_settings_id` before drawing conclusions.

## Prove it in the G-code

1. Each extrusion block starts with `; FEATURE: <name>`. Sum positive `E` per feature to get grams per feature (`scripts/gcode_features.py`). `slice_summary` style totals do not show supports separately.
2. The slicer samples the first layer at 0.2 mm (with 0.4 mm layers). Any underside above that height misses layer 1 and gets no brim. Make large parts dead flat at the bottom.
3. Features narrower than about one line width disappear. On a 0.8 mm nozzle, 0.9 mm glazing bars were dropped and the pane printed as plain glass; 1.6 mm bars survived.
4. To check a feature prints in a given filament, measure that tool's extrusion inside the feature's footprint and height range. A mesh or preview image is not proof.
5. To check fans and chamber, grep the G-code: `M106` (part fan, `P2` auxiliary, `P3` exhaust) and `M141` (chamber target).

## Other measured facts

1. Round holes print about 0.37 mm small (6.35 mm designed, 5.98 mm printed; 0.8 mm nozzle, 0.4 mm layers).
2. A face tilted by angle a prints in bands 0.4 / tan(a) mm wide. At 2.9° that is 8 mm.
3. A 55° stair of 0.4 mm steps needed no support; a 60° stair did.
4. Tree support mass depends heavily on `tree_support_branch_diameter_angle`: 217 g at 5°, 103 g at 2°, 62 g at 1° on one plate.
5. Tree supports spilled 9 to 33 mm beside tall parts.
6. The prime tower rises on every layer up to the last filament switch. On one tall plate it weighed about 70 g.
7. A slicer brim on a part with open grooves fills the grooves. Model small one-layer tabs instead.
