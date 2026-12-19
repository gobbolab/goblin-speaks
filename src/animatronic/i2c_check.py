"""Look at the servo board (a PCA9685 on the I2C bus) the way `i2cdetect` does, and a little further.

The program sets the board to 50 Hz when it starts. A board that has lost power, or been reset,
is back at its power-on state, and its servos do nothing until the program sets it up again.
"""
PCA_ADDRESS = 0x40          # the board's default; its address jumpers can change it
MODE1, PRESCALE, LED0_ON_L = 0x00, 0xFE, 0x06
OSCILLATOR_HZ = 25_000_000
EXPECTED_HZ = 50
DEFAULT_PULSE_RANGE = (750, 2250)       # microseconds for 0 to 180 degrees, unless the servo is set up otherwise


def frequency(prescale):
    return OSCILLATOR_HZ / (4096 * (prescale + 1))


def pulse_us(channel_registers, hz):
    """Microseconds the channel's output is high each cycle, or None when it is off."""
    on_l, on_h, off_l, off_h = channel_registers
    if off_h & 0x10:                      # full off
        return None
    if on_h & 0x10:                       # full on
        return 1e6 / hz
    on, off = on_l | (on_h & 0x0F) << 8, off_l | (off_h & 0x0F) << 8
    ticks = (off - on) % 4096
    return ticks / 4096 * 1e6 / hz if ticks else None


def describe(devices, read, channels, ranges=None):
    """Lines to show. devices: the addresses that answered; read(address, register, length) -> bytes;
    channels: {name: channel number} of the servos the config uses.
    ranges: {name: (low, high)} the pulse widths set for each servo; the library's usual range if left out."""
    if not devices:
        return ["No I2C device answered.",
                "I2C may be switched off (sudo raspi-config, Interface Options, I2C), or the board's SDA, SCL,",
                "VCC and ground wires are not connected, or the board has no power."]
    lines = ["Devices found: " + ", ".join(f"0x{address:02x}" for address in sorted(devices))]
    if PCA_ADDRESS not in devices:
        lines.append(f"Nothing at 0x{PCA_ADDRESS:02x}, the servo board's usual address. Check the board's address "
                     "jumpers, its power and its wiring.")
        return lines
    lines.append(f"Servo board (PCA9685) found at 0x{PCA_ADDRESS:02x}.")

    mode, = read(PCA_ADDRESS, MODE1, 1)
    prescale, = read(PCA_ADDRESS, PRESCALE, 1)
    hz = frequency(prescale)
    lines.append(f"PWM frequency {hz:.0f} Hz (the program sets {EXPECTED_HZ}); "
                 f"mode 0x{mode:02x}, {'ASLEEP' if mode & 0x10 else 'awake'}.")
    if mode & 0x10 or abs(hz - EXPECTED_HZ) > 5:
        lines.append("The board is not in the state the program leaves it in. It has been reset since the program "
                     "set it up, most often by the servos' power dropping out. Restart the menu to set it up "
                     "again, and look at the servo supply.")
    for name, number in channels.items():
        registers = read(PCA_ADDRESS, LED0_ON_L + 4 * number, 4)
        width = pulse_us(registers, hz if hz else EXPECTED_HZ)
        if width is None:
            lines.append(f"Channel {number} ({name}): no pulse. Nothing has been sent to it since the board was set up.")
        else:
            low, high = (ranges or {}).get(name, DEFAULT_PULSE_RANGE)
            angle = (width - low) / (high - low) * 180
            lines.append(f"Channel {number} ({name}): pulse {width:.0f} µs, about {angle:.0f}° "
                         f"on the {low}-{high} µs range set for it.")
    return lines


def check(channels, ranges=None):
    """Scan the real bus and describe the servo board."""
    import board
    import busio
    i2c = busio.I2C(board.SCL, board.SDA)
    try:
        while not i2c.try_lock():
            pass
        try:
            devices = i2c.scan()

            def read(address, register, length):
                buffer = bytearray(length)
                i2c.writeto_then_readfrom(address, bytes([register]), buffer)
                return bytes(buffer)
            return describe(devices, read, channels, ranges)
        finally:
            i2c.unlock()
    finally:
        i2c.deinit()
