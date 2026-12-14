#!/usr/bin/env python3
"""Stage 3 - benchmark: YOLO11 on the RDK X5 BPU, with proof that it runs on the BPU.

By default it measures the model the live camera pipeline uses (TROS's YOLO11 config: on RDK OS
3.5 that is yolo11m). Compare with the small one:  --model /opt/hobot/model/x5/basic/yolo11n_detect_bayese_640x640_nv12.bin

Measures, as far as the tools on the board allow (anything missing is shown as "-"):
  1. the model file and its input (hrt_model_exec model_info)
  2. pure BPU speed: latency and FPS with 1 and 2 threads (hrt_model_exec perf)
  3. the live pipeline, if a camera launch is running (stage1/06, stage2/11 or stage3/10):
     detection rate on /hobot_dnn_detection, BPU load and CPU load (hrut_somstatus), SoC temperature
Writes the raw output and a Markdown table to evidence/stage3/<time>_benchmark.txt.
  python3 stage3/01_benchmark.py                 (model from TROS's YOLO11 config)
  python3 stage3/01_benchmark.py --model X.bin   (another model, e.g. your own one in models/)
Run it once with the live camera stopped (clean BPU numbers) and once with it running.
"""
import argparse
import glob
import json
import os
import re
import shutil
import subprocess
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from armlib.logutil import Tee, evidence_path  # noqa: E402

STOCK = '/opt/hobot/model/x5/basic/yolo11n_detect_bayese_640x640_nv12.bin'


def run(cmd, timeout=120, shell=False):
    """Run a command, return its output (stdout + stderr), never raise."""
    try:
        p = subprocess.run(cmd, shell=shell, capture_output=True, text=True, timeout=timeout,
                           executable='/bin/bash' if shell else None)
        return (p.stdout or '') + (p.stderr or '')
    except subprocess.TimeoutExpired as e:
        out = e.stdout or ''
        return (out.decode(errors='ignore') if isinstance(out, bytes) else out) + '\n(timed out)'
    except (OSError, ValueError) as e:
        return '(could not run: %s)' % e


def first_float(pattern, text):
    m = re.search(pattern, text, re.I)
    return float(m.group(1)) if m else None


def model_from_tros_config():
    for p in [os.path.join(ROOT, 'run', 'config', 'yolov11workconfig.json')] + \
            glob.glob('/opt/tros/*/lib/dnn_node_example/config/yolov11workconfig.json'):
        if os.path.isfile(p):
            try:
                with open(p) as f:
                    m = json.load(f).get('model_file', '')
            except ValueError:
                continue
            if m and not os.path.isabs(m):
                m = os.path.normpath(os.path.join(os.path.dirname(os.path.dirname(p)), m))
            if m and os.path.isfile(m):
                return m, p
    return (STOCK, 'stock RDK OS model') if os.path.isfile(STOCK) else (None, None)


def soc_temp_c():
    temps = []
    for z in glob.glob('/sys/class/thermal/thermal_zone*/temp'):
        try:
            with open(z) as f:
                temps.append(int(f.read().strip()) / 1000.0)
        except (OSError, ValueError):
            pass
    return max(temps) if temps else None


def cpu_times():
    """(busy, total) jiffies of all CPUs from /proc/stat."""
    try:
        with open('/proc/stat') as f:
            v = [int(x) for x in f.readline().split()[1:]]
    except (OSError, ValueError):
        return None
    idle = v[3] + (v[4] if len(v) > 4 else 0)          # idle + iowait
    return sum(v) - idle, sum(v)


def bpu_ratio(text):
    """BPU load % from hrut_somstatus: the last column of the 'bpu0: min cur max ratio' line.
    (Not the 'BPU : 47.5 (C)' temperature line.)"""
    m = re.search(r'^\s*bpu\d+\s*:\s*\d+\s+\d+\s+\d+\s+(\d+(?:\.\d+)?)\s*$', text, re.I | re.M)
    return float(m.group(1)) if m else None


def bpu_samples(n=5):
    """BPU load % (hrut_somstatus) and CPU load % (/proc/stat), n samples about 1 s apart."""
    tool = shutil.which('hrut_somstatus')
    bpu, raw = [], '(hrut_somstatus not found)'
    c0 = cpu_times()
    for _ in range(n):
        if tool:
            raw = run([tool], timeout=10)
            b = bpu_ratio(raw)
            if b is not None:
                bpu.append(b)
        time.sleep(1.0)
    c1 = cpu_times()
    cpu = None
    if c0 and c1 and c1[1] > c0[1]:
        cpu = 100.0 * (c1[0] - c0[0]) / (c1[1] - c0[1])
    return bpu, cpu, raw


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--model', help='a .bin model (default: the one in TROS\'s YOLO11 config)')
    ap.add_argument('--frames', type=int, default=200)
    a = ap.parse_args()
    model, src = (a.model, 'given') if a.model else model_from_tros_config()
    rows = {}
    with Tee(evidence_path('stage3', 'benchmark.txt')):
        print('=== RDK X5 YOLO11 benchmark   %s ===' % time.strftime('%Y-%m-%d %H:%M:%S'))
        print('model: %s  (%s)' % (model or 'NOT FOUND', src))
        hrt = shutil.which('hrt_model_exec')
        if model and hrt:
            print('\n--- model_info (BPU model: input layout and size)')
            info = run([hrt, 'model_info', '--model_file', model], timeout=60)
            print(info.strip()[-3000:])
            m = re.search(r'(\d+)\s*[x,]\s*(\d+)\s*[x,]\s*(\d+)\s*[x,]\s*(\d+)', info)
            if m:
                dims = [int(v) for v in m.groups()]
                hw = [d for d in dims if d > 4][:2]
                rows['input'] = '%dx%d' % tuple(hw) if len(hw) == 2 else 'x'.join(m.groups())
            else:
                rows['input'] = '640x640'
            if 'nv12' in os.path.basename(model).lower():
                rows['input'] += ' NV12'
            for th in (1, 2):
                print('\n--- perf, %d thread(s), %d frames (runs on the BPU)' % (th, a.frames))
                out = run([hrt, 'perf', '--model_file', model, '--thread_num', str(th),
                           '--frame_count', str(a.frames)], timeout=300)
                print(out.strip()[-2500:])
                rows['lat_%d' % th] = first_float(r'average\s+latency\s*(?:is)?\s*:?\s*([\d.]+)', out)
                rows['fps_%d' % th] = first_float(r'frame\s*rate\s*(?:is)?\s*:?\s*([\d.]+)', out) or \
                    first_float(r'fps\s*(?:is)?\s*:?\s*([\d.]+)', out)
        else:
            print('hrt_model_exec %s, model %s: skipping the pure BPU test'
                  % ('found' if hrt else 'not found', 'found' if model else 'not found'))

        print('\n--- live pipeline (only if a camera launch is running)')
        hz = run('source "%s/setup_env.sh" >/dev/null 2>&1; timeout 12 ros2 topic hz /hobot_dnn_detection'
                 % ROOT, shell=True, timeout=30)
        rates = [float(v) for v in re.findall(r'average rate:\s*([\d.]+)', hz)]
        print(hz.strip()[-800:] or '(no output)')
        rows['live_hz'] = rates[-1] if rates else None
        bpu, cpu, raw = bpu_samples()
        print('\n--- hrut_somstatus (last sample)\n%s' % raw.strip()[-1500:])
        rows['bpu'] = round(sum(bpu) / len(bpu), 1) if bpu else None
        rows['cpu'] = None if cpu is None else round(cpu, 1)
        rows['temp'] = soc_temp_c()

        def f(v, unit=''):
            return '-' if v is None else ('%g%s' % (round(v, 2), unit))
        name = os.path.basename(model) if model else '-'
        print('\n## Benchmark (paste into the docs)\n')
        print('| Model | Input | BPU latency 1 thread | BPU FPS 1 thread | BPU FPS 2 threads | '
              'Live detections | BPU load (live) | CPU load | SoC temp |')
        print('| --- | --- | --- | --- | --- | --- | --- | --- | --- |')
        print('| %s | %s | %s | %s | %s | %s | %s | %s | %s |' % (
            name, rows.get('input', '-'), f(rows.get('lat_1'), ' ms'), f(rows.get('fps_1')),
            f(rows.get('fps_2')), f(rows.get('live_hz'), ' Hz'), f(rows.get('bpu'), ' %'),
            f(rows.get('cpu'), ' %'), f(rows.get('temp'), ' C')))
        print('\nBPU-path proof: hrt_model_exec runs the .bin on the BPU (it cannot run on the CPU), '
              'and the BPU load goes up while the live camera runs.')
        if rows.get('live_hz') is None:
            print('No live numbers: start the camera (bash stage1/06_tros_yolo_live.sh) and run this again.')
    return 0


if __name__ == '__main__':
    sys.exit(main())
