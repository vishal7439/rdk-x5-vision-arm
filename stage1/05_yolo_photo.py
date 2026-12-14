#!/usr/bin/env python3
"""Stage 1 / Challenge 3 - First AI task: YOLO11n object detection on the BPU.

Takes a photo with the IMX219 (or uses --image) and runs the official RDK X5
YOLO11 sample on it. Result picture and log go to evidence/stage1/.
  python3 stage1/05_yolo_photo.py
  python3 stage1/05_yolo_photo.py --image my_table.jpg
"""
import argparse
import os
import subprocess
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from armlib.logutil import evidence_path  # noqa: E402

SAMPLE = '/app/pydev_demo/02_detection_sample/02_ultralytics_yolo11'
MODEL = '/opt/hobot/model/x5/basic/yolo11n_detect_bayese_640x640_nv12.bin'


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--image', help='use this picture instead of taking one')
    ap.add_argument('--score', default='0.25', help='confidence threshold')
    a = ap.parse_args()
    if not os.path.isfile(os.path.join(SAMPLE, 'ultralytics_yolo11.py')):
        print('Official sample not found in %s. Update RDK OS (RDK Studio > flash the latest image).' % SAMPLE)
        return 1
    if not os.path.isfile(MODEL):
        print('Note: %s not found; the sample will use its own default model path.' % MODEL)

    img = os.path.abspath(a.image) if a.image else evidence_path('stage1', 'yolo_input.jpg')
    if not a.image:
        from armlib.camera import capture
        print('Taking a photo with the IMX219 ...')
        capture(img)
    out = evidence_path('stage1', 'yolo_result.jpg')
    log = evidence_path('stage1', 'yolo_log.txt')
    cmd = ['python3', 'ultralytics_yolo11.py', '--test-img', img, '--img-save-path', out,
           '--score-thres', a.score]
    if os.path.isfile(MODEL):
        cmd += ['--model-path', MODEL]
    print('Running on the BPU:', ' '.join(cmd))
    t0 = time.time()
    r = subprocess.run(cmd, cwd=SAMPLE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    dt = time.time() - t0
    with open(log, 'w') as f:
        f.write('command: %s\nworking dir: %s\nexit code: %d\nwall time: %.2f s\n\n%s'
                % (' '.join(cmd), SAMPLE, r.returncode, dt, r.stdout))
    print(r.stdout[-3000:])
    print('exit code %d, %.2f s total (includes loading the model)' % (r.returncode, dt))
    print('Input : %s\nResult: %s\nLog   : %s' % (img, out, log))
    if r.returncode != 0:
        print('The sample failed. Run it alone to see why:\n  cd %s && python3 ultralytics_yolo11.py' % SAMPLE)
    return r.returncode


if __name__ == '__main__':
    sys.exit(main())
