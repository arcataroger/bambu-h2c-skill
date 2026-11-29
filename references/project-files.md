# Bambu Studio .3mf projects

A Bambu Studio project is a zip file. These parts matter when a script reads or patches one.

| File | Holds |
|---|---|
| `3D/3dmodel.model` | Wrapper objects, each a list of `<component>` parts, and the `<build>` items that place them. |
| `3D/Objects/object_N.model` | The meshes themselves. |
| `Metadata/model_settings.config` | Per-object and per-part settings, plates, and assembly transforms. |
| `Metadata/project_settings.config` | JSON: every process, filament and machine setting. |

## Transforms

1. A 3MF transform is 12 numbers in row-vector form: `v' = v @ M + t`, with `M` the first nine numbers as 3 × 3 and `t` the last three.
2. Plates repeat every 1.2 bed widths in x and every 1.2 bed depths in −y. The H2C bed is 330 × 320 mm. So plate k's origin is at `((k % cols) × 396, −(k // cols) × 384)`.
3. Put any per-plate offset in the component or item transform. Never move the mesh vertices themselves.
4. Write vertices as 32-bit floats, digit for digit (`f'{x:.9g}'` on a `float32`). Rounding or merging close vertices creates non-manifold edges the slicer reports.
5. Merge only bit-identical `float32` vertices. trimesh's default merge also joins vertices one float step apart, which left zero-area faces in one part.

## Per-object and per-part settings (`model_settings.config`)

1. Each `<object>` carries metadata such as `brim_type` (`outer_only`), `brim_width`, `brim_object_gap` and `extruder`.
2. Each `<part>` carries its own `extruder` and may override `sparse_infill_density` and `sparse_infill_pattern`.
3. A second part on an object is a good way to add printable helpers, such as anti-lift tabs, that print with the object.
4. A per-object infill pattern also reaches that object's other parts. Lightning on a window-glass part hollows the pane; set `zig-zag` at 100% on such parts.
5. The command-line slicer honours per-object brims and per-part filaments.

## Project settings (`project_settings.config`)

1. Filament settings are arrays with one entry per slot (eight on this machine): `fan_min_speed`, `fan_max_speed`, `additional_cooling_fan_speed`, `chamber_temperatures`, `filament_settings_id`, and so on.
2. Per-plate settings are arrays with one entry per plate, for example `wipe_tower_x` and `wipe_tower_y`.
3. `support_filament` and `support_interface_filament` are slot numbers, 1-based; 0 means "use the part's own filament".

## The trap: `different_settings_to_system`

Bambu Studio keeps a value that differs from its preset **only when this list names the key**. Otherwise it quietly restores the preset value on open, with no message.

1. It is a list of strings, each a `;`-separated list of keys.
2. Entry 0 belongs to the process preset. Entry k belongs to filament slot k.
3. The command-line slicer does not apply this rule. A script can change `sparse_infill_pattern`, slice cleanly on the CLI, and still print with the old value from the app.
4. After patching a setting, add its key to the right entry. Keep the list sorted and without empty items.
5. If the owner saves a user preset from your values, Studio renames the filament (for example "Bambu PLA Matte @BBL H2C 0.8 nozzle - Claude") and sets `inherits_group` for those slots.

Measured on 2026-11-28: a project with lowered fans, a chamber target and lightning infill reopened in Studio with stock fans, no chamber target and grid infill. The fix was to list the keys, or to have the owner set them in the app and diff.

## Diffing an owner's save

Run `scripts/project_diff.py yours.3mf theirs.3mf`. It reports:

1. Each changed setting, with both values.
2. Each `different_settings_to_system` entry.
3. Each object whose plate, position or rotation changed.

Use the diff to learn exactly which keys and values the app writes, then make your scripts write the same.
