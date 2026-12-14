#!/usr/bin/env python3
"""Stage 2 - calibrate every joint with the horns already fitted, one joint at a time.

Order: M5 base, M4 shoulder, M3 elbow, M2 wrist roll, M1 gripper. For each joint:
  1. Wiggle: the joint moves a little and back. You confirm the RIGHT joint moved
     (this also catches a servo in the wrong channel) and which way it went.
  2. Pose A: press + / - until it matches a pose you can see, then type y + Enter.
  3. Pose B (optional): 90 deg away from A, then y + Enter. This also measures the servo's
     real travel (MG996R are rarely exactly 180 deg; some 20 kg servos are 270 deg types).
Finished joints keep holding, so the arm never drops. The CAD safety rules are not used
while you calibrate (they need calibrated joints), so move in small steps.

At the end you see old and new values, and nothing is written until you say yes.
config/arm.json is backed up first (config/arm.json.<time>.bak). The log goes to evidence/stage2/.

  python3 stage2/00_calibrate_joints.py                  (all five joints)
  python3 stage2/00_calibrate_joints.py --joints m4,m3   (only these; the others just hold)
  python3 stage2/00_calibrate_joints.py --dry-run        (no hardware)

Keys while you move a joint (with or without Enter after them, Enter alone does nothing):
                       +  /  -     move the joint (+++ = three steps; UP / DOWN arrows work too)
                       1  2  5  0  step 1, 2, 5 or 10 deg (LEFT / RIGHT arrows work too)
                       y           THIS IS THE POSE (type it twice if you did not move the joint)
                       s           skip            r   release all servos and stop
Ctrl+C stops at once and the joints keep holding. Keep a hand on the servo power switch.
"""
import argparse
import os
import shutil
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from armlib import jointcal as jcal  # noqa: E402
from armlib import safety  # noqa: E402
from armlib.config import ARM_CONFIG, JOINT_ORDER, load_arm_config, load_json, save_json  # noqa: E402
from armlib.keys import RawKeys  # noqa: E402
from armlib.logutil import Tee, evidence_path, stamp  # noqa: E402
from armlib.pca9685 import PCA9685  # noqa: E402

ORDER = ('m5', 'm4', 'm3', 'm2', 'm1')
STEPS = [1, 2, 5, 10]
WIGGLE_DEG = 10.0
GLIDE_DPS = 25.0
RATE_HZ = 50.0

# What each joint's poses look like. CAD angles: see armlib/kinematics.py.
# soft = rough CAD range the joint may be nudged in (from the CAD's servo travel notes).
# hold = where the joint waits while the next joints are calibrated.
SPEC = {
    'm5': {'plus': 'turn ANTICLOCKWISE seen from above (to the arm\'s left, when you stand behind it facing the camera stand)',
           'a': (0.0, 'arm pointing straight FORWARD, at the camera stand'),
           'b': 'arm pointing straight LEFT or straight RIGHT (90 deg from forward)',
           'soft': (-100.0, 100.0), 'hold': 0.0},
    'm4': {'plus': 'lift the upper arm UP',
           'a': (90.0, 'upper arm straight UP (vertical). A phone level app on the upper arm helps'),
           'b': 'upper arm LEVEL, pointing forward. Stop and press s if the fingers get near the '
                'table or the camera stand',
           'soft': (-45.0, 125.0), 'hold': 90.0},
    'm3': {'plus': 'tilt the forearm BACKWARD (away from the camera stand)',
           'a': (0.0, 'forearm straight in line with the upper arm (the whole arm points up)'),
           'b': 'forearm LEVEL, bent 90 deg forward or backward (use whichever side the servo reaches)',
           'soft': (-100.0, 100.0), 'hold': -90.0},
    'm2': {'plus': 'roll the gripper CLOCKWISE (stand behind the arm, look along the forearm at the gripper)',
           'a': (0.0, 'gripper plate LEVEL, as when you fitted the horn (fingers side by side, left and right)'),
           'b': 'gripper plate VERTICAL (rolled 90 deg either way)',
           'soft': (-100.0, 100.0), 'hold': 0.0},
    'm1': {'plus': 'OPEN the fingers',
           'a': (0.0, 'fingers PARALLEL and just touching (closed, not squeezing)'),
           'b': None, 'soft': (-10.0, 40.0), 'hold': 0.0},
}


class Stop(Exception):
    """Stop the run. released=True: 'r' was pressed and every servo is limp."""

    def __init__(self, released):
        super().__init__()
        self.released = released


class Rig:
    """The PCA9685 plus the last pulse sent to every joint."""

    def __init__(self, cfg, dry_run):
        p = cfg['pca9685']
        self.cfg = cfg
        self.dry = dry_run
        self.pca = PCA9685(p.get('i2c_bus', 'auto'), p.get('address', 0x40), p.get('pwm_freq_hz', 50),
                           p.get('osc_hz', 25e6), dry_run=dry_run, log=lambda *a: None)
        self.us = {}

    def ch(self, n):
        return self.cfg['joints'][n]['channel']

    def send(self, n, us):
        self.pca.set_pulse_us(self.ch(n), us)
        self.us[n] = us

    def glide(self, n, us_to, seconds=None):
        us0 = self.us.get(n, us_to)
        jc = self.cfg['joints'][n]
        if seconds is None:
            deg = abs(jcal.nominal_deg(jc, us_to) - jcal.nominal_deg(jc, us0))
            seconds = deg / GLIDE_DPS
        steps = max(1, int(seconds * RATE_HZ))
        for i in range(1, steps + 1):
            a = i / steps
            a = a * a * (3 - 2 * a)
            self.send(n, us0 + (us_to - us0) * a)
            time.sleep(1.0 / RATE_HZ)

    def release(self):
        self.pca.all_off()
        self.us = {}

    def close(self):
        self.pca.close()


def yes(prompt):
    """Asks again until the answer is y or n."""
    while True:
        a = input(prompt + ' (y/n): ').strip().lower()
        if a in ('y', 'yes'):
            return True
        if a in ('n', 'no'):
            return False
        print('  Please type y or n, then Enter.')


def nudge(rig, n, jc, direction, est0, us_start, goal_text):
    """Key loop. Returns (pulse, stopped_at_servo_end) on y, or (None, False) for skip."""
    soft = SPEC[n]['soft']
    span = jc['max_us'] - jc['min_us']
    si = 2
    at_end = False
    s = jcal.nominal_deg(jc, us_start)
    s0 = s
    print('\n  Move it to: %s' % goal_text)
    print('  + / - move   1 2 5 0 = step 1/2/5/10 deg   y = THIS IS THE POSE   s = skip   r = release all')
    print('  (Enter alone does nothing here. Arrow keys work too: UP/DOWN move, LEFT/RIGHT step)')

    def est():
        return est0 + (s - s0) / direction

    def show(note=''):
        print('  %s  servo %6.1f deg  %4.0f us   about %+6.1f deg   step %d%s'
              % (n.upper(), s, rig.us[n], est(), STEPS[si], note))

    show()
    unmoved_y = False
    last = None
    with RawKeys() as keys:
        while True:
            k = keys.get(0.2)
            if k is None:
                continue
            prev, last = last, k
            if k in ('\n', '\r'):
                if prev in (None, '\n', '\r'):       # Enter on its own (not after a key): remind
                    print('  (Enter does nothing here: + / - to move, y when it is at the pose)')
                continue
            if k in ('y', 'Y'):
                if abs(rig.us[n] - us_start) < 0.5 and not unmoved_y:
                    unmoved_y = True
                    print('  You have not moved it yet. Is it ALREADY exactly at that pose?')
                    print('  Type y again to use it as it is, or + / - to move it first.')
                    continue
                keys.drain(0.4)                       # swallow the Enter typed after y
                return rig.us[n], at_end
            unmoved_y = False
            if k in ('s', 'S'):
                keys.drain(0.4)
                return None, False
            if k in ('r', 'R'):
                rig.release()
                raise Stop(released=True)
            if k in ('1', '2', '5', '0'):
                si = {'1': 0, '2': 1, '5': 2, '0': 3}[k]
                show()
                continue
            if k == 'LEFT':
                si = max(0, si - 1)
                show()
                continue
            if k == 'RIGHT':
                si = min(len(STEPS) - 1, si + 1)
                show()
                continue
            if k in ('UP', '+', '='):
                sign = 1
            elif k in ('DOWN', '-', '_'):
                sign = -1
            else:
                if k == 'ESC' or not k.isspace():
                    what = ('ESC %r' % keys.last_escape) if k == 'ESC' else repr(k)
                    print('  key %s does nothing here. + / - move, 1 2 5 0 step, y = this is the pose.' % what)
                continue
            s_new = s + direction * sign * STEPS[si]
            e_new = est0 + (s_new - s0) / direction
            if not 0.0 <= s_new <= jc['travel_deg']:
                at_end = True
                show('   <- servo end, it cannot go further (try the other side, or press s)')
                continue
            if not soft[0] <= e_new <= soft[1]:
                show('   <- outside the safe range for this joint (%+.0f .. %+.0f)' % soft)
                continue
            s = s_new
            at_end = False
            rig.glide(n, jc['min_us'] + span * s / jc['travel_deg'], seconds=0.15)
            show()


def wiggle(rig, n, jc):
    """Small move and back. Returns +1 / -1 (direction), or None if the wrong joint moved."""
    sp = SPEC[n]
    us0 = rig.us[n]
    s0 = jcal.nominal_deg(jc, us0)
    s1 = s0 + WIGGLE_DEG if s0 + WIGGLE_DEG <= jc['travel_deg'] else s0 - WIGGLE_DEG
    while True:
        input('\n  Watch the %s. Press Enter: it moves a little and comes back. ' % jc['label'])
        rig.glide(n, jcal.us_of(jc, s1), seconds=0.4)
        time.sleep(0.4)
        rig.glide(n, us0, seconds=0.4)
        if yes('  Did the %s move?' % jc['label']):
            break
        while True:
            other = input('  Which joint moved? Type 1-5 (M1 gripper ... M5 base), or 0 if nothing moved: ')
            other = other.strip().lower().lstrip('m')
            if other in ('0', '1', '2', '3', '4', '5'):
                break
            print('  Please type one number: 0, 1, 2, 3, 4 or 5.')
        if other == n[1]:
            print('  That is the %s itself, so it did move.' % jc['label'])
            break
        if other == '0':
            print('  Nothing moved: check the servo power switch and the plug on channel %d.' % jc['channel'])
            if yes('  Try the wiggle again?'):
                continue
            return None
        print('  Channel %d drives M%s, not %s. Switch off and swap the plugs so each servo is in '
              'its own channel (M1=0, M2=1, M3=2, M4=3, M5=4).' % (jc['channel'], other, jc['label']))
        return None
    went_plus = yes('  Did it %s?' % sp['plus'])
    up = 1 if s1 > s0 else -1                      # +1 if the wiggle raised the servo angle
    return up if went_plus else -up


def calibrate_joint(rig, n, jc):
    """Returns (new_jc, info) or None if skipped."""
    sp = SPEC[n]
    print('\n' + '=' * 70)
    print('%s   (channel %d)' % (jc['label'], jc['channel']))
    print('=' * 70)
    if input('Press Enter to calibrate it, or s + Enter to skip it: ').strip().lower() == 's':
        return None
    direction = wiggle(rig, n, jc)
    if direction is None:
        raise Stop(released=False)
    print('  OK: a bigger pulse moves it the %s way. UP will now %s.'
          % ('+' if direction > 0 else '-', sp['plus'].split(' (')[0].lower()))
    work = dict(jc)
    work['direction'] = direction
    est0 = jcal.cad_of_us(work, rig.us[n])         # rough guess from the old centre value
    ca, text_a = sp['a']
    us_a, _ = nudge(rig, n, work, direction, est0, rig.us[n], text_a)
    if us_a is None:
        print('  skipped: %s keeps its old values' % jc['label'])
        return None
    pts_b = None
    if sp['b']:
        print('\n  Pose B makes it more exact and measures the real servo travel: %s' % sp['b'])
        if input('  Press b + Enter to do it, or just Enter to skip: ').strip().lower() == 'b':
            us_b, b_end = nudge(rig, n, work, direction, ca, us_a, sp['b'])   # pose A is now known exactly
            if us_b is not None:
                moved = (jcal.nominal_deg(work, us_b) - jcal.nominal_deg(work, us_a)) / direction
                s_b = jcal.nominal_deg(work, us_b)
                if b_end or s_b < 1.0 or s_b > work['travel_deg'] - 1.0:
                    print('  Pose B was stopped by the servo end, so it may be short of the real pose: ignored.')
                    print('  (Next time use a smaller step near the end, or the other side.)')
                elif 55.0 <= abs(moved) <= 135.0:
                    pts_b = (ca + (90.0 if moved > 0 else -90.0), us_b)
                else:
                    print('  Pose B is about %.0f deg from A, not near 90: ignored.' % abs(moved))
    try:
        new, info = jcal.fit(jc, direction, (ca, us_a), pts_b)
    except jcal.CalError as e:
        print('  Pose B not used: %s' % e)
        new, info = jcal.fit(jc, direction, (ca, us_a), None)
    print('\n  %s result:' % jc['label'])
    for key in ('direction', 'cad_at_center', 'servo_center_deg', 'travel_deg'):
        print('    %-17s %8s  ->  %s' % (key, jc[key], new[key]))
    if info['travel_measured'] and new['travel_deg'] > 225:
        print('    This servo turns about %.0f deg: it looks like a 270 deg type.' % new['travel_deg'])
    print('    the servo can reach %+.1f .. %+.1f deg (limits %s)' % (info['reach'][0], info['reach'][1], jc['limits']))
    if info['limits_outside_reach']:
        print('    note: part of the limits is past the servo end; moves there will be refused')
    return new, info


def hold(rig, n, jc):
    """Glide a joint to the pose it waits in while the next joints are calibrated."""
    lo, hi = jcal.reach(jc)
    target = min(max(SPEC[n]['hold'], lo + 2.0), hi - 2.0)
    us = jcal.us_for_cad(jc, target)
    if us is not None and abs(us - rig.us.get(n, us)) > 1.0:
        print('  %s moves to %+.0f deg and holds there.' % (jc['label'], target))
        rig.glide(n, us)
    return target


def glide_home(rig, cfg, state):
    """All joints together to the home pose, checked against the table and reach rules."""
    goal = {n: float(v) for n, v in cfg['poses']['home'].items()}
    check_cfg = {k: v for k, v in cfg.items()}
    # M4 starts above 50 (only the old overhead stand needed that rule), and M3 may only reach
    # a little short of level, so the forearm rule is checked here: never higher than at the start.
    check_cfg['rules'] = dict(cfg.get('rules', {}), camera_stand_fitted=False, forearm_never_above_level=False)
    forearm_max = max(0.0, state['m4'] + state['m3']) + 0.5
    check_cfg['joints'] = {n: dict(cfg['joints'][n], limits=list(SPEC[n]['soft'])) for n in JOINT_ORDER}
    t = max(abs(goal[n] - state[n]) for n in JOINT_ORDER) / GLIDE_DPS
    steps = max(1, int(t * RATE_HZ))
    for i in range(1, steps + 1):
        a = i / steps
        a = a * a * (3 - 2 * a)
        j = {n: state[n] + (goal[n] - state[n]) * a for n in JOINT_ORDER}
        bad = safety.problems(j, check_cfg)
        if cfg.get('rules', {}).get('forearm_never_above_level', True) and j['m4'] + j['m3'] > forearm_max:
            bad.append('forearm above level (M4 + M3 = %.1f)' % (j['m4'] + j['m3']))
        if bad:
            print('  Stopped on the way home: %s' % '; '.join(bad))
            return False
        pulses = {n: jcal.us_for_cad(cfg['joints'][n], j[n]) for n in JOINT_ORDER}
        if None in pulses.values():
            print('  Stopped on the way home: a joint reached its servo end')
            return False
        for n in JOINT_ORDER:
            rig.send(n, pulses[n])
        time.sleep(1.0 / RATE_HZ)
    return True


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--joints', default='m5,m4,m3,m2,m1', help='comma list, e.g. m4,m3 (default: all)')
    ap.add_argument('--dry-run', action='store_true')
    a = ap.parse_args()
    chosen = [s.strip().lower() for s in a.joints.split(',') if s.strip()]
    bad = [s for s in chosen if s not in ORDER]
    if bad:
        print('Unknown joint(s): %s. Use m1..m5.' % ', '.join(bad))
        return 2
    cfg = load_arm_config()
    old = {n: dict(cfg['joints'][n]) for n in JOINT_ORDER}
    new_joints, infos = {}, {}
    print(__doc__)
    print('Plugs: M1 gripper = channel 0, M2 wrist = 1, M3 elbow = 2, M4 shoulder = 3, M5 base = 4.')
    print('Hold the arm roughly in the pose you fitted the horns in: base forward, upper arm 40 deg up,')
    print('forearm in line, gripper plate level, fingers closed. Servo power ON.')
    input('Press Enter: all five joints go to their centre and hold. ')
    with Tee(evidence_path('stage2', 'joint_calibration.txt')):
        rig = Rig(cfg, a.dry_run)
        state = {}
        try:
            if a.dry_run:
                print('Dry run: no I2C, nothing really moves')
            else:
                print('PCA9685 on /dev/i2c-%s at 0x%02X' % (rig.pca.bus_no, rig.pca.address))
            for n in ORDER:                       # every joint to its centre pulse at once
                jc = cfg['joints'][n]
                rig.send(n, jcal.us_of(jc, jc['servo_center_deg']))
            time.sleep(0.5)
            for n in ORDER:
                jc = cfg['joints'][n]
                if n in chosen:
                    res = calibrate_joint(rig, n, jc)
                    if res:
                        new_joints[n], infos[n] = res
                        jc = new_joints[n]
                else:
                    print('\n%s: not calibrated this time (old values).' % jc['label'])
                state[n] = hold(rig, n, jc)

            print('\n' + '=' * 70)
            if not new_joints:
                print('Nothing was calibrated, so nothing to save.')
            else:
                print('Summary (CAD angle at the servo centre, direction, servo travel):')
                for n in ORDER:
                    if n in new_joints:
                        o, w = old[n], new_joints[n]
                        print('  %-22s cad_at_center %7.2f -> %7.2f   direction %2d -> %2d   travel %6.1f -> %6.1f%s'
                              % (o['label'], o['cad_at_center'], w['cad_at_center'], o['direction'], w['direction'],
                                 o['travel_deg'], w['travel_deg'], '' if infos[n]['travel_measured'] else ' (kept)'))
                print('  points (CAD deg, pulse us): %s'
                      % {n: infos[n]['points'] for n in ORDER if n in infos})
                if yes('\nWrite these values to config/arm.json?'):
                    raw = load_json(ARM_CONFIG)
                    bak = '%s.%s.bak' % (ARM_CONFIG, stamp())
                    shutil.copy2(ARM_CONFIG, bak)
                    for n, w in new_joints.items():
                        for key in ('direction', 'cad_at_center', 'servo_center_deg', 'travel_deg'):
                            raw['joints'][n][key] = w[key]
                        raw['joints'][n]['calibration'] = {'time': time.strftime('%Y-%m-%d %H:%M'),
                                                           'points_cad_us': infos[n]['points']}
                    save_json(ARM_CONFIG, raw)
                    print('Saved config/arm.json (old file kept as %s)' % os.path.relpath(bak))
                else:
                    print('Not saved. config/arm.json is unchanged.')
            for n, w in new_joints.items():                 # glide home with what was measured
                cfg['joints'][n] = w
            print('\nHold the arm. The arm will now glide to the home pose.')
            input('Press Enter to go home (or Ctrl+C to stop here, holding). ')
            if not glide_home(rig, cfg, state):
                print('  The joints keep holding where they are.')
            input('Hold the arm, then press Enter to release the servos (the arm goes limp). ')
            rig.release()
            print('Servos released. Done.')
        except Stop as e:
            if e.released:
                print('\nStopped and released: all servos are limp. Nothing was saved.')
            else:
                print('\nStopped. The joints KEEP HOLDING: hold the arm, switch the servo power off,')
                print('fix the plug, then run this script again. Nothing was saved.')
        except KeyboardInterrupt:
            print('\nStopped by Ctrl+C. The joints KEEP HOLDING where they are.')
            print('Hold the arm and switch the servo power off. Nothing was saved.')
        finally:
            rig.close()
    return 0


if __name__ == '__main__':
    sys.exit(main())
