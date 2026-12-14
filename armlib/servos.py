"""Arm: CAD joint angles -> safe, smooth servo pulses on the PCA9685."""
import time

from . import safety
from .config import JOINT_ORDER, load_arm_config
from .pca9685 import PCA9685


class UnsafeMove(Exception):
    pass


class Arm:
    def __init__(self, cfg=None, dry_run=False, log=print):
        self.cfg = cfg or load_arm_config()
        self.log = log
        p = self.cfg['pca9685']
        self.pca = PCA9685(bus=p.get('i2c_bus', 'auto'), address=p.get('address', 0x40),
                           freq_hz=p.get('pwm_freq_hz', 50), osc_hz=p.get('osc_hz', 25e6),
                           dry_run=dry_run, log=log)
        self.state = None          # last commanded CAD angles; None until the first command
        self.released = True

    # -- angle <-> pulse -----------------------------------------------------
    def servo_deg(self, name, cad_deg):
        jc = self.cfg['joints'][name]
        return jc['servo_center_deg'] + jc['direction'] * (cad_deg - jc['cad_at_center'])

    def pulse_us(self, name, cad_deg):
        jc = self.cfg['joints'][name]
        s = self.servo_deg(name, cad_deg)
        if not 0.0 <= s <= jc['travel_deg']:
            raise UnsafeMove('%s: %.1f deg needs servo angle %.1f, outside 0..%s'
                             % (jc['label'], cad_deg, s, jc['travel_deg']))
        return jc['min_us'] + (jc['max_us'] - jc['min_us']) * s / jc['travel_deg']

    def full(self, target):
        """Fill joints missing from target with the current (or home) angles."""
        base = dict(self.state or self.cfg['poses']['home'])
        base.update({k: float(v) for k, v in target.items() if k in JOINT_ORDER})
        return base

    # -- commands ------------------------------------------------------------
    def command(self, target, check=True):
        """Send every joint now (no smoothing). Raises UnsafeMove if unsafe."""
        j = self.full(target)
        if check:
            bad = safety.problems(j, self.cfg)
            if bad:
                raise UnsafeMove('; '.join(bad))
        pulses = {n: self.pulse_us(n, j[n]) for n in JOINT_ORDER}
        for n in JOINT_ORDER:
            self.pca.set_pulse_us(self.cfg['joints'][n]['channel'], pulses[n])
        self.state = j
        self.released = False
        return j

    def move_to(self, target, speed_dps=None, check=True, ease=True):
        """Glide to target. Every step is checked; stops before an unsafe step."""
        goal = self.full(target)
        if check:
            bad = safety.problems(goal, self.cfg)
            if bad:
                raise UnsafeMove('target: ' + '; '.join(bad))
        if self.state is None or self.released:
            self.log('First command after start or release: jumping straight to the pose.')
            return self.command(goal, check)
        rate = float(self.cfg['motion'].get('rate_hz', 50))
        speed = float(speed_dps or self.cfg['motion'].get('default_speed_dps', 40))
        start = dict(self.state)
        t_need = 0.0
        for n in JOINT_ORDER:
            vmax = min(speed, self.cfg['joints'][n].get('max_speed_dps', speed))
            t_need = max(t_need, abs(goal[n] - start[n]) / max(vmax, 1e-3))
        steps = max(1, int(t_need * rate))
        for i in range(1, steps + 1):
            a = i / steps
            if ease:
                a = a * a * (3 - 2 * a)                   # ease in and out
            j = {n: start[n] + (goal[n] - start[n]) * a for n in JOINT_ORDER}
            if check:
                bad = safety.problems(j, self.cfg)
                if bad:
                    raise UnsafeMove('stopped on the way: ' + '; '.join(bad))
            self.command(j, check=False)
            time.sleep(1.0 / rate)
        return self.state

    def gripper(self, deg, speed_dps=90):
        return self.move_to({'m1': deg}, speed_dps)

    def open_gripper(self):
        return self.gripper(self.cfg['gripper']['open_deg'])

    def close_gripper(self, deg=None):
        return self.gripper(self.cfg['gripper']['closed_deg'] if deg is None else deg)

    def release(self):
        """Stop all pulses: every servo goes limp (the arm will sag)."""
        self.pca.all_off()
        self.released = True

    def close(self):
        self.pca.close()
