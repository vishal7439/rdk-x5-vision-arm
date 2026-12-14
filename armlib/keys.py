"""Read single key presses in a terminal (works in RDK Studio's SSH terminal)."""
import os
import select
import sys
import termios
import time
import tty

ARROWS = {'A': 'UP', 'B': 'DOWN', 'C': 'RIGHT', 'D': 'LEFT'}


def parse_escape(seq):
    """The bytes after ESC -> 'UP' / 'DOWN' / 'RIGHT' / 'LEFT', or 'ESC' if not an arrow.
    Terminals send arrows as ESC [ A (normal mode) or ESC O A (application mode, some web
    terminals), sometimes with a modifier such as ESC [ 1 ; 5 A."""
    if len(seq) >= 2 and seq[0] in '[O' and seq[-1] in ARROWS:
        return ARROWS[seq[-1]]
    return 'ESC'


class RawKeys:
    """with RawKeys() as keys:  k = keys.get(0.1)   # None if no key"""

    def __enter__(self):
        if not sys.stdin.isatty():
            raise RuntimeError('This script needs a terminal (run it in RDK Studio Terminal).')
        self.fd = sys.stdin.fileno()
        self.old = termios.tcgetattr(self.fd)
        tty.setcbreak(self.fd)
        self.last_escape = ''
        return self

    def __exit__(self, *exc):
        termios.tcflush(self.fd, termios.TCIFLUSH)    # leftover keys must not answer the next question
        termios.tcsetattr(self.fd, termios.TCSADRAIN, self.old)

    def drain(self, quiet_s=0.4):
        """Throw away keys until none came for quiet_s (e.g. the Enter typed after a key)."""
        while select.select([sys.stdin], [], [], quiet_s)[0]:
            os.read(self.fd, 64)

    def get(self, timeout=0.1):
        r, _, _ = select.select([sys.stdin], [], [], timeout)
        if not r:
            return None
        ch = os.read(self.fd, 1).decode(errors='ignore')
        if ch != '\x1b':
            return ch
        # arrow keys: ESC [ A or ESC O A. Over SSH or a web terminal the bytes can arrive a
        # little apart, so wait up to 0.15 s for the rest, up to its final letter.
        seq = ''
        end = time.monotonic() + 0.15
        while len(seq) < 8:
            left = end - time.monotonic()
            if left <= 0 or not select.select([sys.stdin], [], [], left)[0]:
                break
            seq += os.read(self.fd, 1).decode(errors='ignore')
            if len(seq) >= 2 and (seq[-1].isalpha() or seq[-1] == '~'):
                break
        self.last_escape = seq
        return parse_escape(seq)


def ask(prompt, default=None):
    """Normal line input with a default."""
    s = input('%s%s: ' % (prompt, ' [%s]' % default if default is not None else '')).strip()
    return s if s else default


def confirm(prompt):
    return (input(prompt + ' (y/n): ').strip().lower() in ('y', 'yes'))
