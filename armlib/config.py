"""Load and save the JSON config files in config/."""
import json
import os

from . import CONFIG_DIR

ARM_CONFIG = os.path.join(CONFIG_DIR, 'arm.json')
TABLE_CALIB = os.path.join(CONFIG_DIR, 'table_calib.json')
JOINT_ORDER = ('m1', 'm2', 'm3', 'm4', 'm5')


def load_json(path):
    with open(path, 'r') as f:
        return json.load(f)


def save_json(path, data):
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    tmp = path + '.tmp'
    with open(tmp, 'w') as f:
        json.dump(data, f, indent=2)
        f.write('\n')
    os.replace(tmp, path)


def load_arm_config(path=None):
    """Read config/arm.json and check that every joint has what it needs."""
    cfg = load_json(path or ARM_CONFIG)
    need = ('channel', 'min_us', 'max_us', 'travel_deg', 'servo_center_deg',
            'cad_at_center', 'direction', 'limits')
    for name in JOINT_ORDER:
        if name not in cfg.get('joints', {}):
            raise ValueError('config: joint %s is missing' % name)
        missing = [k for k in need if k not in cfg['joints'][name]]
        if missing:
            raise ValueError('config: joint %s is missing %s' % (name, ', '.join(missing)))
        if cfg['joints'][name]['direction'] not in (1, -1):
            raise ValueError('config: joint %s direction must be 1 or -1' % name)
    chans = [cfg['joints'][n]['channel'] for n in JOINT_ORDER]
    if len(set(chans)) != len(chans):
        raise ValueError('config: two joints use the same PCA9685 channel')
    cfg.setdefault('rules', {})
    cfg.setdefault('motion', {'rate_hz': 50, 'default_speed_dps': 40})
    cfg.setdefault('gripper', {'open_deg': 30, 'closed_deg': 0})
    return cfg
