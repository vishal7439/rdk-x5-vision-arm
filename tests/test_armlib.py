#!/usr/bin/env python3
"""Checks that need no hardware: kinematics, IK, safety rules, homography and
the PCA9685 driver against a fake I2C bus.  Run:  python3 tests/test_armlib.py"""
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import numpy as np

from armlib import calib, kinematics as kin, pca9685, safety
from armlib.config import load_arm_config

CFG = load_arm_config()
OK = []


def check(name, cond):
    print(('PASS ' if cond else 'FAIL ') + name)
    OK.append(bool(cond))


# 1. forward kinematics matches the CAD viewer's chain at the home pose
home = CFG['poses']['home']
p = kin.tcp(home)
check('FK home grip point = (305.7, 10.3, 126.1) mm, got %s' % np.round(p, 1).tolist(),
      np.allclose(p, [305.7, 10.3, 126.1], atol=0.15))

# 2. safety rules
check('home pose is safe', not safety.problems(home, CFG))
check('photo pose is safe', not safety.problems(CFG['poses']['photo'], CFG))
centre = {'m5': 0, 'm4': 40, 'm3': 0, 'm2': 0, 'm1': 0}
check('servo-centre pose is refused (forearm above level)',
      any('forearm' in s for s in safety.problems(centre, CFG)))
low = {'m5': 0, 'm4': 0, 'm3': -90, 'm2': 0, 'm1': 0}
check('a pose with the fingers under the table is refused',
      any('finger tips' in s for s in safety.problems(low, CFG)))

# 3. inverse kinematics over the table area, z = 15 mm (a small block)
def reaches(x, y, z=15.0):
    try:
        j = kin.ik((x, y, z), accept=safety.accept_fn(CFG))
    except kin.IKError:
        return None
    return float(np.linalg.norm(kin.tcp(j) - np.array([x, y, z])))


errs = [e for e in (reaches(x, y) for x in range(170, 311, 35) for y in range(-140, 141, 70)) if e is not None]
check('IK reaches %d of 25 grid points at z = 15 mm, worst error %.2f mm' % (len(errs), max(errs or [9])),
      len(errs) >= 15 and max(errs) < 0.5)
inner = [(x, y) for x in (180, 220, 260) for y in (-100, 0, 100)]
check('IK reaches the whole calibration square x 180..260, y -100..100',
      all(reaches(x, y) is not None for x, y in inner))

# 4. grip angle helper
a = kin.grip_angle_for_width(25)
check('grip angle for a 25 mm block = %.1f deg (between 5 and 15)' % a, 5 < a < 15)

# 5. homography round trip
H_true = np.array([[0.25, 0.01, -50.0], [0.02, -0.26, 400.0], [1e-5, 2e-5, 1.0]])
px = [(400, 300), (1500, 320), (1480, 900), (420, 880)]
mm = [calib.apply(H_true, *q) for q in px]
H = calib.fit_homography(px, mm)
rms, _ = calib.rms_error(H, px, mm)
u, v = 960, 600
check('homography fit, rms %.4f mm and a fresh point within 0.01 mm' % rms,
      rms < 1e-6 and np.allclose(calib.apply(H, u, v), calib.apply(H_true, u, v), atol=0.01))


# 6. PCA9685 against a fake bus
class FakeBus:
    def __init__(self, n):
        self.regs = {0x00: 0x11}
        self.blocks = []

    def write_byte_data(self, a, r, v):
        self.regs[r] = v

    def read_byte_data(self, a, r):
        return self.regs.get(r, 0)

    def write_i2c_block_data(self, a, r, data):
        self.blocks.append((r, list(data)))

    def close(self):
        pass


os.environ['RDK_ARM_SERVICE'] = '1'      # fake bus, no real servos: skip the rdk-arm service check
pca9685._smbus = FakeBus
pca9685.list_buses = lambda: [0, 5]
chip = pca9685.PCA9685(bus='auto', address=0x40, freq_hz=50)
check('auto bus picks /dev/i2c-5 first', chip.bus_no == 5)
check('prescale 121 for 50 Hz (got %d)' % chip.bus.regs[0xFE], chip.bus.regs[0xFE] == 121)
chip.set_pulse_us(3, 1500)
reg, data = chip.bus.blocks[-1]
ticks = data[2] | (data[3] << 8)
check('1500 us on channel 3 -> register 0x12, %d ticks (expected 307)' % ticks, reg == 0x12 and ticks == 307)

# 7. CAD angle -> pulse mapping (fixed reference values, so a calibrated arm.json still passes)
from armlib.servos import Arm
_REF = {'m4': {'cad_at_center': 40, 'direction': 1}, 'm5': {'cad_at_center': 0, 'direction': -1}}
_ref_joints = dict(CFG['joints'])
for _n, _v in _REF.items():
    _ref_joints[_n] = dict(CFG['joints'][_n], servo_center_deg=90, travel_deg=180, min_us=500, max_us=2500, **_v)
arm = Arm(dict(CFG, joints=_ref_joints), dry_run=True, log=lambda *a: None)
check('M4 at CAD 40 deg = servo centre = 1500 us', abs(arm.pulse_us('m4', 40) - 1500) < 1e-6)
check('M5 at CAD +10 deg (direction -1) = 1388.9 us', abs(arm.pulse_us('m5', 10) - 1388.89) < 0.01)

# 8. pick planner for the app's Pick button (armlib/pickplan.py)
from armlib import pickplan
from armlib.config import load_json

PC = dict(pickplan.DEFAULTS)
plan = pickplan.plan_pick(CFG, 250, -80, pick_cfg=PC, label='cup')
check('pick at (250, -80): %d steps, down from %.0f mm, about %.0f s'
      % (len(plan['steps']), plan['approach_z_mm'], plan['est_s']),
      len(plan['steps']) == 14 and plan['approach_z_mm'] == 70 and plan['est_s'] < 15)
check('the gripper stays closed while carrying (home step keeps M1)',
      plan['steps'][7] == {'pose': 'home', 'keep_gripper': True})
near = pickplan.plan_pick(CFG, 200, -60, pick_cfg=PC)
check('near the base the approach is lowered (%.0f mm)' % near['approach_z_mm'], near['approach_z_mm'] < 70)


def refused(*a, **k):
    try:
        pickplan.plan_pick(CFG, *a, pick_cfg=PC, **k)
    except pickplan.PlanError as e:
        return str(e)
    return ''


check('object in the bin is refused', 'in the bin' in refused(240, 110))
check('object too close to the base is refused', 'too close' in refused(185, 0))
check('object outside the reach ring is refused', 'picks between' in refused(150, 0))
check('grip height under the finger limit is refused', 'outside' in refused(250, 0, grip_z_mm=5))
check('the taught pick_place.json passes the same checks',
      pickplan.simulate(load_json(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                                               'config', 'poses', 'pick_place.json'))['steps'], CFG) > 0)

# 9. ground point under a YOLO box seen by the low front camera (rev 8 stand)
from armlib import calib


def front_camera(width=1920, height=1080, hfov=62.2, tilt=40.0, piv=(400.1, 0.0, 205.0)):
    t = math.radians(tilt)

    def g(x, y, z):                                  # head frame -> table frame (CAD rev 8)
        xr, zr = x * math.cos(t) - z * math.sin(t), x * math.sin(t) + z * math.cos(t)
        return np.array([piv[0] - xr, -y + piv[1], piv[2] + zr])
    eye = g(-7, 0, -22.5)
    fwd = g(-7, 0, -122.5) - eye
    up = g(-107, 0, -22.5) - eye                     # the ribbon (lower) edge is image bottom
    fwd, up = fwd / np.linalg.norm(fwd), up / np.linalg.norm(up)
    right = np.cross(fwd, up)
    f = width / 2 / math.tan(math.radians(hfov / 2))

    def project(p):
        d = np.asarray(p, float) - eye
        z = d @ fwd
        return width / 2 + f * (d @ right) / z, height / 2 - f * (d @ up) / z
    return project


proj = front_camera()
marks = [(180, 100), (180, -100), (260, -100), (260, 100)]
Hf = calib.fit_homography([proj((x, y, 0)) for x, y in marks], marks)


def box_of(cx, cy, r, ht):                            # image box of a cylinder (radius r, height ht)
    pts = [proj((cx + r * math.cos(a), cy + r * math.sin(a), z))
           for a in np.linspace(0, 2 * math.pi, 48, endpoint=False) for z in (0.0, ht)]
    us, vs = [p[0] for p in pts], [p[1] for p in pts]
    return min(us), min(vs), max(us) - min(us), max(vs) - min(vs)


LENS = [391.0, 0.0, 183.3]
errs = {m: [] for m in calib.GROUND_MODES}
errs['solid, lens 10 mm off'] = []
for cx, cy, r, ht in [(200, 0, 20, 40), (250, 40, 20, 40), (270, -60, 20, 40), (220, 90, 20, 40),
                      (240, -100, 12, 70), (260, 110, 30, 25)]:
    b = box_of(cx, cy, r, ht)
    for m in calib.GROUND_MODES:
        gx, gy = calib.box_ground_point(Hf, *b, mode=m, lens=LENS)
        errs[m].append(math.hypot(gx - cx, gy - cy))
    gx, gy = calib.box_ground_point(Hf, *b, mode='solid', lens=[398.0, 5.0, 190.0])
    errs['solid, lens 10 mm off'].append(math.hypot(gx - cx, gy - cy))
check('front camera, objects 25-70 mm tall: box centre off by up to %.0f mm, base point %.0f mm, '
      'solid fit %.1f mm (%.1f mm with the lens 10 mm off)'
      % (max(errs['center']), max(errs['base']), max(errs['solid']), max(errs['solid, lens 10 mm off'])),
      max(errs['solid']) < 3 and max(errs['solid, lens 10 mm off']) < 6 and max(errs['center']) > 12)
flat = calib.box_ground_point(Hf, *box_of(240, 0, 15, 1), mode='base')
check('a flat object lands where it is (%.1f, %.1f)' % flat, math.hypot(flat[0] - 240, flat[1]) < 3)

# joint calibration maths (stage2/00_calibrate_joints.py)
from armlib import jointcal  # noqa: E402
from armlib.servos import Arm  # noqa: E402

jc0 = dict(CFG['joints']['m5'])
true = dict(jc0, travel_deg=194.0, servo_center_deg=97.0, direction=-1, cad_at_center=4.5)
pa, pb = jointcal.us_for_cad(true, 0.0), jointcal.us_for_cad(true, 90.0)
fit2, info2 = jointcal.fit(jc0, -1, (0.0, pa), (90.0, pb))
errs2 = [abs(jointcal.us_for_cad(fit2, c) - jointcal.us_for_cad(true, c)) for c in (-60, -20, 30, 75)]
check('two-pose calibration finds travel %.1f deg, direction %d, pulse error %.2f us'
      % (fit2['travel_deg'], fit2['direction'], max(errs2)),
      abs(fit2['travel_deg'] - 194.0) < 0.1 and fit2['direction'] == -1 and max(errs2) < 0.5)
true1 = dict(jc0, direction=1, cad_at_center=-6.0)
fit1, _ = jointcal.fit(jc0, 1, (0.0, jointcal.us_for_cad(true1, 0.0)))
arm = Arm(dict(CFG, joints=dict(CFG['joints'], m5=fit1)), dry_run=True, log=lambda *a: None)
check('one-pose calibration: cad_at_center %.2f, Arm pulse matches (%.1f us)'
      % (fit1['cad_at_center'], arm.pulse_us('m5', 40.0)),
      abs(fit1['cad_at_center'] + 6.0) < 0.05
      and abs(arm.pulse_us('m5', 40.0) - jointcal.us_for_cad(true1, 40.0)) < 0.5)
try:
    jointcal.fit(jc0, 1, (0.0, pa), (90.0, pb))
    wrong_dir = False
except jointcal.CalError:
    wrong_dir = True
check('a pose B that went the opposite way from the wiggle is refused', wrong_dir)

# VL53L0X driver against a fake I2C chip, and the ToF fusion
from armlib import tof_fusion, vl53l0x  # noqa: E402


class FakeTof:
    """Just enough of a VL53L0X: registers remember what is written, status always ready."""

    def __init__(self, range_mm=250):
        self.reg = {0xC0: 0xEE, 0x92: 0x05, 0x50: 0x06, 0x70: 0x04}
        for i in range(6):
            self.reg[0xB0 + i] = 0xFF
        self.range_mm = range_mm
        self.closed = False

    def read_byte_data(self, addr, r):
        if r == 0x13:
            return 0x07                       # result ready
        if r == 0x00:
            return 0x00                       # start bit cleared
        v = self.reg.get(r, 0)
        return 0x01 if (r == 0x83 and v == 0) else v

    def write_byte_data(self, addr, r, v):
        self.reg[r] = v

    def read_i2c_block_data(self, addr, r, n):
        if r == 0x14 + 10:
            return [(self.range_mm >> 8) & 0xFF, self.range_mm & 0xFF]
        return [self.read_byte_data(addr, r + i) for i in range(n)]

    def write_i2c_block_data(self, addr, r, data):
        for i, v in enumerate(data):
            self.reg[r + i] = v

    def close(self):
        self.closed = True


fake = FakeTof(250)
tof = vl53l0x.VL53L0X(smbus=fake, timing_budget_ms=33)
tof.start_continuous()
far = FakeTof(8190)
tof_far = vl53l0x.VL53L0X(smbus=far)
check('VL53L0X init runs and reads 250 mm; out of range reads None (budget %d us)' % tof.timing_budget_us,
      tof.read_mm() == 250 and tof_far.read_mm() is None and tof.timing_budget_us == 33000)
check('ToF timeout encode/decode round trip',
      all(abs(vl53l0x.decode_timeout(vl53l0x.encode_timeout(m)) - m) <= m * 0.01 + 1 for m in (5, 151, 509, 3000, 20000)))
tof.close()
check('ToF close stops ranging and closes the bus', fake.closed and not tof.continuous)

tcfg = dict(tof_fusion.DEFAULTS)
down = {'m5': 0.0, 'm4': 45.0, 'm3': -135.0, 'm2': 0.0, 'm1': 5.0}           # forearm straight down, lifted
dz = float(tof_fusion.tool_axis(down)[2])
tz = float(kin.tcp(down)[2])
table = tcfg['sensor_behind_tcp_mm'] + tz / -dz
bare = tof_fusion.fuse(table, down, CFG, tcfg)
box = tof_fusion.fuse(table - 50.0, down, CFG, tcfg)
check('ToF fusion, gripper pointing down %.0f mm up: bare table = %.1f mm tall, box = %.1f mm tall'
      % (tz, bare['object_height_mm'], box['object_height_mm']),
      dz < -0.99 and abs(bare['object_height_mm']) < 0.5 and abs(box['object_height_mm'] - 50.0) < 0.5)
held = tof_fusion.fuse(tcfg['sensor_behind_tcp_mm'] - 20.0, down, CFG, tcfg)
check('ToF grab check: holding when something is between the fingers, not over bare table, unknown when open',
      held['holding'] is True and bare['holding'] is False
      and tof_fusion.fuse(table, dict(down, m1=30.0), CFG, tcfg)['holding'] is None)
check('ToF fusion says nothing about height when the gripper points level',
      tof_fusion.fuse(100.0, {'m5': 0, 'm4': 0, 'm3': 0, 'm2': 0, 'm1': 0}, CFG, tcfg)['object_height_mm'] is None)

from armlib.keys import parse_escape  # noqa: E402
check('arrow keys: ESC [ A and ESC O A (RDK Studio) both read as UP/DOWN/LEFT/RIGHT, plain ESC is ESC',
      [parse_escape(q) for q in ('[A', 'OA', '[B', 'OB', '[C', 'OD', '[1;5A', '', 'x')]
      == ['UP', 'UP', 'DOWN', 'DOWN', 'RIGHT', 'LEFT', 'UP', 'ESC', 'ESC'])

# ---- Stage 3 sorter logic (armlib/sorter.py) ----
from armlib import sorter as srt  # noqa: E402
from armlib import pickplan as _pp  # noqa: E402
SC = dict(srt.DEFAULTS)
SC['bins'] = {'A': [240.0, 120.0, 50.0], 'B': [240.0, -120.0, 50.0]}
SC['classes'] = {'cup': 'B'}
PC = _pp.load_pick_config()
trk = srt.Tracker(SC)
for k in range(6):                         # a cup steady at (230, -30), a bottle drifting
    trk.update([{'class': 'cup', 'score': 0.8, 'x_mm': 230 + 0.5 * (k % 2), 'y_mm': -30},
                {'class': 'bottle', 'score': 0.9, 'x_mm': 220, 'y_mm': 20 + 8 * k}], float(k))
st = {t.cls: t for t in trk.stable()}
check('tracker: 2 objects keep IDs 1 and 2; the steady cup is pickable, the drifting bottle is not',
      sorted(trk.tracks) == [1, 2] and 'cup' in st and 'bottle' not in st)
trk.update([{'class': 'cup', 'score': 0.8, 'x_mm': 230, 'y_mm': -30}, {'class': 'person', 'score': 0.9, 'x_mm': 250,
            'y_mm': 0}, {'class': 'bottle', 'score': 0.9, 'x_mm': 240, 'y_mm': 115}], 6.0)
fake = [srt.Track(9, {'class': c, 'score': sc_, 'x_mm': x, 'y_mm': y}, 0.0, 5)
        for c, sc_, x, y in (('person', 0.9, 250, 0), ('bottle', 0.9, 240, 115), ('apple', 0.9, 120, 0),
                             ('cup', 0.6, 230, -30), ('remote', 0.9, 260, 40))]
cs = srt.candidates(fake, SC, PC)
check('choose: person ignored, object in a bin and one out of reach skipped, best score first',
      [t.cls for t in cs] == ['remote', 'cup'])
plan_b = srt.plan_for(fake[3], CFG, SC, PC)
check('plan: the cup goes to bin B (right side), split after the lift at step %d of %d, about %.0f s'
      % (plan_b['split'], len(plan_b['steps']), plan_b['est_s']),
      plan_b['bin'] == 'B' and plan_b['steps'][plan_b['split'] - 1].get('xyz') is not None
      and any('grip_width_mm' in s_ for s_ in plan_b['steps'][:plan_b['split']]))
plan_a = srt.plan_for(fake[4], CFG, SC, PC)
check('plan: other classes go to the default bin A', plan_a['bin'] == 'A')
tgt = {'class': 'cup', 'x_mm': 230.0, 'y_mm': -30.0}
gone = srt.judge_frames(tgt, [[{'class': 'cup', 'score': 0.8, 'x_mm': 238, 'y_mm': -118}]] * 4, SC, PC, 'B')
still = srt.judge_frames(tgt, [[{'class': 'cup', 'score': 0.8, 'x_mm': 231, 'y_mm': -29}]] * 3 + [[]], SC, PC, 'B')
check('judge: gone from its spot and seen in bin B; one empty frame does not count as gone',
      gone['gone'] and gone['seen_in_bin'] and not still['gone'])
sk = srt.SkipList(SC)
sk.failed('cup', 230, -30, 0.0)
first = sk.skipped('cup', 230, -30, 1.0)
sk.failed('cup', 231, -31, 2.0)
check('skip list: a spot is skipped only after %d failed tries' % SC['max_attempts'],
      not first and sk.skipped('cup', 230, -30, 3.0) and not sk.skipped('cup', 230, -30, 100.0))
sm = srt.summary([{'success': True, 'seconds': 12.0}, {'success': False, 'tof_holding': False},
                  {'success': True, 'seconds': 14.0}, {'success': False, 'stage': 'plan'}])
check('summary for the 20-try test: 2 of 4 = 50 %, mean 13 s, 1 ToF miss, 1 refused',
      sm['rate_pct'] == 50.0 and sm['mean_s'] == 13.0 and sm['tof_missed'] == 1 and sm['refused'] == 1)

print('\n%d of %d checks passed' % (sum(OK), len(OK)))
sys.exit(0 if all(OK) else 1)
