"""Share a Bambu Lab printer's camera and live status on a web page, optionally through a Cloudflare quick tunnel.

usage: stream.py [--port 8099] [--title "My printer"] [--no-tunnel | --tunnel NAME] [--watch-pid PID] [--out DIR] [--bitrate 2000k] [--height 720]
env:   BAMBU_IP (required), BAMBU_SERIAL (default: Bambu Studio's last selected printer),
       BAMBU_CODE (default: read from Bambu Studio's config), BAMBU_CONF (path to BambuStudio.conf),
       BAMBU_IGNORE_HMS (comma list of HMS codes to leave out of the warning count, e.g. 0701230000020025)

Needs: Bambu Studio open with Go Live on (it sends H.264 to UDP 127.0.0.1:1234), ffmpeg, paho-mqtt,
and cloudflared unless --no-tunnel. --tunnel NAME runs a named tunnel from your cloudflared config instead of a quick one.
Ctrl+C stops everything. ffmpeg and cloudflared also stop if this script is killed (on Windows, through a job object),
and --watch-pid makes it stop when that process (e.g. a wrapper script) goes away.

Read-only: the printer only ever receives the 'pushall' status request.
status.json holds display fields only: no serial number, IP address or access code.
Cloudflare does not cache a quick tunnel, so each viewer costs about one stream of upload (~2 Mbps at the defaults).
"""
import argparse, functools, http.server, json, os, platform, re, shutil, signal, ssl, subprocess, sys, tempfile, threading, time

import paho.mqtt.client as mqtt

HERE = os.path.dirname(os.path.abspath(__file__))
ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
ap.add_argument('--port', type=int, default=8099)
ap.add_argument('--title', default='Printer live')
ap.add_argument('--no-tunnel', action='store_true', help='serve on localhost only (or put your own tunnel in front)')
ap.add_argument('--tunnel', metavar='NAME', help='run this named cloudflared tunnel instead of a quick tunnel')
ap.add_argument('--watch-pid', type=int, help='stop when this process exits (pass the wrapper script\'s PID)')
ap.add_argument('--out', help='folder for the page and video pieces (default: a temp folder)')
ap.add_argument('--bitrate', default='2000k')
ap.add_argument('--height', type=int, default=720)
a = ap.parse_args()


def conf_path():
    if os.environ.get('BAMBU_CONF'): return os.environ['BAMBU_CONF']
    if platform.system() == 'Windows': return os.path.join(os.environ['APPDATA'], 'BambuStudio', 'BambuStudio.conf')
    if platform.system() == 'Darwin': return os.path.expanduser('~/Library/Application Support/BambuStudio/BambuStudio.conf')
    return os.path.expanduser('~/.config/BambuStudio/BambuStudio.conf')


IP = os.environ.get('BAMBU_IP') or sys.exit('set BAMBU_IP to the printer address')
SN, CODE = os.environ.get('BAMBU_SERIAL'), os.environ.get('BAMBU_CODE')
if not (SN and CODE):
    s = open(conf_path(), encoding='utf8', errors='ignore').read(); cfg = json.loads(s[:s.rindex('}') + 1])
    SN = SN or cfg['app']['user_last_selected_machine']; CODE = CODE or cfg['access_code'][SN]
IGNORE = {x.strip().upper().replace('_', '') for x in os.environ.get('BAMBU_IGNORE_HMS', '').split(',') if x.strip()}
SDP = os.path.join(os.path.dirname(conf_path()), 'cameratools', 'ffmpeg.sdp')
if not os.path.exists(SDP): sys.exit(f'no {SDP}: turn on Go Live in Bambu Studio (Device tab, camera view) once')
for tool in ['ffmpeg'] + ([] if a.no_tunnel else ['cloudflared']):
    if not shutil.which(tool) and not (tool == 'cloudflared' and os.path.exists(r'C:\Program Files (x86)\cloudflared\cloudflared.exe')):
        sys.exit(f'{tool} not found on PATH')
CLOUDFLARED = shutil.which('cloudflared') or r'C:\Program Files (x86)\cloudflared\cloudflared.exe'

OUT = a.out or tempfile.mkdtemp(prefix='bambu-live-')
os.makedirs(OUT, exist_ok=True)
for f in os.listdir(OUT):
    if f.startswith('live') and f.endswith(('.ts', '.m3u8')): os.remove(os.path.join(OUT, f))
page = open(os.path.join(HERE, 'index.html'), encoding='utf8').read()
esc = a.title.replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;')
open(os.path.join(OUT, 'index.html'), 'w', encoding='utf8').write(page.replace('{{TITLE}}', esc))

# ---- printer status over MQTT -> status.json ----
state, last_msg = {}, [0.0]


def merge(dst, src):  # the H2 series sends partial updates
    for k, v in src.items():
        if isinstance(v, dict) and isinstance(dst.get(k), dict): merge(dst[k], v)
        else: dst[k] = v


def pushall(c): c.publish(f'device/{SN}/request', json.dumps({'pushing': {'sequence_id': '0', 'command': 'pushall'}}))


def on_msg(c, u, m):
    try: d = json.loads(m.payload)
    except Exception: return
    if 'print' in d: merge(state, d['print']); last_msg[0] = time.time()


def on_con(c, u, f, rc, p=None): c.subscribe(f'device/{SN}/report'); pushall(c)


def pair(v):  # packed as target << 16 | current
    return [v & 0xFFFF, v >> 16] if isinstance(v, int) else [None, None]


def num(v):
    try: return round(float(v))
    except (TypeError, ValueError): return None


def fan(v):  # 0-15 scale -> percent
    n = num(v); return None if n is None else round(n / 15 * 100)


def summary():
    dev = state.get('device', {})
    units = [dict(id=int(u.get('id', 0)), name=(f"AMS HT {int(u.get('id', 0)) - 127}" if int(u.get('id', 0)) >= 128 else f"AMS {chr(65 + int(u.get('id', 0)))}"),
                  temp=u.get('temp'), humidity=u.get('humidity_raw') or u.get('humidity'),
                  trays=[dict(slot=int(t.get('id', 0)), name=t.get('tray_sub_brands') or t.get('tray_type') or 'Empty',
                              color='#' + (t.get('tray_color') or '00000000')[:6], remain=t.get('remain')) for t in u.get('tray', [])])
             for u in state.get('ams', {}).get('ams', [])]
    if dev.get('extruder'):  # H2 series: two nozzles, temps packed
        noz = []
        for e in dev['extruder'].get('info', []):
            sn = e.get('snow'); ok = isinstance(sn, int) and sn != 0xFFFF
            noz.append(dict(side='Right' if e.get('id') == 0 else 'Left', now=pair(e.get('temp'))[0], target=pair(e.get('temp'))[1],
                            ams=(sn >> 8) if ok else None, slot=(sn & 0xFF) if ok else None))
        bed, chamber = pair(dev.get('bed', {}).get('info', {}).get('temp')), pair(dev.get('ctc', {}).get('info', {}).get('temp'))
    else:  # X1 / P1 / A1: flat fields
        noz = [dict(side='Nozzle', now=num(state.get('nozzle_temper')), target=num(state.get('nozzle_target_temper')), ams=None, slot=None)]
        bed = [num(state.get('bed_temper')), num(state.get('bed_target_temper'))]
        chamber = [num(state.get('chamber_temper')), None] if 'chamber_temper' in state else [None, None]
    hms = [f"{h.get('attr', 0):08X}{h.get('code', 0):08X}" for h in state.get('hms', [])]
    return dict(updated=time.time(), fresh=time.time() - last_msg[0] < 120, state=state.get('gcode_state'), job=state.get('subtask_name'),
                percent=state.get('mc_percent'), layer=state.get('layer_num'), layers=state.get('total_layer_num'),
                minutes_left=state.get('mc_remaining_time'), stage=state.get('stg_cur'), speed=state.get('spd_lvl'),
                bed=bed, chamber=chamber, nozzles=noz, ams=units,
                fans=dict(part=fan(state.get('cooling_fan_speed')), aux=fan(state.get('big_fan1_speed')), chamber=fan(state.get('big_fan2_speed'))),
                errors=len([h for h in hms if h not in IGNORE]) + (1 if state.get('print_error') else 0), wifi=state.get('wifi_signal'))


def status_loop():
    c = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2); c.username_pw_set('bblp', CODE)
    c.tls_set(cert_reqs=ssl.CERT_NONE); c.tls_insecure_set(True); c.on_message, c.on_connect = on_msg, on_con
    c.reconnect_delay_set(2, 30); c.connect_async(IP, 8883, 30); c.loop_start()
    n = 0
    while True:
        time.sleep(3); n += 1
        if n % 20 == 0 and c.is_connected(): pushall(c)  # full resync every minute
        if state:
            tmp = os.path.join(OUT, 'status.json.tmp'); json.dump(summary(), open(tmp, 'w')); os.replace(tmp, os.path.join(OUT, 'status.json'))


# ---- children die with this process ----
JOB = None
if platform.system() == 'Windows':
    import ctypes
    from ctypes import wintypes
    K32 = ctypes.WinDLL('kernel32', use_last_error=True)
    K32.CreateJobObjectW.restype = K32.OpenProcess.restype = wintypes.HANDLE
    K32.AssignProcessToJobObject.argtypes = [wintypes.HANDLE, wintypes.HANDLE]
    K32.WaitForSingleObject.argtypes = [wintypes.HANDLE, wintypes.DWORD]

    class _Basic(ctypes.Structure):
        _fields_ = [('a', ctypes.c_int64), ('b', ctypes.c_int64), ('LimitFlags', wintypes.DWORD), ('c', ctypes.c_size_t), ('d', ctypes.c_size_t),
                    ('e', wintypes.DWORD), ('f', ctypes.c_size_t), ('g', wintypes.DWORD), ('h', wintypes.DWORD)]

    class _Extended(ctypes.Structure):
        _fields_ = [('Basic', _Basic), ('Io', ctypes.c_uint64 * 6), ('m', ctypes.c_size_t * 4)]

    JOB = K32.CreateJobObjectW(None, None)
    info = _Extended(); info.Basic.LimitFlags = 0x2000  # JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
    K32.SetInformationJobObject(JOB, 9, ctypes.byref(info), ctypes.sizeof(info))  # 9 = extended limit info


def adopt(p):  # Windows closes our job handle when this process ends, however it ends; the job then kills p
    if JOB: K32.AssignProcessToJobObject(JOB, int(p._handle))
    return p


def watcher_alive():
    if not a.watch_pid: return lambda: True
    if platform.system() == 'Windows':
        h = K32.OpenProcess(0x100000, False, a.watch_pid)  # SYNCHRONIZE; held open so the PID cannot be reused
        return (lambda: K32.WaitForSingleObject(h, 0) != 0) if h else (lambda: False)

    def alive():
        try: os.kill(a.watch_pid, 0); return True
        except OSError: return False
    return alive


# ---- web server ----
SERVED = re.compile(r'/(index\.html|live\.m3u8|live_\d+_\d+\.ts|status\.json)?$')  # nothing else: no listings, no logs


class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *x): pass

    def send_head(self):
        if not SERVED.match(self.path.split('?')[0]):
            self.send_error(404); return None
        return super().send_head()

    def end_headers(self):
        path = self.path.split('?')[0]
        if path.endswith('.ts'): cc = 'public, max-age=86400, immutable'          # pieces never change (unique names)
        elif path.endswith(('.m3u8', '.json')): cc = 'public, s-maxage=1, max-age=0'  # a CDN may hold them 1 s; browsers refetch
        else: cc = 'no-store'
        self.send_header('Cache-Control', cc)
        super().end_headers()


srv = http.server.ThreadingHTTPServer(('127.0.0.1', a.port), functools.partial(Quiet, directory=OUT))
threading.Thread(target=srv.serve_forever, daemon=True).start()
threading.Thread(target=status_loop, daemon=True).start()

# ---- camera relay: Go Live UDP -> HLS with capture timestamps (#EXT-X-PROGRAM-DATE-TIME) ----
procs = [adopt(subprocess.Popen(['ffmpeg', '-hide_banner', '-loglevel', 'error', '-protocol_whitelist', 'file,udp,rtp', '-fflags', '+genpts+discardcorrupt',
                           '-i', SDP, '-map', '0:v', '-vf', f'scale=-2:{a.height}', '-c:v', 'libx264', '-preset', 'veryfast', '-tune', 'zerolatency',
                           '-b:v', a.bitrate, '-maxrate', a.bitrate, '-bufsize', '4M', '-g', '30', '-keyint_min', '30', '-sc_threshold', '0',
                           '-f', 'hls', '-hls_time', '2', '-hls_list_size', '6', '-hls_flags', 'delete_segments+omit_endlist+program_date_time',
                           '-hls_segment_filename', os.path.join(OUT, f'live_{int(time.time())}_%d.ts'),  # never reuse a name: pieces cache for a day
                           os.path.join(OUT, 'live.m3u8')], cwd=OUT, stderr=open(os.path.join(OUT, 'ffmpeg.log'), 'w')))]
print(f'serving {OUT} on http://127.0.0.1:{a.port}/', flush=True)
if not a.no_tunnel:
    cmd = ['run', a.tunnel] if a.tunnel else ['--url', f'http://127.0.0.1:{a.port}']
    t = adopt(subprocess.Popen([CLOUDFLARED, 'tunnel', '--no-autoupdate'] + cmd, stderr=subprocess.PIPE, text=True, errors='replace'))
    procs.append(t)
    TLOG = os.path.join(os.path.dirname(OUT.rstrip('/\\')) or '.', 'tunnel.log')  # beside the served folder, never in it

    def watch_tunnel():
        said = False
        with open(TLOG, 'w', encoding='utf8') as log:
            for line in t.stderr:  # keep reading, or cloudflared blocks on a full pipe
                log.write(line); log.flush()
                m = re.search(r'https://[a-z0-9-]+\.trycloudflare\.com', line)
                if m: print('public link:', m.group(0), flush=True)
                if a.tunnel and not said and 'Registered tunnel connection' in line:
                    said = True; print(f'tunnel {a.tunnel} connected (log: {TLOG})', flush=True)
    threading.Thread(target=watch_tunnel, daemon=True).start()


def stop(*_):
    for p in procs: p.terminate()
    srv.shutdown(); sys.exit(0)


signal.signal(signal.SIGINT, stop); signal.signal(signal.SIGTERM, stop)
if hasattr(signal, 'SIGBREAK'): signal.signal(signal.SIGBREAK, stop)  # Windows console closed
watched = watcher_alive()
while True:
    time.sleep(2)
    if procs[0].poll() is not None:
        print('ffmpeg stopped (Go Live off, or another program holds UDP 1234). See', os.path.join(OUT, 'ffmpeg.log'), flush=True); stop()
    if not watched():
        print('wrapper process gone; stopping', flush=True); stop()
