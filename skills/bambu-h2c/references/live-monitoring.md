# Watching a print over the local network

This is read-only. Send only the `pushall` status request. Never pause, resume, stop or send G-code unless the owner asks for that exact action.

## Find the printer

1. Bambu Studio stores each printer's LAN access code in `%APPDATA%\BambuStudio\BambuStudio.conf` (Windows), under `access_code` keyed by serial number. `app.user_last_selected_machine` names the current printer.
2. The printer answers MQTT over TLS on port 8883. Its certificate's CN is its serial number, issued by "BBL Device CA". Use that to pick it out of a LAN scan.
3. Ports 990 (FTPS) and 6000 are also open. Other devices on the LAN may answer on 322 (RTSP) without being the printer.

## Status over MQTT

1. Connect to port 8883 with TLS (the certificate is self-signed), user `bblp`, password = access code.
2. Subscribe to `device/<serial>/report`. Publish `{"pushing": {"sequence_id": "0", "command": "pushall"}}` to `device/<serial>/request`.
3. The reply's `print` object holds the state. Useful fields:

| Field | Meaning |
|---|---|
| `gcode_state` | `RUNNING`, `PAUSE`, `FINISH`, `FAILED`, `IDLE` |
| `mc_percent`, `layer_num`, `total_layer_num`, `mc_remaining_time` | Progress; time in minutes |
| `print_error`, `hms` | Error code, and the list of active health messages |
| `cooling_fan_speed`, `big_fan1_speed`, `big_fan2_speed` | Part fan, auxiliary fan, chamber fan |
| `device.bed.info.temp`, `device.ctc.info.temp` | Bed and chamber: low 16 bits = current, high 16 bits = target |
| `device.extruder.info[i].temp` | Each nozzle, packed the same way |
| `ams.ams[u].tray[t]`, `mapping` | Spools per AMS unit, and which tray feeds each project slot |
| `ipcam.rtsp_url` | `disable` unless LAN Only Liveview is on |

4. The layer counter can sit on one layer for half an hour on a large top surface with ironing. `mc_percent` keeps rising; that is normal.

## Camera frames

Two working routes:

1. **Bambu Studio "Go Live".** Studio streams H.264 to `127.0.0.1:1234` over UDP and describes it in `%APPDATA%\BambuStudio\cameratools\ffmpeg.sdp`. Grab a frame with:
   `ffmpeg -protocol_whitelist file,udp,rtp -i <ffmpeg.sdp> -ss 3 -frames:v 1 -q:v 3 frame.jpg`
   - Only one program can listen on that port. Close OBS first, or its Media source holds it ("bind failed").
   - Do not run two grabs at once; one of them fails.
   - `-ss 3` skips the first broken frames. A keyframe filter (`select=eq(pict_type,I)`) failed often.
2. **LAN Only Liveview** on the printer's screen exposes an RTSP(S) URL in `ipcam.rtsp_url`. It is believed to stop viewing from outside the home network while on.

Port 6000 with the older 80-byte login, which the P1 and A1 series use, closed the connection on the H2C.

## Error codes seen

| Code | What happened |
|---|---|
| `print_error` 0x07018006, HMS `0701_2300_0002_0021` | Print paused on layer 1 while loading the second AMS unit's spool into the right nozzle. Cleared at the printer, then resumed. Likely a feed snag on that spool. |
| HMS `0701_2300_0002_0025` | A warning from the same AMS unit later in the print. The printer kept printing; it cleared and returned on its own. |
| HMS `1800_2000_0002_0025` | The same kind of warning from the AMS HT, while loading its spool (Support for PLA, 32% left) during a filament change. No pause; it cleared within a minute (2026-11-30). |

Codes starting `07` refer to the AMS, and `18` to the AMS HT. Read the printer's screen or Bambu Studio's Device tab for the exact text before advising.

## A watching routine that worked

1. Run `scripts/watch_print.py` in the background. It holds one MQTT connection and exits when someone should look:

   | Exit | First word | Meaning |
   |---|---|---|
   | 0 | `FINISHED`, `IDLE` | The job finished, or no job is running (cancelled or never started) |
   | 0 | `LAYER` | `--until-layer N` reached. Use `--until-layer 2` to look at the finished first layer. |
   | 0 | `QUIET` | `--max-minutes` (30) passed with nothing to report. Start it again. |
   | 2 | `SILENT` | No report for 3 minutes |
   | 3 | `PROBLEM` | `PAUSE` or `FAILED`, a non-zero `print_error`, or an HMS code not in `--ignore-hms` |
   | 4 | `STALLED` | Printing (stage 0), but layer, percent and time left all unchanged for `--stall-minutes` (20) |

   - The last line holds the reason and a status summary. `--log` appends every status line to a JSONL file.
   - An agent harness that wakes on a background task's exit gets woken exactly when it matters.
   - The stall test counts percent and time left as progress, because the layer counter can sit still on an ironed top surface.
   - Pass the HMS codes you have judged harmless to `--ignore-hms`. On this H2C: `07002200_00020025,07012300_00020025,07012300_00020021,0C000300_00030008,18002000_00020025`.
2. Look at a camera frame every 6 to 10 minutes in the first hour, then every 20 to 25 minutes. Check the corners, brim and tabs for lifting.
   - While `livestream/stream.py` runs it holds the Go Live port. Grab frames from its newest finished `.ts` piece instead: `ffmpeg -i live_<n>.ts -frames:v 1 frame.jpg`.
3. Notify the owner on any pause or error, once per event, with the code and the likely cause.

## Other Bambu printers on the same network

1. The A1 answers the same MQTT status request. Its report has flat fields (`bed_temper`, `nozzle_temper`) instead of `device`.
2. The A1 camera uses the older protocol on port 6000: TLS, an 80-byte login, then a 16-byte header before each JPEG.
3. The A1 accepted an FTPS upload, but refused a `project_file` start command with HMS `0500_0500_0001_0007`. Start the job from Bambu Studio, Handy or the screen.
4. The A1 drops extra MQTT connections while an app holds one. Retry, and only worry after several misses in a row.
5. The A1's time estimate was 12 minutes for a job that took 50, mostly warm-up and calibration.
