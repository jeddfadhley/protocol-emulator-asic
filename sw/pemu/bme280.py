"""A Bosch BME280 (or BMP280) on I2C through Chronium on the Basys 3.

    cd sw
    python3 -m pemu.bme280                     # find it at 0x76/0x77, read for 60 s
    python3 -m pemu.bme280 --seconds 120 --address 0x77 --khz 400

Wiring (docs/real-devices.md): JA7 = SDA (pin 4), JA8 = SCL (pin 5), JA6 3.3 V,
JA5 GND. A 3.3 V breakout with its own pull-ups; SDO to GND gives 0x76.

Steps: scan 0x08-0x77 (the list of ACKing addresses also shows the NACK
path), read the chip ID (0xD0: 0x60 BME280, 0x58 BMP280), soft reset,
read the calibration (0x88-0xA1, 0xE1-0xE7), set humidity x1 (0xF2 = 0x01)
then temperature and pressure x1, normal mode (0xF4 = 0x27), and read
0xF7-0xFE once a second. The compensation is the datasheet's integer code
(BME280 datasheet section 4.2.3: 32-bit temperature and humidity, 64-bit
pressure), line for line. Breathe on the sensor during the run: humidity
and temperature should rise.

Exit status 0 = GO (ID read, every reading in the plausible range), 1 = NO-GO.
"""

import argparse
import sys
import time

from . import devbus

REG_CALIB0, REG_ID, REG_RESET, REG_CALIB1 = 0x88, 0xD0, 0xE0, 0xE1
REG_CTRL_HUM, REG_STATUS, REG_CTRL_MEAS, REG_CONFIG, REG_DATA = 0xF2, 0xF3, 0xF4, 0xF5, 0xF7
CHIP_IDS = {0x60: "BME280", 0x58: "BMP280"}
RESET_WORD = 0xB6
CTRL_HUM_X1 = 0x01
CTRL_MEAS_X1_NORMAL = 0x27      # osrs_t x1, osrs_p x1, normal mode
ADDRESSES = (0x76, 0x77)        # SDO to GND / to VDDIO

# Plausible indoor readings (docs/real-devices.md, GO criteria)
RANGE_T = (15.0, 30.0)          # degC
RANGE_P = (950.0, 1050.0)       # hPa
RANGE_H = (20.0, 80.0)          # %RH
BREATH_RISE = 3.0               # %RH: humidity rise counted as "breath seen"


# ---------------------------------------------------------------- calibration

def _u16(b, i):
    return b[i] | b[i + 1] << 8


def _s16(b, i):
    v = _u16(b, i)
    return v - 65536 if v & 0x8000 else v


def _s8(v):
    return v - 256 if v & 0x80 else v


def _s12(v):
    return v - 4096 if v & 0x800 else v


def parse_calib(c0, c1=None):
    """c0 = the 26 bytes from 0x88 (0xA1 last), c1 = the 7 bytes from 0xE1
    (None for a BMP280). Datasheet table 16."""
    c = {"T1": _u16(c0, 0), "T2": _s16(c0, 2), "T3": _s16(c0, 4),
         "P1": _u16(c0, 6)}
    for k in range(2, 10):
        c[f"P{k}"] = _s16(c0, 6 + 2 * (k - 1))
    if c1 is not None:
        c["H1"] = c0[25]
        c["H2"] = _s16(c1, 0)
        c["H3"] = c1[2]
        c["H4"] = _s12(c1[3] << 4 | (c1[4] & 0x0F))
        c["H5"] = _s12(c1[5] << 4 | c1[4] >> 4)
        c["H6"] = _s8(c1[6])
    return c


def calib_bytes(c):
    """The inverse of parse_calib (used by the device model)."""
    c0 = bytearray(26)
    c0[0:2] = c["T1"].to_bytes(2, "little")
    c0[2:4] = (c["T2"] & 0xFFFF).to_bytes(2, "little")
    c0[4:6] = (c["T3"] & 0xFFFF).to_bytes(2, "little")
    c0[6:8] = c["P1"].to_bytes(2, "little")
    for k in range(2, 10):
        c0[6 + 2 * (k - 1):8 + 2 * (k - 1)] = (c[f"P{k}"] & 0xFFFF).to_bytes(2, "little")
    c1 = bytearray(7)
    if "H1" in c:
        c0[25] = c["H1"]
        c1[0:2] = (c["H2"] & 0xFFFF).to_bytes(2, "little")
        c1[2] = c["H3"]
        h4, h5 = c["H4"] & 0xFFF, c["H5"] & 0xFFF
        c1[3] = h4 >> 4
        c1[4] = (h4 & 0x0F) | (h5 & 0x0F) << 4
        c1[5] = h5 >> 4
        c1[6] = c["H6"] & 0xFF
    return bytes(c0), bytes(c1)


# ---------------------------------------------------------------- compensation
# BME280 datasheet 4.2.3. C's signed >> is arithmetic, as Python's; C's
# integer division truncates toward zero, so `_div` does the same.

def _div(a, b):
    q = abs(a) // abs(b)
    return q if (a >= 0) == (b > 0) else -q


def compensate_t(adc_t, c):
    """-> (temperature in 0.01 degC, t_fine)."""
    var1 = (((adc_t >> 3) - (c["T1"] << 1)) * c["T2"]) >> 11
    var2 = (((((adc_t >> 4) - c["T1"]) * ((adc_t >> 4) - c["T1"])) >> 12) * c["T3"]) >> 14
    t_fine = var1 + var2
    return (t_fine * 5 + 128) >> 8, t_fine


def compensate_p(adc_p, c, t_fine):
    """-> pressure in Pa as unsigned Q24.8 (divide by 256 for Pa)."""
    var1 = t_fine - 128000
    var2 = var1 * var1 * c["P6"]
    var2 = var2 + ((var1 * c["P5"]) << 17)
    var2 = var2 + (c["P4"] << 35)
    var1 = ((var1 * var1 * c["P3"]) >> 8) + ((var1 * c["P2"]) << 12)
    var1 = (((1 << 47) + var1) * c["P1"]) >> 33
    if var1 == 0:
        return 0
    p = 1048576 - adc_p
    p = _div(((p << 31) - var2) * 3125, var1)
    var1 = (c["P9"] * (p >> 13) * (p >> 13)) >> 25
    var2 = (c["P8"] * p) >> 19
    return ((p + var1 + var2) >> 8) + (c["P7"] << 4)


def compensate_h(adc_h, c, t_fine):
    """-> relative humidity in %RH as unsigned Q22.10 (divide by 1024)."""
    v = t_fine - 76800
    v = (((((adc_h << 14) - (c["H4"] << 20) - (c["H5"] * v)) + 16384) >> 15)
         * (((((((v * c["H6"]) >> 10) * (((v * c["H3"]) >> 11) + 32768)) >> 10) + 2097152)
             * c["H2"] + 8192) >> 14))
    v = v - (((((v >> 15) * (v >> 15)) >> 7) * c["H1"]) >> 4)
    v = max(0, min(v, 419430400))
    return v >> 12


def raw_values(d):
    """0xF7-0xFE (8 bytes, or 6 for a BMP280) -> (adc_p, adc_t, adc_h)."""
    adc_p = d[0] << 12 | d[1] << 4 | d[2] >> 4
    adc_t = d[3] << 12 | d[4] << 4 | d[5] >> 4
    adc_h = d[6] << 8 | d[7] if len(d) >= 8 else None
    return adc_p, adc_t, adc_h


def compensate(d, c):
    """Raw data registers -> dict(t_c, p_hpa, h_pct, raw)."""
    adc_p, adc_t, adc_h = raw_values(d)
    t, t_fine = compensate_t(adc_t, c)
    r = {"t_c": t / 100, "p_hpa": compensate_p(adc_p, c, t_fine) / 256 / 100,
         "raw": [adc_p, adc_t, adc_h]}
    if adc_h is not None and "H1" in c:
        r["h_pct"] = compensate_h(adc_h, c, t_fine) / 1024
    return r


# ---------------------------------------------------------------- the device

class Bme280:
    def __init__(self, i2c, address):
        self.i2c, self.address = i2c, address
        self.kind, self.calib = None, None

    def chip_id(self):
        return self.i2c.read(self.address, REG_ID, 1)[0]

    def soft_reset(self):
        self.i2c.write(self.address, [REG_RESET, RESET_WORD])

    def read_calib(self):
        c0 = self.i2c.read(self.address, REG_CALIB0, 26)
        c1 = self.i2c.read(self.address, REG_CALIB1, 7) if self.kind == "BME280" else None
        self.calib = parse_calib(c0, c1)
        return c0, c1

    def start(self):
        if self.kind == "BME280":
            self.i2c.write(self.address, [REG_CTRL_HUM, CTRL_HUM_X1])   # applies at the 0xF4 write
        self.i2c.write(self.address, [REG_CTRL_MEAS, CTRL_MEAS_X1_NORMAL])
        return self.i2c.read(self.address, REG_CTRL_HUM, 4)          # F2..F5 read back

    def measure(self):
        d = self.i2c.read(self.address, REG_DATA, 8 if self.kind == "BME280" else 6)
        r = compensate(d, self.calib)
        r["data"] = d.hex()
        return r


def in_range(v, lo_hi):
    return lo_hi[0] <= v <= lo_hi[1]


def run(link, out, argv=None, address=None, seconds=60, interval=1.0, khz=100, scan=True,
        out_dir=None, bitstream=None, settle=0.05):
    ev = devbus.Evidence("bme280", out, argv, out_dir, bitstream,
                         "BME280 read over I2C by Chronium on the Basys 3",
                         "BME280 breakout on Pmod JA7 (SDA) and JA8 (SCL), 3.3 V; no logic analyser")
    chip = devbus.open_chip(link)
    hz = ev.board(link, chip)
    sleep = devbus.sleeper(link)
    i2c = devbus.I2c(chip, khz, hz)
    ev.log(f"Chronium I2C master: SDA JA7 (pin 4), SCL JA8 (pin 5), SCL {i2c.scl_hz / 1e3:.1f} kHz")
    result = {"go": False}
    try:
        found = i2c.scan() if scan else None
        if scan:
            ev.log("scan 0x08-0x77: " + (" ".join(f"{a:#04x}" for a in found) or "no device ACKs"))
        if address:
            cands = [address]
        else:
            cands = [a for a in ADDRESSES if (a in found if scan else i2c.probe(a))]
        if not cands:
            ev.log("NO-GO: nothing at 0x76/0x77. Check 3.3 V, GND, SDA/SCL swapped, SDO, CSB high.")
            ev.save(result=result, scan=found, i2c_log=i2c.log)
            return 1
        dev = Bme280(i2c, cands[0])
        cid = dev.chip_id()
        dev.kind = CHIP_IDS.get(cid)
        ev.log(f"address {dev.address:#04x}: chip ID {cid:#04x} = {dev.kind or 'unknown part'}")
        if dev.kind is None:
            ev.log("NO-GO: not a BME280 (0x60) or BMP280 (0x58)")
            ev.save(result=dict(result, chip_id=cid), scan=found, i2c_log=i2c.log)
            return 1
        dev.soft_reset()
        sleep(settle / 5)                             # start-up time after reset: 2 ms
        c0, c1 = dev.read_calib()
        ev.log("calibration: " + " ".join(f"{k}={v}" for k, v in dev.calib.items()))
        ctrl = dev.start()
        ev.log(f"ctrl_hum/status/ctrl_meas/config read back: {ctrl.hex(' ')}")
        sleep(settle)                                 # first measurement: under 10 ms
        samples, t0 = [], time.monotonic()
        n = max(1, round(seconds / interval)) if interval else max(1, int(seconds))
        for k in range(n):
            r = dev.measure()
            r["utc"] = devbus.utc_now()
            samples.append(r)
            line = f"{k + 1:3d}  T {r['t_c']:6.2f} C   P {r['p_hpa']:8.2f} hPa"
            if "h_pct" in r:
                line += f"   H {r['h_pct']:6.2f} %RH"
            ev.log(line)
            if interval and k < n - 1:
                time.sleep(max(0.0, t0 + (k + 1) * interval - time.monotonic()))
        ok_t = all(in_range(s["t_c"], RANGE_T) for s in samples)
        ok_p = all(in_range(s["p_hpa"], RANGE_P) for s in samples)
        hs = [s["h_pct"] for s in samples if "h_pct" in s]
        ok_h = all(in_range(h, RANGE_H) for h in hs)
        rise = (max(hs) - hs[0]) if hs else None
        result = {"go": ok_t and ok_p and ok_h, "chip_id": cid, "kind": dev.kind,
                  "address": dev.address, "in_range": {"t": ok_t, "p": ok_p, "h": ok_h},
                  "humidity_rise_pct": rise,
                  "breath_seen": rise is not None and rise >= BREATH_RISE}
        ev.log(f"{'GO' if result['go'] else 'NO-GO'}: {dev.kind} at {dev.address:#04x}; "
               f"T in {RANGE_T} C: {ok_t}; P in {RANGE_P} hPa: {ok_p}"
               + (f"; H in {RANGE_H} %RH: {ok_h}; humidity rose {rise:.1f} %RH"
                  + (" (breath seen)" if result["breath_seen"] else "") if hs else
                  "; no humidity sensor (BMP280)"))
        ds = "Bosch BME280 datasheet, operating range"
        go = "the GO rule's bench range (docs/real-devices.md)"
        ev.limit("temperature, every reading", -40, 85, "C", ds, ["samples"], "t_c")
        ev.limit("temperature, every reading (bench)", *RANGE_T, "C", go, ["samples"], "t_c")
        ev.limit("pressure, every reading", 300, 1100, "hPa", ds, ["samples"], "p_hpa")
        ev.limit("pressure, every reading (bench)", *RANGE_P, "hPa", go, ["samples"], "p_hpa")
        if hs:
            ev.limit("humidity, every reading", 0, 100, "%RH", ds, ["samples"], "h_pct")
            ev.limit("humidity, every reading (bench)", *RANGE_H, "%RH", go, ["samples"], "h_pct")
        ev.limit("SCL clock (set by the program, not measured on the wire)", None,
                 100_000 if khz <= 100 else 400_000, "Hz",
                 "NXP UM10204 I2C-bus specification: fSCL <= 100 kHz standard mode, 400 kHz fast mode",
                 ["scl_hz"])
        ev.limit("chip ID (0x60 BME280, 0x58 BMP280)", None, None, "", "Bosch datasheets, register 0xD0",
                 ["result", "chip_id"])
        ev.save(result=result, scan=found, calib_raw=[c0, c1], calib=dev.calib,
                samples=samples, i2c_log=i2c.log, scl_hz=i2c.scl_hz)
        return 0 if result["go"] else 1
    except devbus.BusError as e:
        ev.log(f"NO-GO: {e}")
        ev.save(result=dict(result, error=str(e)), i2c_log=i2c.log)
        return 1


def main(argv=None, link=None, out=None):
    out = out or sys.stdout
    p = argparse.ArgumentParser(prog="python3 -m pemu.bme280", description=__doc__.split("\n")[0])
    devbus.common_args(p)
    p.add_argument("--address", type=lambda s: int(s, 0), help="0x76 or 0x77 (default: scan)")
    p.add_argument("--seconds", type=float, default=60)
    p.add_argument("--interval", type=float, default=1.0, help="seconds between readings")
    p.add_argument("--khz", type=float, default=100, help="SCL clock (100 or 400)")
    p.add_argument("--no-scan", action="store_true")
    p.add_argument("--settle", type=float, default=0.05,
                   help="seconds before the first reading (a fifth of it after the reset)")
    a = p.parse_args(argv)
    lk = devbus.connect(a, link)
    return run(lk, out, argv if argv is not None else sys.argv[1:], a.address, a.seconds,
               a.interval, a.khz, not a.no_scan, a.out, a.bit, a.settle)


if __name__ == "__main__":
    sys.exit(main())
