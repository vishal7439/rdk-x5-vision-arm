"""Joint calibration maths for stage2/00_calibrate_joints.py.

A joint maps CAD degrees to a servo pulse like this (see Arm.servo_deg / pulse_us):
    servo_deg = servo_center_deg + direction * (cad - cad_at_center)
    pulse_us  = min_us + (max_us - min_us) * servo_deg / travel_deg

Calibration measures the pulse at one or two poses you can see:
  one pose  (A)     -> direction (from the wiggle) and cad_at_center
  two poses (A, B)  -> also the servo's real travel_deg (MG996R are rarely exactly 180,
                       and some 20 kg servos are 270 deg types)
"""


def nominal_deg(jc, us):
    """Servo angle for a pulse, using the joint's current travel_deg."""
    return (us - jc['min_us']) / float(jc['max_us'] - jc['min_us']) * jc['travel_deg']


def us_of(jc, servo_deg):
    return jc['min_us'] + (jc['max_us'] - jc['min_us']) * servo_deg / float(jc['travel_deg'])


def servo_of_cad(jc, cad):
    return jc['servo_center_deg'] + jc['direction'] * (cad - jc['cad_at_center'])


def cad_of_us(jc, us):
    return jc['cad_at_center'] + (nominal_deg(jc, us) - jc['servo_center_deg']) / jc['direction']


def us_for_cad(jc, cad):
    """Pulse for a CAD angle, or None if the servo can't reach it (outside 0..travel)."""
    s = servo_of_cad(jc, cad)
    if not -1e-6 <= s <= jc['travel_deg'] + 1e-6:
        return None
    return us_of(jc, s)


def reach(jc):
    """CAD range the servo can reach (servo angle 0 .. travel_deg), low to high."""
    a = jc['cad_at_center'] + (0.0 - jc['servo_center_deg']) / jc['direction']
    b = jc['cad_at_center'] + (jc['travel_deg'] - jc['servo_center_deg']) / jc['direction']
    return (min(a, b), max(a, b))


class CalError(ValueError):
    pass


def fit(jc, direction, a, b=None):
    """New joint values from measured poses.

    jc         the joint's current config (dict)
    direction  +1 if a bigger pulse moved the joint the + CAD way (from the wiggle), else -1
    a, b       (cad_deg, pulse_us) of pose A and the optional pose B
    Returns (new_jc, info).  Raises CalError if pose B does not make sense.
    """
    if direction not in (1, -1):
        raise CalError('direction must be 1 or -1')
    span = float(jc['max_us'] - jc['min_us'])
    ca, pa = float(a[0]), float(a[1])
    info = {'points': [[round(ca, 1), round(pa, 1)]]}
    if b is not None:
        cb, pb = float(b[0]), float(b[1])
        if abs(cb - ca) < 20:
            raise CalError('pose B must be well away from pose A')
        us_per_deg = (pb - pa) / (cb - ca)
        if us_per_deg == 0:
            raise CalError('pose A and pose B have the same pulse')
        d = 1 if us_per_deg > 0 else -1
        if d != direction:
            raise CalError('pose B went the opposite way from the wiggle: redo it, or skip it')
        travel = span / abs(us_per_deg)
        if not 120.0 <= travel <= 330.0:
            raise CalError('pose B gives a servo travel of %.0f deg over %d-%d us, which is not '
                           'believable (expected about 180, or 270 for a 270 deg servo)'
                           % (travel, jc['min_us'], jc['max_us']))
        center = travel / 2.0
        info['points'].append([round(cb, 1), round(pb, 1)])
        info['travel_measured'] = True
    else:
        d = direction
        travel = float(jc['travel_deg'])
        center = float(jc['servo_center_deg'])
        info['travel_measured'] = False
    sa = (pa - jc['min_us']) / span * travel
    new = dict(jc)
    new['travel_deg'] = round(travel, 2)
    new['servo_center_deg'] = round(center, 2)
    new['direction'] = d
    new['cad_at_center'] = round(ca - d * (sa - center), 2)
    info['reach'] = [round(v, 1) for v in reach(new)]
    lo, hi = jc['limits']
    info['limits_outside_reach'] = lo < info['reach'][0] - 0.05 or hi > info['reach'][1] + 0.05
    return new, info
