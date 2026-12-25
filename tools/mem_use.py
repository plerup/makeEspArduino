#!/usr/bin/env python3
#====================================================================================
# mem_use.py
#
# Shows summary of flash and RAM memory
#
# Usage: <size command> | mem_use.py <flash sections regexp> <RAM sections regexp>
#
# This file is part of makeESPArduino
# License: LGPL 2.1
# General and full license information is available at:
#    https://github.com/plerup/makeEspArduino
#
# Copyright (c) 2016-2026 Peter Lerup. All rights reserved.
#
#====================================================================================

import re
import sys


def section_size(sections, line):
    found = re.search(sections, line) if sections else None
    return int(found.group(1) or 0) if found and found.groups() else 0


flash_sections, ram_sections = sys.argv[1:3]
flash_tot = 0
ram_tot = 0
for line in sys.stdin:
    flash_tot += section_size(flash_sections, line)
    ram_tot += section_size(ram_sections, line)
print("\nMemory summary")
print("  %-6s %6d bytes\n  %-6s %6d bytes\n" % ("RAM:", ram_tot, "Flash:", flash_tot))
