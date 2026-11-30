# Sharing the camera and status on a web page

`scripts/livestream/stream.py` turns Bambu Studio's Go Live feed into a web page that anyone with the link can open. The page shows the camera, a capture-time clock over the video, and live printer status. It needs no OBS, router change or Bambu account.

## What runs

1. **ffmpeg** reads Go Live's UDP stream (`cameratools/ffmpeg.sdp`, 127.0.0.1:1234) and writes HLS: 2-second `.ts` pieces and `live.m3u8`.
   - It re-encodes to 720p at 2 Mbps with a keyframe every 30 frames. Copying Go Live's H.264 as-is gave uneven piece lengths.
   - `-hls_flags program_date_time` writes `#EXT-X-PROGRAM-DATE-TIME` on every piece. The page uses it for the clock.
2. **A status thread** holds one MQTT connection to the printer. It merges the partial updates and writes `status.json` every 3 s.
   - It sends `pushall` once a minute to resync. It sends nothing else.
   - `status.json` holds display fields only. The serial number, IP and access code never reach the page.
3. **A small web server** serves the folder on 127.0.0.1. It serves only the page, the playlist, the pieces and `status.json`; logs and listings return 404. Pieces are cacheable for a day; the playlist and JSON for 1 s at a CDN.
4. **cloudflared** opens a quick tunnel and prints a random `https://….trycloudflare.com` link.

## Run it

1. Open Bambu Studio, select the printer, and turn on Go Live in the Device tab's camera view.
2. Install the tools: `pip install paho-mqtt`, plus `ffmpeg` and `cloudflared` on the PATH. On Windows: `winget install Cloudflare.cloudflared`.
3. Run `BAMBU_IP=<printer address> python scripts/livestream/stream.py --title "My printer"`.
4. Send the printed `public link:` to the viewers. Press Ctrl+C to stop everything.

Options: `--no-tunnel` serves on localhost only, for your own tunnel or reverse proxy. `--tunnel NAME` runs a named cloudflared tunnel instead of a quick one. `--watch-pid PID` stops the stream when that process exits; pass a wrapper script's PID. `--port`, `--bitrate` and `--height` do what they say. `BAMBU_IGNORE_HMS` lists HMS codes the warning count should skip.

## Stopping cleanly

1. The script starts ffmpeg and cloudflared itself, so one process owns everything.
2. On Windows it adds both to a job object with kill-on-close. If the script dies in any way, Windows kills them too.
   - A venv's `python.exe` is a launcher that lets grandchildren break away from its own job. So the script assigns each child to its job explicitly.
3. Killing a bash wrapper does not kill a native Windows child. Pass the wrapper's PID (`/proc/$$/winpid` in Git Bash) as `--watch-pid`.

## Things that bit us

1. **Only one program can read Go Live.** The relay holds UDP 1234, so OBS and frame grabs fail while it runs. Grab frames from the HLS output instead.
2. **Port 322 on the LAN is not always the printer.** A Wyze camera answered RTSPS on 322. Pick the printer by its MQTT certificate (CN = serial).
3. **hls.js ignores ffmpeg's date format.** ffmpeg writes `-0800`; JavaScript's `Date.parse` wants `-08:00`. The page fixes the offset and reads `frag.rawProgramDateTime`.
4. **Recent Chrome plays HLS natively.** Then hls.js never loads and the clock has no timestamps. Prefer hls.js whenever `Hls.isSupported()`, and fall back to native playback.
5. **The page needs the status file on the same origin.** Serving `status.json` beside the video means one tunnel carries both. No separate proxy is needed.
6. **H2 temperatures are packed.** In `device.*.temp`, the low 16 bits are the current value and the high 16 bits are the target.
7. **`extruder.info[i].snow` names the loaded spool.** The high byte is the AMS unit (128 and up for AMS HT) and the low byte is the tray. 0xFFFF means nothing is loaded. Extruder 0 is the right nozzle.
8. **Fan speeds come as 0 to 15.** Multiply by 100/15 for a percentage.
9. **`stg_cur` is the current step.** 0 means plain printing; the page then shows `layer_num` of `total_layer_num`.
   - Other codes name a preparation step or a pause reason. The page copies the 78 names (0 to 77) from Bambu Studio's `get_stage_string()` in `src/slic3r/GUI/DeviceManager.cpp`.
   - `stg` lists the steps the job plans to run before printing. The H2C listed 79, which Studio has no name for yet.
   - Names that start with "Pause" turn the overlay red, as do `PAUSE`, `FAILED` and an offline printer.

## Bandwidth and a fixed link

1. A quick tunnel is a pass-through. Cloudflare answers every piece with `CF-Cache-Status: DYNAMIC`, so each viewer costs about one stream of upload.
2. A quick tunnel's link is random and changes on every restart.
3. For a fixed link, run a named tunnel on a domain in your Cloudflare account.
4. Then add a Cache Rule: when the file extension is `ts`, `m3u8` or `json`, mark it eligible for cache and respect the origin's headers.
   - Each piece has a unique name (`live_<start time>_<n>.ts`) and is sent with `max-age=86400, immutable`. It never changes, so a long cache is safe.
   - The playlist and `status.json` go out with `s-maxage=1, max-age=0`. Cloudflare holds them 1 s; browsers always refetch.
   - The Free plan honours that 1 s origin TTL: probes alternate `HIT` and `EXPIRED`/`REVALIDATED`, and the playlist keeps advancing.
   - The page fetches `status.json` without a query string. A cache-busting `?t=` would make every request a miss.
   - Cloudflare does not cache `.ts`, `.m3u8` or `.json` by default, even with those headers. Without the rule every response stays `DYNAMIC`.
   - With the rule, the home connection sends each piece about once per Cloudflare location.
   - `cloudflared` and its login token cannot create cache rules. Use the dashboard, or an API token with Zone > Cache Rules > Edit.
5. Cloudflare Stream Live takes one upload and serves every viewer. It is paid: storage in $5 blocks per 1,000 minutes, and $1 per 1,000 minutes watched. RTMP and SRT broadcasts are recorded, and the recordings count as storage.
