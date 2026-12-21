"""Pin resolution (sw/pemu/periph.py, reduced for the receive round: only resolve()
and bit(); the device models are left out)."""


def resolve(pin_out, pin_oe, dev_low, ui_drive, dev_high=0, pulldown=0):
    """Return (wires, uio_in, ui_in).

    pin_out/pin_oe: the chip's 16-bit pin registers.
    dev_low: bitmask of GPIO pins (0-7) some device is pulling low.
    ui_drive: 8-bit value devices drive on ui_in.
    dev_high: GPIO pins a device drives high (push-pull; the chip's own
    drive and any device pulling low win). pulldown: GPIO pins whose weak
    resistor is to ground, so they read 0 when nothing drives them (USB's
    host pull-down on D+); the rest are pulled up.
    """
    chip = ((pin_out & pin_oe) | (~pin_oe & ~pulldown) | (dev_high & ~pin_oe)) & 0xFF
    uio = chip & ~dev_low & 0xFF
    wires = uio | (pin_out & 0x7F00) | ((ui_drive & 0x80) << 8)
    return wires, uio, ui_drive & 0xFF


def bit(v, i):
    return (v >> i) & 1
