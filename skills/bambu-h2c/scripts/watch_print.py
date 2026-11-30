"""Watch a running print over the local network and exit when someone should look. Made to run in the background.
usage: watch_print.py [--ignore-hms CODE,...] [--max-minutes 30] [--stall-minutes 20] [--until-layer N] [--log log.jsonl] [--every 300]
env:   BAMBU_IP (required), BAMBU_SERIAL, BAMBU_CODE, BAMBU_CONF (as printer_status.py)

It holds one MQTT connection and sends only the 'pushall' status request, once a minute. It never pauses, resumes, stops
or starts anything. It prints a status line every --every seconds, then one final line that starts with the reason:

exit 0  FINISHED      the job finished
exit 0  IDLE          no job running: never started, or cancelled
exit 0  LAYER         layer --until-layer reached (e.g. to look at the first layer once it is done)
exit 0  QUIET         --max-minutes passed with nothing to report; start it again to keep watching
exit 2  SILENT        no report from the printer for 3 minutes
exit 3  PROBLEM       PAUSE or FAILED, a print_error, or an HMS code not in --ignore-hms
exit 4  STALLED       RUNNING and printing (stage 0), but layer, percent and time left all unchanged for --stall-minutes

HMS codes are written as AAAAAAAA_CCCCCCCC (attr_code), e.g. 07012300_00020025.
"""
import argparse, json, os, platform, ssl, sys, time

import paho.mqtt.client as mqtt

ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
ap.add_argument('--ignore-hms', default='', help='comma list of HMS codes that are known to be harmless')
ap.add_argument('--max-minutes', type=float, default=30)
ap.add_argument('--stall-minutes', type=float, default=20)
ap.add_argument('--until-layer', type=int)
ap.add_argument('--log', help='append each status line to this JSONL file')
ap.add_argument('--every', type=int, default=300, help='seconds between status lines')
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
IGNORE = {x.strip().upper() for x in a.ignore_hms.split(',') if x.strip()}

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


T = lambda v: [v & 0xFFFF, v >> 16] if isinstance(v, int) else [None, None]  # low 16 bits now, high 16 bits target


def summary():
    dev = state.get('device', {})
    return dict(time=time.strftime('%H:%M:%S'), state=state.get('gcode_state'), stage=state.get('stg_cur'), job=state.get('subtask_name'),
                percent=state.get('mc_percent'), layer=state.get('layer_num'), layers=state.get('total_layer_num'),
                minutes_left=state.get('mc_remaining_time'), bed=T(dev.get('bed', {}).get('info', {}).get('temp')),
                chamber=T(dev.get('ctc', {}).get('info', {}).get('temp')), nozzles=[T(e.get('temp')) for e in dev.get('extruder', {}).get('info', [])],
                print_error=f"{state.get('print_error', 0) or 0:08X}", hms=[f"{h.get('attr', 0):08X}_{h.get('code', 0):08X}" for h in state.get('hms', [])])


def say(s, log=True):
    line = json.dumps(s); print(line, flush=True)
    if log and a.log: open(a.log, 'a').write(line + '\n')


def done(code, reason, detail=''):
    s = summary(); print(f'{reason}{": " + detail if detail else ""} | {json.dumps(s)}', flush=True)
    if a.log: open(a.log, 'a').write(json.dumps(dict(s, event=reason, detail=detail)) + '\n')
    c.loop_stop(); c.disconnect(); sys.exit(code)


c = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2); c.username_pw_set('bblp', CODE)
c.tls_set(cert_reqs=ssl.CERT_NONE); c.tls_insecure_set(True); c.on_message, c.on_connect = on_msg, on_con
c.reconnect_delay_set(2, 30); c.connect_async(IP, 8883, 30); c.loop_start()

start = time.time(); last_line = last_push = 0.0; progress, progress_at = None, time.time()
while True:
    time.sleep(2); now = time.time()
    if not state:
        if now - start > 180: done(2, 'SILENT', 'no report since starting')
        continue
    if now - last_msg[0] > 180: done(2, 'SILENT', f'no report for {int(now - last_msg[0])} s')
    if now - last_push > 60 and c.is_connected(): pushall(c); last_push = now
    s = summary(); st = s['state']
    if st == 'FINISH': done(0, 'FINISHED')
    if st == 'IDLE': done(0, 'IDLE', 'no job running (never started, or cancelled)')
    if st in ('PAUSE', 'FAILED'): done(3, 'PROBLEM', st)
    if state.get('print_error'): done(3, 'PROBLEM', f"print_error {s['print_error']}")
    new = [h for h in s['hms'] if h not in IGNORE]
    if new: done(3, 'PROBLEM', 'HMS ' + ','.join(new))
    if a.until_layer and (s['layer'] or 0) >= a.until_layer: done(0, 'LAYER', f"layer {s['layer']} reached")
    sig = (s['layer'], s['percent'], s['minutes_left'])
    if sig != progress or st != 'RUNNING' or s['stage'] not in (0, None): progress, progress_at = sig, now
    elif now - progress_at > a.stall_minutes * 60: done(4, 'STALLED', f'no progress for {int((now - progress_at) / 60)} min')
    if now - last_line >= a.every: say(s); last_line = now
    if now - start > a.max_minutes * 60: done(0, 'QUIET', f'{a.max_minutes:g} min, all normal')
