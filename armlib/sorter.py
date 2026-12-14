"""Stage 3 sorter logic, without ROS: track what the camera sees, choose the next object,
plan its pick into the bin for its class, and judge whether the pick worked.

Used by ros2_ws/src/rdk_arm/rdk_arm/sorter_node.py and tested in tests/test_armlib.py.
Settings: config/sorter.json (every key is optional; the defaults are below).

The detections come from the table_mapper node (/arm/table_targets_json): a list of
{"class", "score", "x_mm", "y_mm"} in table millimetres (x forward, y to the arm's left).
"""
import math
import os
from collections import deque

from . import CONFIG_DIR
from . import pickplan
from .config import load_json

SORT_CONFIG = os.path.join(CONFIG_DIR, 'sorter.json')
DEFAULTS = {
    'classes': {},              # class -> bin name, e.g. {"bottle": "A", "cup": "B"}
    'bins': {'A': [240.0, 120.0, 50.0]},   # bin name -> where the fingers open [x, y, z] mm
    'default_bin': 'A',         # bin for classes not listed in "classes"
    'sort_all_classes': True,   # False: ignore classes that are not listed
    'ignore_classes': ['person', 'dining table', 'tv', 'laptop', 'keyboard', 'chair'],
    'min_score': 0.5,
    'match_mm': 25.0,           # a detection this close to a track continues that track
    'stable_frames': 5,         # seen in this many frames in a row ...
    'stable_mm': 12.0,          # ... and moving less than this: steady, safe to pick
    'forget_s': 1.5,            # a track not seen for this long is dropped
    'settle_s': 1.5,            # after the arm is home, wait this long before choosing
    'confirm_s': 2.0,           # after a pick, watch this long before judging
    'gone_mm': 35.0,            # judged picked if nothing of its class is this close to where it was
    'max_attempts': 2,          # tries per object before its spot is skipped
    'skip_s': 60.0,             # a skipped spot is ignored for this long
    'max_picks': 0,             # stop after this many attempts (0 = keep sorting; 20 = the 20-try test)
}


def load_sort_config(path=None):
    cfg = dict(DEFAULTS)
    p = path or SORT_CONFIG
    if os.path.isfile(p):
        cfg.update({k: v for k, v in load_json(p).items() if not k.startswith('_')})
    return cfg


def bin_for(cls, cfg):
    """Bin name for a class, or None if this class is not sorted."""
    if cls in cfg.get('ignore_classes', ()):
        return None
    if cls in cfg['classes']:
        return cfg['classes'][cls]
    return cfg['default_bin'] if cfg.get('sort_all_classes', True) else None


def in_any_bin(x, y, cfg, pick_cfg):
    r = float(pick_cfg['bin_radius_mm'])
    return any(math.hypot(x - float(b[0]), y - float(b[1])) <= r for b in cfg['bins'].values())


# -- tracking -------------------------------------------------------------------------------

class Track:
    def __init__(self, tid, d, t, keep):
        self.id = tid
        self.cls = d['class']
        self.score = float(d['score'])
        self.x, self.y = float(d['x_mm']), float(d['y_mm'])
        self.hits = 1                       # frames in a row it was seen
        self.last_t = t
        self.hist = deque([(self.x, self.y)], maxlen=keep)

    def see(self, d, t):
        self.x, self.y = float(d['x_mm']), float(d['y_mm'])
        self.score = max(0.8 * self.score, float(d['score']))
        self.hits += 1
        self.last_t = t
        self.hist.append((self.x, self.y))

    def spread(self):
        n = len(self.hist)
        mx = sum(p[0] for p in self.hist) / n
        my = sum(p[1] for p in self.hist) / n
        return max(math.hypot(p[0] - mx, p[1] - my) for p in self.hist)

    def as_dict(self):
        return {'id': self.id, 'class': self.cls, 'score': round(self.score, 2),
                'x_mm': round(self.x, 1), 'y_mm': round(self.y, 1)}


class Tracker:
    """Gives each object an ID that stays while it is seen, and says when it is steady."""

    def __init__(self, cfg):
        self.cfg = cfg
        self.tracks = {}
        self.next_id = 1

    def clear(self):
        self.tracks = {}

    def update(self, dets, t):
        cfg = self.cfg
        dets = [d for d in dets if float(d.get('score', 1.0)) >= float(cfg['min_score'])]
        pairs = []
        for tid, tr in self.tracks.items():
            for i, d in enumerate(dets):
                if d['class'] == tr.cls:
                    dist = math.hypot(float(d['x_mm']) - tr.x, float(d['y_mm']) - tr.y)
                    if dist <= float(cfg['match_mm']):
                        pairs.append((dist, tid, i))
        used_t, used_d = set(), set()
        for dist, tid, i in sorted(pairs):
            if tid in used_t or i in used_d:
                continue
            self.tracks[tid].see(dets[i], t)
            used_t.add(tid)
            used_d.add(i)
        for i, d in enumerate(dets):
            if i not in used_d:
                self.tracks[self.next_id] = Track(self.next_id, d, t, int(cfg['stable_frames']))
                self.next_id += 1
        for tid in list(self.tracks):
            tr = self.tracks[tid]
            if tid not in used_t and tr.last_t != t:
                tr.hits = 0                 # missed this frame
                if t - tr.last_t > float(cfg['forget_s']):
                    del self.tracks[tid]
        return self.tracks

    def stable(self):
        n, mm = int(self.cfg['stable_frames']), float(self.cfg['stable_mm'])
        return [tr for tr in self.tracks.values() if tr.hits >= n and tr.spread() <= mm]


# -- choosing and planning ------------------------------------------------------------------

class SkipList:
    """Spots that failed too often are left alone for a while."""

    def __init__(self, cfg):
        self.cfg = cfg
        self.spots = []                     # [cls, x, y, attempts, skip_until]

    def _find(self, cls, x, y):
        r = float(self.cfg['gone_mm'])
        for s in self.spots:
            if s[0] == cls and math.hypot(s[1] - x, s[2] - y) <= r:
                return s
        return None

    def attempts(self, cls, x, y):
        s = self._find(cls, x, y)
        return 0 if s is None else s[3]

    def failed(self, cls, x, y, t, now_skip=False):
        s = self._find(cls, x, y)
        if s is None:
            s = [cls, x, y, 0, 0.0]
            self.spots.append(s)
        s[3] += 1
        if now_skip or s[3] >= int(self.cfg['max_attempts']):
            s[4] = t + float(self.cfg['skip_s'])
            s[3] = 0
        return s[4] > t

    def done(self, cls, x, y):
        s = self._find(cls, x, y)
        if s is not None:
            self.spots.remove(s)

    def skipped(self, cls, x, y, t):
        s = self._find(cls, x, y)
        return s is not None and s[4] > t


def candidates(tracks, cfg, pick_cfg, skip=None, t=0.0):
    """Steady tracks worth picking, best first (highest score, then nearest the base)."""
    lo, hi = (float(v) for v in pick_cfg['reach_mm'])
    out = []
    for tr in tracks:
        if bin_for(tr.cls, cfg) is None or in_any_bin(tr.x, tr.y, cfg, pick_cfg):
            continue
        if not lo <= math.hypot(tr.x, tr.y) <= hi:
            continue
        if skip is not None and skip.skipped(tr.cls, tr.x, tr.y, t):
            continue
        out.append(tr)
    out.sort(key=lambda tr: (-round(tr.score, 1), math.hypot(tr.x, tr.y)))
    return out


def plan_for(track, arm_cfg, cfg, pick_cfg, start=None, poses=None):
    """plan_pick() into the bin for this track's class. Raises pickplan.PlanError."""
    name = bin_for(track.cls, cfg)
    pc = dict(pick_cfg)
    pc['bin_xyz_mm'] = [float(v) for v in cfg['bins'][name]]
    plan = pickplan.plan_pick(arm_cfg, track.x, track.y, pick_cfg=pc, start=start, poses=poses,
                              label=track.cls)
    plan['bin'] = name
    plan['split'] = split_after_lift(plan['steps'])
    return plan


def split_after_lift(steps):
    """Index just after the lift (the first straight move after the fingers close).

    The sorter runs steps[:i], checks the ToF (is something between the fingers?),
    then runs steps[i:] (carry it to the bin) only if the grab worked.
    """
    closed = False
    for i, s in enumerate(steps):
        if 'grip_width_mm' in s or s.get('gripper') == 'close' or 'gripper_deg' in s:
            closed = True
        elif closed and 'xyz' in s:
            return i + 1
    return len(steps)


# -- judging --------------------------------------------------------------------------------

def judge(target, dets_after, cfg, pick_cfg, bin_name):
    """After the arm is home again: is the object gone from its spot, and is one in its bin?"""
    gone_mm = float(cfg['gone_mm'])
    same = [d for d in dets_after if d['class'] == target['class']
            and float(d.get('score', 1.0)) >= float(cfg['min_score'])]
    still_there = any(math.hypot(float(d['x_mm']) - target['x_mm'], float(d['y_mm']) - target['y_mm'])
                      <= gone_mm for d in same)
    bx, by = (float(v) for v in cfg['bins'][bin_name][:2])
    r = float(pick_cfg['bin_radius_mm'])
    in_bin = any(math.hypot(float(d['x_mm']) - bx, float(d['y_mm']) - by) <= r for d in same)
    return {'gone': not still_there, 'seen_in_bin': in_bin}


def judge_frames(target, frames, cfg, pick_cfg, bin_name):
    """judge() over several camera frames: one flickering box must not decide it.

    Gone = the object is missing from its spot in at least half of the frames.
    """
    if not frames:
        return {'gone': None, 'seen_in_bin': None, 'frames': 0}
    js = [judge(target, f, cfg, pick_cfg, bin_name) for f in frames]
    gone = sum(1 for j in js if j['gone']) >= len(js) / 2.0
    in_bin = sum(1 for j in js if j['seen_in_bin']) >= len(js) / 2.0
    return {'gone': gone, 'seen_in_bin': in_bin, 'frames': len(js)}


def summary(results):
    """Numbers for the 20-try test: tries, successes, rate, time per object."""
    n = len(results)
    ok = [r for r in results if r.get('success')]
    times = [r['seconds'] for r in ok if r.get('seconds')]
    return {'tries': n, 'success': len(ok), 'rate_pct': round(100.0 * len(ok) / n, 1) if n else 0.0,
            'mean_s': round(sum(times) / len(times), 1) if times else None,
            'max_s': round(max(times), 1) if times else None,
            'tof_missed': sum(1 for r in results if r.get('tof_holding') is False),
            'refused': sum(1 for r in results if r.get('stage') == 'plan')}
