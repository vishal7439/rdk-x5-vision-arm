#!/usr/bin/env python3
"""Stage 2 - taught pick and place: play a sequence of steps (no camera).

Steps come from a JSON file (default config/poses/pick_place.json):
  {"pose": "above_pick"}        a pose taught with 02_jog.py (or home/photo/park)
  {"xyz": [220, -80, 15]}       move the grip point there (mm), optional "m2"
  {"gripper": "open"|"close"}   or {"gripper_deg": 9}, or {"grip_width_mm": 25}
  {"wait": 0.5}                 seconds
  python3 stage2/04_replay.py                 (once)
  python3 stage2/04_replay.py --loops 5       (five times, for the video)
  python3 stage2/04_replay.py --dry-run       (no hardware)
"""
import argparse
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from armlib import kinematics as kin  # noqa: E402
from armlib.config import CONFIG_DIR, load_arm_config, load_json  # noqa: E402
from armlib.logutil import Tee, evidence_path  # noqa: E402
from armlib.motion import move_line  # noqa: E402
from armlib.servos import Arm, UnsafeMove  # noqa: E402

DEFAULT = os.path.join(CONFIG_DIR, 'poses', 'pick_place.json')
TAUGHT = os.path.join(CONFIG_DIR, 'poses', 'taught.json')


def resolve(step, cfg, taught, arm):
    """Turn one step into a joint target dict (or a wait)."""
    if 'pose' in step:
        name = step['pose']
        if name in taught:
            return taught[name]
        if name in cfg['poses']:
            return cfg['poses'][name]
        raise KeyError('pose "%s" not found: teach it with stage2/02_jog.py (key t)' % name)
    if 'gripper' in step:
        return {'m1': cfg['gripper']['open_deg'] if step['gripper'] == 'open' else cfg['gripper']['closed_deg']}
    if 'gripper_deg' in step:
        return {'m1': float(step['gripper_deg'])}
    if 'grip_width_mm' in step:
        return {'m1': kin.grip_angle_for_width(float(step['grip_width_mm']))}
    raise ValueError('unknown step %s' % step)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--file', default=DEFAULT)
    ap.add_argument('--loops', type=int, default=1)
    ap.add_argument('--dry-run', action='store_true')
    a = ap.parse_args()
    cfg = load_arm_config()
    seq = load_json(a.file)
    taught = load_json(TAUGHT) if os.path.isfile(TAUGHT) else {}
    speed = seq.get('speed_dps', cfg['motion']['default_speed_dps'])
    input('Arm near home, servo power ON, object in place, hands clear. Press Enter... ')
    with Tee(evidence_path('stage2', 'replay.txt')):
        arm = Arm(cfg, dry_run=a.dry_run)
        try:
            arm.command(cfg['poses']['home'])
            time.sleep(1.0)
            for loop in range(1, a.loops + 1):
                t0 = time.time()
                for i, step in enumerate(seq['steps'], 1):
                    if 'wait' in step:
                        time.sleep(float(step['wait']))
                        continue
                    if 'xyz' in step:          # straight line in table space
                        move_line(arm, step['xyz'], step.get('m2'), speed_dps=speed)
                    else:
                        arm.move_to(resolve(step, cfg, taught, arm), speed)
                    print('loop %d step %2d %-34s grip at %s mm' % (loop, i, str(step)[:34],
                          [round(v) for v in kin.tcp(arm.state)]))
                print('loop %d done in %.1f s' % (loop, time.time() - t0))
            arm.move_to(cfg['poses']['park'])
        except (UnsafeMove, kin.IKError, KeyError, ValueError) as e:
            print('STOPPED: %s' % e)
        except KeyboardInterrupt:
            print('stopped by Ctrl+C')
        finally:
            arm.release()
            arm.close()


if __name__ == '__main__':
    main()
