#!/usr/bin/env python3
#====================================================================================
# find_port.py
#
# Finds the USB serial port to use for flashing and prints its name.
#
# Usage: find_port.py [--probe <mcu> <read mac command> <esptool command...>]
#
# Without --probe the first detected USB serial port is selected.
# With --probe, and when more than one port is detected, each port is asked
# for its chip type via esptool and the first one which matches the requested
# mcu is selected. Please note that probing resets the connected boards.
#
# This file is part of makeESPArduino
# License: LGPL 2.1
# General and full license information is available at:
#    https://github.com/plerup/makeEspArduino
#
# Copyright (c) 2026 Peter Lerup. All rights reserved.
#
#====================================================================================

import re
import subprocess
import sys

# USB vendor id of the native USB interface of Espressif chips.
# This interface is not available on the ESP8266
ESPRESSIF_VID = 0x303A
PROBE_TIMEOUT = 20

#------------------------------------------------------------------------------

def info(text):
    sys.stderr.write(text + "\n")

#------------------------------------------------------------------------------

def natural_key(port):
    # Sort ttyUSB2 before ttyUSB10
    return [int(s) if s.isdigit() else s for s in re.split(r"(\d+)", port.device)]

#------------------------------------------------------------------------------

def chip_to_mcu(chip_name):
    # Convert the chip name reported by esptool, e.g. "ESP32-D0WDQ6",
    # "ESP32-S3" or "ESP8266EX", to the mcu name used by the Arduino cores
    name = chip_name.lower().replace("-", "")
    if name.startswith(("esp8266", "esp8285")):
        return "esp8266"
    variant = re.match(r"esp32([schp]\d+)", name)
    if variant:
        return "esp32" + variant.group(1)
    return "esp32" if name.startswith("esp32") else name

#------------------------------------------------------------------------------

def probe(port, read_mac, esptool):
    # Let esptool detect the chip type, returns the full chip name or None
    try:
        res = subprocess.run(esptool + ["--port", port, read_mac],
                             stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                             stdin=subprocess.DEVNULL, timeout=PROBE_TIMEOUT)
    except (OSError, subprocess.TimeoutExpired):
        return None
    out = re.sub(r"\x1b\[[0-9;]*[A-Za-z]", "", res.stdout.decode(errors="replace"))
    # "Chip is ESP8266EX" or "Chip type:          ESP32-D0WDQ6 (revision v0.0)"
    found = re.search(r"^Chip (?:is|type:)\s+(\S+)", out, re.MULTILINE)
    return found.group(1) if found else None

#------------------------------------------------------------------------------

def main():
    try:
        from serial.tools import list_ports
    except ImportError:
        return
    ports = sorted((p for p in list_ports.comports() if p.vid is not None), key=natural_key)
    if not ports:
        return
    args = sys.argv[1:]
    if args[:1] == ["--serial"]:
        # Serial number of the given port when it is the built in USB of an ESP32 chip,
        # used for selecting the same device for JTAG
        for port in ports:
            if port.device in args[1:] and port.vid == ESPRESSIF_VID and port.serial_number:
                print(port.serial_number)
        return
    if len(ports) == 1 or len(args) < 4 or args[0] != "--probe":
        print(ports[0].device)
        return

    mcu, read_mac, esptool = args[1].lower(), args[2], args[3:]
    info("- Several serial ports found, searching for one with chip type: %s ..." % mcu)
    result = []
    for port in ports:
        if port.vid == ESPRESSIF_VID and mcu == "esp8266":
            result.append((port.device, "Espressif native USB"))
            continue
        chip = probe(port.device, read_mac, esptool)
        if chip and chip_to_mcu(chip) == mcu:
            info("  Using %s (%s)" % (port.device, chip))
            print(port.device)
            return
        result.append((port.device, chip or "no response"))
    info("* No serial port with chip type %s was found:" % mcu)
    for device, chip in result:
        info("    %s: %s" % (device, chip))

#------------------------------------------------------------------------------

if __name__ == "__main__":
    main()
