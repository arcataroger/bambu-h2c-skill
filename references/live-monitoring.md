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

Codes starting `07` refer to the AMS. Read the printer's screen or Bambu Studio's Device tab for the exact text before advising.

## A watching routine that worked

1. Poll status every two minutes in the background. Exit at once on `PAUSE`, `FAILED`, a non-zero `print_error`, or a new HMS code.
2. Look at a camera frame every 10 minutes in the first hour, then every 20 to 25 minutes. Check the corners, brim and tabs for lifting.
3. Notify the owner on any pause or error, once per event, with the code and the likely cause.
