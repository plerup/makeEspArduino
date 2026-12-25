#!/usr/bin/env python3
#====================================================================================
# size_conv.py
#
# Conversion of memory sizes for the flash operations
#
# Usage: size_conv.py bytes <flash def>   Number of bytes of a flash layout, e.g. 4M1M
#        size_conv.py hex <value>         Hexadecimal form of a number, a number with
#                                         the suffix k or M, or ALL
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
import sys

op, value = (sys.argv[1:3] + ["", ""])[:2]
if op == "bytes":
    found = re.search(r"(\d+)([MK])", value)
    if not found:
        sys.exit("Invalid memory size")
    sys.stdout.write(str(int(found.group(1)) * (1024 * 1024 if found.group(2) == "M" else 1024)))
elif op == "hex":
    found = re.fullmatch(r"(\d+)([kKmM])?", value)
    if value.upper() == "ALL":
        sys.stdout.write("ALL")
    elif re.match(r"0x[0-9a-f]+$", value, re.I):
        sys.stdout.write("0x%X" % int(value, 16))
    elif found:
        factor = {"k": 1024, "m": 1024 * 1024}.get((found.group(2) or "").lower(), 1)
        sys.stdout.write("0x%X" % (int(found.group(1)) * factor))
    else:
        sys.stdout.write(value)
else:
    sys.exit("Usage: size_conv.py bytes|hex <value>")
