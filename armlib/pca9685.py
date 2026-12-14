"""Small PCA9685 driver over Linux I2C (smbus2, or python3-smbus as fallback).

On the RDK X5 the 40-pin header pins 3 (SDA) and 5 (SCL) are I2C bus 5, so
'auto' tries bus 5 first, then every other /dev/i2c-* bus.
"""
import glob
import time

MODE1, MODE2, PRESCALE = 0x00, 0x01, 0xFE
LED0_ON_L = 0x06
ALL_LED_ON_L, ALL_LED_OFF_H = 0xFA, 0xFD
RESTART, SLEEP, AI, ALLCALL, OUTDRV = 0x80, 0x10, 0x20, 0x01, 0x04


def _smbus(bus_no):
    try:
        from smbus2 import SMBus
    except ImportError:
        try:
            from smbus import SMBus
        except ImportError:
            raise RuntimeError('No I2C library. Run:  pip3 install smbus2')
    return SMBus(bus_no)


def list_buses():
    return sorted(int(p.rsplit('-', 1)[1]) for p in glob.glob('/dev/i2c-*'))


def probe(bus_no, address=0x40):
    """True if something answers at `address` on bus `bus_no`."""
    try:
        bus = _smbus(bus_no)
    except Exception:
        return False
    try:
        bus.read_byte_data(address, MODE1)
        return True
    except Exception:
        return False
    finally:
        bus.close()


def find_bus(address=0x40, prefer=(5, 0)):
    buses = list_buses()
    order = [b for b in prefer if b in buses] + [b for b in buses if b not in prefer]
    for b in order:
        if probe(b, address):
            return b
    return None


class PCA9685:
    def __init__(self, bus='auto', address=0x40, freq_hz=50, osc_hz=25_000_000,
                 dry_run=False, log=print):
        self.address = int(address)
        self.osc_hz = float(osc_hz)
        self.dry_run = dry_run
        self.log = log
        self.freq = float(freq_hz)
        self.bus_no = None
        self.bus = None
        if dry_run:
            self.log('[dry-run] PCA9685 not opened; pulses are only printed')
            return
        from .service import check_free
        check_free('servos')                # the rdk-arm service may already drive them
        if bus in (None, 'auto'):
            bus = find_bus(self.address)
            if bus is None:
                raise RuntimeError(
                    'No PCA9685 found at 0x%02X on %s. Check SDA->pin 3, SCL->pin 5, '
                    'VCC->3.3 V (pin 1), GND->pin 6, then run stage1/03_i2c_scan.sh'
                    % (self.address, ['/dev/i2c-%d' % b for b in list_buses()]))
        self.bus_no = int(bus)
        self.bus = _smbus(self.bus_no)
        self._init_chip(freq_hz)

    # -- low level -----------------------------------------------------------
    def _w(self, reg, val):
        self.bus.write_byte_data(self.address, reg, val & 0xFF)

    def _r(self, reg):
        return self.bus.read_byte_data(self.address, reg)

    def _init_chip(self, freq_hz):
        self._w(ALL_LED_ON_L, 0)
        self._w(ALL_LED_ON_L + 1, 0)
        self._w(ALL_LED_ON_L + 2, 0)
        self._w(ALL_LED_OFF_H, 0x10)          # every output fully off first
        self._w(MODE2, OUTDRV)
        self._w(MODE1, ALLCALL)
        time.sleep(0.005)
        self._w(MODE1, (self._r(MODE1) & ~SLEEP) | AI)
        time.sleep(0.005)
        self.set_freq(freq_hz)

    def set_freq(self, freq_hz):
        prescale = int(round(self.osc_hz / (4096.0 * freq_hz)) - 1)
        prescale = max(3, min(255, prescale))
        if self.dry_run:
            self.freq = self.osc_hz / (4096.0 * (prescale + 1))
            return
        old = self._r(MODE1)
        self._w(MODE1, (old & 0x7F) | SLEEP)
        self._w(PRESCALE, prescale)
        self._w(MODE1, old)
        time.sleep(0.005)
        self._w(MODE1, old | RESTART | AI)
        self.freq = self.osc_hz / (4096.0 * (prescale + 1))

    def set_pwm(self, channel, on, off):
        if not 0 <= channel <= 15:
            raise ValueError('channel must be 0..15')
        data = [on & 0xFF, (on >> 8) & 0x1F, off & 0xFF, (off >> 8) & 0x1F]
        if self.dry_run:
            return
        base = LED0_ON_L + 4 * channel
        try:   # one transaction, so the servo never sees a half-written pulse
            self.bus.write_i2c_block_data(self.address, base, data)
        except Exception:
            for i, b in enumerate(data):
                self._w(base + i, b)

    # -- servo helpers -------------------------------------------------------
    def us_to_ticks(self, us):
        return int(round(us * self.freq * 4096.0 / 1e6))

    def set_pulse_us(self, channel, us):
        ticks = max(0, min(4095, self.us_to_ticks(us)))
        if self.dry_run:
            self.log('[dry-run] ch%d -> %4d us (%d ticks)' % (channel, us, ticks))
        self.set_pwm(channel, 0, ticks)

    def off(self, channel):
        """No pulses on this channel: the servo goes limp."""
        self.set_pwm(channel, 0, 0x1000)

    def all_off(self):
        if self.dry_run:
            self.log('[dry-run] all channels off')
            return
        self._w(ALL_LED_OFF_H, 0x10)

    def close(self):
        if self.bus is not None:
            self.bus.close()
            self.bus = None
