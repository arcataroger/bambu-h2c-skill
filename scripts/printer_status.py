"""One read-only look at a Bambu Lab printer on the local network, and optionally one camera frame.
usage: printer_status.py [--frame out.jpg] [--log log.jsonl] [--ignore-hms CODE,...]
env:   BAMBU_IP (required), BAMBU_SERIAL (default: Bambu Studio's last selected printer),
       BAMBU_CODE (default: read from Bambu Studio's config), BAMBU_CONF (path to BambuStudio.conf)
It sends only the 'pushall' status request. It never pauses, resumes, stops or starts anything.
Exit code: 0 printing or finished; 3 paused, failed, a print error, or an HMS code not in --ignore-hms; 2 no answer.
The frame comes from Bambu Studio's Go Live stream (ffmpeg.sdp, UDP 127.0.0.1:1234). Close OBS first."""
import sys, os, json, ssl, time, argparse, subprocess, platform
import paho.mqtt.client as mqtt
ap = argparse.ArgumentParser(); ap.add_argument('--frame'); ap.add_argument('--log'); ap.add_argument('--ignore-hms', default='')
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
state = {}
def on_msg(c, u, m):
    try: d = json.loads(m.payload)
    except Exception: return
    if 'print' in d: state.update(d['print'])
def on_con(c, u, f, rc, p=None):
    c.subscribe(f'device/{SN}/report'); c.publish(f'device/{SN}/request', json.dumps({'pushing': {'sequence_id': '0', 'command': 'pushall'}}))
c = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2); c.username_pw_set('bblp', CODE)
c.tls_set(cert_reqs=ssl.CERT_NONE); c.tls_insecure_set(True); c.on_message = on_msg; c.on_connect = on_con
try:
    c.connect(IP, 8883, 30); c.loop_start(); t0 = time.time()
    while time.time() - t0 < 8 and 'gcode_state' not in state: time.sleep(0.2)
    time.sleep(1.0); c.loop_stop(); c.disconnect()
except Exception as e: print('mqtt error:', type(e).__name__, e)
if 'gcode_state' not in state: print('no status from the printer'); sys.exit(2)
dev = state.get('device', {})
T = lambda v: (v & 0xFFFF, v >> 16) if isinstance(v, int) else (None, None)          # low 16 bits now, high 16 bits target
summ = dict(time=time.strftime('%H:%M:%S'), state=state.get('gcode_state'), job=state.get('subtask_name'), percent=state.get('mc_percent'),
            layer=f"{state.get('layer_num')}/{state.get('total_layer_num')}", minutes_left=state.get('mc_remaining_time'),
            bed=T(dev.get('bed', {}).get('info', {}).get('temp')), chamber=T(dev.get('ctc', {}).get('info', {}).get('temp')),
            nozzles=[T(e.get('temp')) for e in dev.get('extruder', {}).get('info', [])],
            part_fan=state.get('cooling_fan_speed'), aux_fan=state.get('big_fan1_speed'), chamber_fan=state.get('big_fan2_speed'),
            print_error=f"{state.get('print_error', 0):08X}", hms=[f"{h['attr']:08X}_{h['code']:08X}" for h in state.get('hms', [])])
print(json.dumps(summ))
if a.log: open(a.log, 'a').write(json.dumps(summ) + '\n')
ok_hms = {x.strip().upper() for x in a.ignore_hms.split(',') if x.strip()}
bad = summ['state'] not in ('RUNNING', 'FINISH', 'PREPARE') or state.get('print_error') or any(h not in ok_hms for h in summ['hms'])
if a.frame:
    sdp = os.path.join(os.path.dirname(conf_path()), 'cameratools', 'ffmpeg.sdp').replace('\\', '/')
    try:
        r = subprocess.run(['ffmpeg', '-y', '-hide_banner', '-loglevel', 'error', '-protocol_whitelist', 'file,udp,rtp', '-i', sdp,
                            '-ss', '3', '-frames:v', '1', '-q:v', '3', a.frame], capture_output=True, text=True, timeout=75)
        print('frame saved:', a.frame) if r.returncode == 0 else print('no frame:', r.stderr.strip()[-200:])
    except subprocess.TimeoutExpired: print('no frame: timeout (is Go Live on in Bambu Studio?)')
sys.exit(3 if bad else 0)
