"""Safety rules from the CAD checks. Every command goes through problems()."""
import math

from . import kinematics as kin


def problems(j, cfg):
    """Return a list of reasons why joint dict j is unsafe (empty = safe)."""
    out = []
    rules = cfg.get('rules', {})
    for name, jc in cfg['joints'].items():
        if name not in j:
            continue
        lo, hi = jc['limits']
        if not lo - 1e-6 <= j[name] <= hi + 1e-6:
            out.append('%s %.1f deg is outside its limits %s' % (jc.get('label', name), j[name], jc['limits']))
    if all(k in j for k in ('m3', 'm4')):
        if rules.get('camera_stand_fitted', True) and j['m4'] > rules.get('m4_max_with_camera', 50) + 1e-6:
            out.append('M4 above %s deg can reach the camera stand' % rules.get('m4_max_with_camera', 50))
        if rules.get('forearm_never_above_level', True) and j['m4'] + j['m3'] > 1e-6:
            out.append('forearm above level (M4 + M3 = %.1f > 0)' % (j['m4'] + j['m3']))
    if all(k in j for k in ('m2', 'm3', 'm4', 'm5')):
        p = kin.tcp(j)
        r = math.hypot(p[0], p[1])
        if r < rules.get('min_reach_mm', 150):
            out.append('grip point %.0f mm from the base centre (min %s)' % (r, rules.get('min_reach_mm', 150)))
        zmin = float(kin.finger_tip_points(j)[:, 2].min())
        if zmin < rules.get('min_finger_z_mm', 3):
            out.append('finger tips %.1f mm above the table (min %s)' % (zmin, rules.get('min_finger_z_mm', 3)))
    return out


def accept_fn(cfg):
    """For kinematics.ik(accept=...)."""
    return lambda j: problems(j, cfg)
