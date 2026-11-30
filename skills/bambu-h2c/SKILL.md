---
name: bambu-h2c
description: Field notes and scripts for the Bambu Lab H2C and Bambu Studio. Use when preparing, patching, slicing or checking a Bambu Studio .3mf project for an H2C (or other H2-series dual-nozzle printer), when settings changed in a script do not survive opening the project in Bambu Studio, when fighting warping or lifting on large flat PLA parts, when cutting filament use, when watching a running print over the local network (status and camera), or when sharing the printer's camera and live status with someone over the internet as a web page. Every fact here was measured on a real H2C with 0.8 mm High Flow nozzles; check firmware and Studio versions before trusting a number.
---

# Bambu Lab H2C and Bambu Studio

These notes come from one long project on an H2C with 0.8 mm High Flow nozzles on both sides, PLA, and a SuperTack plate, in an unheated garage. Treat each number as measured once on that setup, not as a Bambu specification.

Read the reference that fits the task:

- [references/project-files.md](references/project-files.md): the .3mf layout, and how to patch one so Bambu Studio keeps the change.
- [references/slicing-and-gcode.md](references/slicing-and-gcode.md): the command-line slicer, and how to prove a result from the G-code.
- [references/warping-and-material.md](references/warping-and-material.md): fans, chamber, bed, brims, and plastic use.
- [references/live-monitoring.md](references/live-monitoring.md): read-only status over MQTT, camera frames, and error codes.
- [references/live-streaming.md](references/live-streaming.md): a shareable web page with the camera, a capture-time clock and live status, through a Cloudflare tunnel.

## The rules that cost the most to learn

1. **Bambu Studio silently reverts script edits.** A changed value survives in the app only when `different_settings_to_system` in `Metadata/project_settings.config` lists its key. Entry 0 is the process; entry k is filament slot k. The command-line slicer ignores that list, so a clean CLI slice proves nothing about the app. See project-files.md.
2. **Both nozzles reach only x = 25 to 325 mm.** Any plate that uses both nozzles must keep every move, including supports, brims and the prime tower, inside that band. Slicer error -102 means something crossed it.
3. **Fan speeds belong to a filament slot, not a plate.** Changing the part fan for one part changes it for every part on that slot. The auxiliary (side) fan is also per slot. The exhaust fan comes from the machine start G-code; no filament setting reaches it.
4. **Judge results from the G-code, not the mesh or the preview.** Features thinner than about one nozzle width vanish in slicing. Sum extrusion per `; FEATURE:` block to measure supports, infill and walls.
5. **With a 0.8 mm nozzle, wall loops dominate the weight.** Infill is a small share. Lightning infill plus thinner top and bottom skins cut one kit from 1,520 g to 1,123 g. See warping-and-material.md.
6. **Watching is read-only.** The status and watch scripts only send the `pushall` request. Never pause, resume or stop a print, or send any other command, unless the owner asks for that exact action.
7. **Let the owner set settings in the app, then diff.** When a setting must stick in Bambu Studio, it is faster and safer to ask the owner to change it by hand, save, and then diff the saved project against yours. `scripts/project_diff.py` does that.

## Scripts

All scripts are plain Python 3. `printer_status.py` and `watch_print.py` need `paho-mqtt`; the frame grab needs `ffmpeg` on the PATH.

| Script | What it does |
|---|---|
| `scripts/project_diff.py a.3mf b.3mf` | Lists every changed project setting, the `different_settings_to_system` entries, and every object that moved, rotated or changed plate. |
| `scripts/read_layout.py project.3mf out.json [plate]` | Saves where the owner put each object on one plate, as angle and bounding-box centre, plus the prime tower position. |
| `scripts/gcode_features.py plate_1.gcode ...` | Grams per feature type (walls, infill, supports, prime tower) for each plate. |
| `scripts/printer_status.py` | One read-only status reading, and optionally one camera frame. Exit code 3 means paused, failed or an error. |
| `scripts/watch_print.py` | Watches a print in the background and exits when someone should look: finished, a layer reached, paused or failed, a new HMS code, stalled, or silent. Exits after 30 quiet minutes; start it again. See live-monitoring.md. |
| `scripts/livestream/stream.py` | Serves the camera and live status as a web page, and prints a public quick-tunnel link. Ctrl+C stops it. Needs Go Live on, `ffmpeg` and `cloudflared`. |

## Working habits that paid off

1. Never overwrite the owner's own project. Write a new file, or patch a copy.
2. Before publishing a project, slice every plate and read `result.json`. Expect `return_code` 0, then check the G-code for what you changed.
3. Report measured times and grams per plate from the slice, not estimates.
4. When a script must place parts, copy the owner's arrangement with `read_layout.py` rather than packing tighter. Owners prefer room around parts.
5. Keep the access code, serial number and printer IP out of any file you commit. Read them from Bambu Studio's config at run time.
