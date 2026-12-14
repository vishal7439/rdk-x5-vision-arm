"""Evidence files: every script saves what it printed, with a time stamp."""
import os
import sys
import time

from . import EVIDENCE_DIR


def stamp():
    return time.strftime('%Y%m%d_%H%M%S')


def evidence_path(stage, name):
    d = os.path.join(EVIDENCE_DIR, stage)
    os.makedirs(d, exist_ok=True)
    return os.path.join(d, '%s_%s' % (stamp(), name))


class Tee:
    """with Tee(path): print(...)  -> goes to the screen and to the file."""

    def __init__(self, path):
        self.path = path

    def __enter__(self):
        self.f = open(self.path, 'w')
        self.out = sys.stdout
        sys.stdout = self
        return self

    def write(self, s):
        self.out.write(s)
        self.f.write(s)

    def flush(self):
        self.out.flush()
        self.f.flush()

    def __exit__(self, *exc):
        sys.stdout = self.out
        self.f.close()
        print('Saved log: %s' % self.path)
