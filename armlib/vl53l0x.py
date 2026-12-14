"""VL53L0X time-of-flight distance sensor (GY-530 module) over Linux I2C, pure Python.

A port of the Pololu VL53L0X Arduino library (itself based on ST's API): init with
the ST tuning settings, reference SPAD setup and VHV / phase calibration, then
back-to-back continuous ranging. Needs only smbus2 (already used for the PCA9685).

On the arm the sensor sits on the gripper, wired to I2C0 = 40-pin header pins 27
(SDA) and 28 (SCL), so bus 0, address 0x29 (stage1/03_i2c_scan.sh shows it).

    from armlib.vl53l0x import VL53L0X
    s = VL53L0X(bus=0)          # opens, checks the chip, runs the ST init
    s.start_continuous()
    mm = s.read_mm()            # None when nothing is in range
    s.close()
"""
import time

ADDRESS = 0x29

SYSRANGE_START = 0x00
SYSTEM_SEQUENCE_CONFIG = 0x01
SYSTEM_INTERRUPT_CONFIG_GPIO = 0x0A
SYSTEM_INTERRUPT_CLEAR = 0x0B
RESULT_INTERRUPT_STATUS = 0x13
RESULT_RANGE_STATUS = 0x14
FINAL_RANGE_CONFIG_MIN_COUNT_RATE_RTN_LIMIT = 0x44
MSRC_CONFIG_TIMEOUT_MACROP = 0x46
PRE_RANGE_CONFIG_VCSEL_PERIOD = 0x50
PRE_RANGE_CONFIG_TIMEOUT_MACROP_HI = 0x51
MSRC_CONFIG_CONTROL = 0x60
FINAL_RANGE_CONFIG_VCSEL_PERIOD = 0x70
FINAL_RANGE_CONFIG_TIMEOUT_MACROP_HI = 0x71
GPIO_HV_MUX_ACTIVE_HIGH = 0x84
VHV_CONFIG_PAD_SCL_SDA__EXTSUP_HV = 0x89
GLOBAL_CONFIG_SPAD_ENABLES_REF_0 = 0xB0
GLOBAL_CONFIG_REF_EN_START_SELECT = 0xB6
DYNAMIC_SPAD_NUM_REQUESTED_REF_SPAD = 0x4E
DYNAMIC_SPAD_REF_EN_START_OFFSET = 0x4F
IDENTIFICATION_MODEL_ID = 0xC0

# ST's default tuning settings (register, value), written in this order
TUNING = (
    (0xFF, 0x01), (0x00, 0x00), (0xFF, 0x00), (0x09, 0x00), (0x10, 0x00), (0x11, 0x00),
    (0x24, 0x01), (0x25, 0xFF), (0x75, 0x00), (0xFF, 0x01), (0x4E, 0x2C), (0x48, 0x00),
    (0x30, 0x20), (0xFF, 0x00), (0x30, 0x09), (0x54, 0x00), (0x31, 0x04), (0x32, 0x03),
    (0x40, 0x83), (0x46, 0x25), (0x60, 0x00), (0x27, 0x00), (0x50, 0x06), (0x51, 0x00),
    (0x52, 0x96), (0x56, 0x08), (0x57, 0x30), (0x61, 0x00), (0x62, 0x00), (0x64, 0x00),
    (0x65, 0x00), (0x66, 0xA0), (0xFF, 0x01), (0x22, 0x32), (0x47, 0x14), (0x49, 0xFF),
    (0x4A, 0x00), (0xFF, 0x00), (0x7A, 0x0A), (0x7B, 0x00), (0x78, 0x21), (0xFF, 0x01),
    (0x23, 0x34), (0x42, 0x00), (0x44, 0xFF), (0x45, 0x26), (0x46, 0x05), (0x40, 0x40),
    (0x0E, 0x06), (0x20, 0x1A), (0x43, 0x40), (0xFF, 0x00), (0x34, 0x03), (0x35, 0x44),
    (0xFF, 0x01), (0x31, 0x04), (0x4B, 0x09), (0x4C, 0x05), (0x4D, 0x04), (0xFF, 0x00),
    (0x44, 0x00), (0x45, 0x20), (0x47, 0x08), (0x48, 0x28), (0x67, 0x00), (0x70, 0x04),
    (0x71, 0x01), (0x72, 0xFE), (0x76, 0x00), (0x77, 0x00), (0xFF, 0x01), (0x0D, 0x01),
    (0xFF, 0x00), (0x80, 0x01), (0x01, 0xF8), (0xFF, 0x01), (0x8E, 0x01), (0x00, 0x01),
    (0xFF, 0x00), (0x80, 0x00),
)

OUT_OF_RANGE = 8190          # the chip reports 8190 / 8191 when nothing is seen


class VL53L0XError(Exception):
    pass


def decode_timeout(reg):
    """Register value -> timeout in macro periods ((LSB) * 2^MSB + 1)."""
    return ((reg & 0x00FF) << ((reg & 0xFF00) >> 8)) + 1


def encode_timeout(mclks):
    """Timeout in macro periods -> register value."""
    if mclks <= 0:
        return 0
    ls = int(mclks) - 1
    ms = 0
    while ls & 0xFFFFFF00:
        ls >>= 1
        ms += 1
    return (ms << 8) | (ls & 0xFF)


def macro_period_ns(vcsel_pclks):
    return ((2304 * vcsel_pclks * 1655) + 500) // 1000


def mclks_to_us(mclks, vcsel_pclks):
    m = macro_period_ns(vcsel_pclks)
    return ((mclks * m) + 500) // 1000


def us_to_mclks(us, vcsel_pclks):
    m = macro_period_ns(vcsel_pclks)
    return ((us * 1000) + (m // 2)) // m


def _smbus(bus_no):
    try:
        from smbus2 import SMBus
    except ImportError:
        try:
            from smbus import SMBus
        except ImportError:
            raise VL53L0XError('No I2C library. Run:  pip3 install smbus2')
    return SMBus(bus_no)


class VL53L0X:
    def __init__(self, bus=0, address=ADDRESS, timing_budget_ms=33, timeout_s=0.5, smbus=None):
        """Opens the bus and runs the full ST init. smbus: an already open bus (tests)."""
        self.address = int(address)
        self.bus_no = bus
        self.timeout_s = float(timeout_s)
        if smbus is None:
            from .service import check_free
            check_free('ToF sensor')            # the rdk-arm service's tof node may be reading it
        self.bus = smbus if smbus is not None else _smbus(int(bus))
        self.stop_variable = 0
        self.timing_budget_us = 0
        self.continuous = False
        try:
            self._init(int(timing_budget_ms * 1000))
        except Exception:
            self.close()
            raise

    # -- register access -------------------------------------------------------
    def w8(self, reg, val):
        self.bus.write_byte_data(self.address, reg, val & 0xFF)

    def r8(self, reg):
        return self.bus.read_byte_data(self.address, reg)

    def w16(self, reg, val):
        self.bus.write_i2c_block_data(self.address, reg, [(val >> 8) & 0xFF, val & 0xFF])

    def r16(self, reg):
        d = self.bus.read_i2c_block_data(self.address, reg, 2)
        return (d[0] << 8) | d[1]

    def w32(self, reg, val):
        self.bus.write_i2c_block_data(self.address, reg, [(val >> 24) & 0xFF, (val >> 16) & 0xFF,
                                                          (val >> 8) & 0xFF, val & 0xFF])

    def _wait(self, cond, what):
        end = time.monotonic() + self.timeout_s
        while not cond():
            if time.monotonic() > end:
                raise VL53L0XError('timeout waiting for %s' % what)
            time.sleep(0.001)

    # -- init (Pololu VL53L0X::init) ------------------------------------------
    def _init(self, budget_us):
        model = self.r8(IDENTIFICATION_MODEL_ID)
        if model != 0xEE:
            raise VL53L0XError('chip at 0x%02X is not a VL53L0X (model id 0x%02X, expected 0xEE)'
                               % (self.address, model))
        # 2.8 V I/O mode (the GY-530 board has its own regulator)
        self.w8(VHV_CONFIG_PAD_SCL_SDA__EXTSUP_HV, self.r8(VHV_CONFIG_PAD_SCL_SDA__EXTSUP_HV) | 0x01)
        self.w8(0x88, 0x00)                       # I2C standard mode
        self.w8(0x80, 0x01)
        self.w8(0xFF, 0x01)
        self.w8(0x00, 0x00)
        self.stop_variable = self.r8(0x91)
        self.w8(0x00, 0x01)
        self.w8(0xFF, 0x00)
        self.w8(0x80, 0x00)
        # disable the MSRC and pre-range signal-rate limit checks
        self.w8(MSRC_CONFIG_CONTROL, self.r8(MSRC_CONFIG_CONTROL) | 0x12)
        self.set_signal_rate_limit(0.25)
        self.w8(SYSTEM_SEQUENCE_CONFIG, 0xFF)

        # reference SPADs
        count, aperture = self._spad_info()
        spad_map = list(self.bus.read_i2c_block_data(self.address, GLOBAL_CONFIG_SPAD_ENABLES_REF_0, 6))
        self.w8(0xFF, 0x01)
        self.w8(DYNAMIC_SPAD_REF_EN_START_OFFSET, 0x00)
        self.w8(DYNAMIC_SPAD_NUM_REQUESTED_REF_SPAD, 0x2C)
        self.w8(0xFF, 0x00)
        self.w8(GLOBAL_CONFIG_REF_EN_START_SELECT, 0xB4)
        first = 12 if aperture else 0
        enabled = 0
        for i in range(48):
            if i < first or enabled == count:
                spad_map[i // 8] &= ~(1 << (i % 8)) & 0xFF
            elif (spad_map[i // 8] >> (i % 8)) & 0x1:
                enabled += 1
        self.bus.write_i2c_block_data(self.address, GLOBAL_CONFIG_SPAD_ENABLES_REF_0, spad_map)

        for reg, val in TUNING:
            self.w8(reg, val)

        # "new sample ready" interrupt, active low
        self.w8(SYSTEM_INTERRUPT_CONFIG_GPIO, 0x04)
        self.w8(GPIO_HV_MUX_ACTIVE_HIGH, self.r8(GPIO_HV_MUX_ACTIVE_HIGH) & ~0x10 & 0xFF)
        self.w8(SYSTEM_INTERRUPT_CLEAR, 0x01)

        self.timing_budget_us = self.get_timing_budget_us()
        self.w8(SYSTEM_SEQUENCE_CONFIG, 0xE8)      # no MSRC and TCC by default
        self.set_timing_budget_us(budget_us)

        # VHV and phase calibration
        self.w8(SYSTEM_SEQUENCE_CONFIG, 0x01)
        self._single_ref_calibration(0x40)
        self.w8(SYSTEM_SEQUENCE_CONFIG, 0x02)
        self._single_ref_calibration(0x00)
        self.w8(SYSTEM_SEQUENCE_CONFIG, 0xE8)

    def _spad_info(self):
        self.w8(0x80, 0x01)
        self.w8(0xFF, 0x01)
        self.w8(0x00, 0x00)
        self.w8(0xFF, 0x06)
        self.w8(0x83, self.r8(0x83) | 0x04)
        self.w8(0xFF, 0x07)
        self.w8(0x81, 0x01)
        self.w8(0x80, 0x01)
        self.w8(0x94, 0x6B)
        self.w8(0x83, 0x00)
        self._wait(lambda: self.r8(0x83) != 0x00, 'SPAD info')
        self.w8(0x83, 0x01)
        tmp = self.r8(0x92)
        count, aperture = tmp & 0x7F, bool((tmp >> 7) & 0x01)
        self.w8(0x81, 0x00)
        self.w8(0xFF, 0x06)
        self.w8(0x83, self.r8(0x83) & ~0x04 & 0xFF)
        self.w8(0xFF, 0x01)
        self.w8(0x00, 0x01)
        self.w8(0xFF, 0x00)
        self.w8(0x80, 0x00)
        return count, aperture

    def _single_ref_calibration(self, vhv_init_byte):
        self.w8(SYSRANGE_START, 0x01 | vhv_init_byte)
        self._wait(lambda: self.r8(RESULT_INTERRUPT_STATUS) & 0x07, 'reference calibration')
        self.w8(SYSTEM_INTERRUPT_CLEAR, 0x01)
        self.w8(SYSRANGE_START, 0x00)

    def set_signal_rate_limit(self, mcps):
        if not 0.0 <= mcps <= 511.99:
            raise ValueError('signal rate limit must be 0 .. 511.99 MCPS')
        self.w16(FINAL_RANGE_CONFIG_MIN_COUNT_RATE_RTN_LIMIT, int(mcps * (1 << 7)))

    # -- timing budget ---------------------------------------------------------
    def _sequence(self):
        c = self.r8(SYSTEM_SEQUENCE_CONFIG)
        en = {'tcc': (c >> 4) & 1, 'dss': (c >> 3) & 1, 'msrc': (c >> 2) & 1,
              'pre_range': (c >> 6) & 1, 'final_range': (c >> 7) & 1}
        pre_vcsel = ((self.r8(PRE_RANGE_CONFIG_VCSEL_PERIOD) + 1) << 1)
        msrc_mclks = self.r8(MSRC_CONFIG_TIMEOUT_MACROP) + 1
        pre_mclks = decode_timeout(self.r16(PRE_RANGE_CONFIG_TIMEOUT_MACROP_HI))
        final_vcsel = ((self.r8(FINAL_RANGE_CONFIG_VCSEL_PERIOD) + 1) << 1)
        final_mclks = decode_timeout(self.r16(FINAL_RANGE_CONFIG_TIMEOUT_MACROP_HI))
        if en['pre_range']:
            final_mclks -= pre_mclks
        t = {'msrc_dss_tcc_us': mclks_to_us(msrc_mclks, pre_vcsel),
             'pre_range_us': mclks_to_us(pre_mclks, pre_vcsel), 'pre_range_mclks': pre_mclks,
             'final_range_us': mclks_to_us(final_mclks, final_vcsel), 'final_vcsel': final_vcsel}
        return en, t

    def get_timing_budget_us(self):
        en, t = self._sequence()
        budget = 1910 + 960
        if en['tcc']:
            budget += t['msrc_dss_tcc_us'] + 590
        if en['dss']:
            budget += 2 * (t['msrc_dss_tcc_us'] + 690)
        elif en['msrc']:
            budget += t['msrc_dss_tcc_us'] + 660
        if en['pre_range']:
            budget += t['pre_range_us'] + 660
        if en['final_range']:
            budget += t['final_range_us'] + 550
        return budget

    def set_timing_budget_us(self, budget_us):
        """20000 us (fast, noisier) .. 200000 us (slow, steadier). Default 33 ms."""
        if budget_us < 20000:
            raise ValueError('timing budget must be at least 20 ms')
        en, t = self._sequence()
        used = 1320 + 960
        if en['tcc']:
            used += t['msrc_dss_tcc_us'] + 590
        if en['dss']:
            used += 2 * (t['msrc_dss_tcc_us'] + 690)
        elif en['msrc']:
            used += t['msrc_dss_tcc_us'] + 660
        if en['pre_range']:
            used += t['pre_range_us'] + 660
        if en['final_range']:
            used += 550
            if used > budget_us:
                raise ValueError('timing budget too short')
            final_mclks = us_to_mclks(budget_us - used, t['final_vcsel'])
            if en['pre_range']:
                final_mclks += t['pre_range_mclks']
            self.w16(FINAL_RANGE_CONFIG_TIMEOUT_MACROP_HI, encode_timeout(final_mclks))
            self.timing_budget_us = budget_us

    # -- ranging ---------------------------------------------------------------
    def _restore_stop_variable(self):
        self.w8(0x80, 0x01)
        self.w8(0xFF, 0x01)
        self.w8(0x00, 0x00)
        self.w8(0x91, self.stop_variable)
        self.w8(0x00, 0x01)
        self.w8(0xFF, 0x00)
        self.w8(0x80, 0x00)

    def start_continuous(self, period_ms=0):
        """Back-to-back ranging (period_ms=0) or one reading every period_ms."""
        self._restore_stop_variable()
        if period_ms:
            osc = self.r16(0xF8)
            if osc:
                period_ms *= osc
            self.w32(0x04, int(period_ms))
            self.w8(SYSRANGE_START, 0x04)
        else:
            self.w8(SYSRANGE_START, 0x02)
        self.continuous = True

    def stop_continuous(self):
        self.w8(SYSRANGE_START, 0x01)
        self.w8(0xFF, 0x01)
        self.w8(0x00, 0x00)
        self.w8(0x91, 0x00)
        self.w8(0x00, 0x01)
        self.w8(0xFF, 0x00)
        self.continuous = False

    def read_raw(self):
        """Next reading in mm as the chip reports it (8190 / 8191 = nothing in range)."""
        if not self.continuous:
            self._restore_stop_variable()
            self.w8(SYSRANGE_START, 0x01)
            self._wait(lambda: not (self.r8(SYSRANGE_START) & 0x01), 'single range start')
        self._wait(lambda: self.r8(RESULT_INTERRUPT_STATUS) & 0x07, 'range result')
        mm = self.r16(RESULT_RANGE_STATUS + 10)
        self.w8(SYSTEM_INTERRUPT_CLEAR, 0x01)
        return mm

    def read_mm(self, max_mm=1200):
        """Distance in mm, or None when nothing is in range (or it is beyond max_mm)."""
        mm = self.read_raw()
        if mm >= OUT_OF_RANGE or mm > max_mm or mm <= 0:
            return None
        return mm

    def close(self):
        try:
            if self.continuous:
                self.stop_continuous()
        except Exception:
            pass
        try:
            self.bus.close()
        except Exception:
            pass
