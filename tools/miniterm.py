#!/usr/bin/env python3
#====================================================================================
# Patched version of Python serial miniterm
# Enables patching of the output line,
# avoids stack traces after serial errors, and
# releases the serial port immediately on exit
#
# This file is part of makeESPArduino
# License: LGPL 2.1
# General and full license information is available at:
#    https://github.com/plerup/makeEspArduino
#
# Copyright (c) 2026 Peter Lerup. All rights reserved.
#
#====================================================================================

import serial
import os
from serial.tools import miniterm

try:
    # Optional external line-patching function
    from miniterm_patch import patch_line
except ImportError:
    patch_line = None

# Kept to be able to fall back to the unmodified behavior
_orig_reader = miniterm.Miniterm.reader

def reader(self):
    line_buffer = ""
    try:
        if not patch_line:
            # No line patching wanted, use the original reader. It shows all
            # received characters immediately, also such not ending a line,
            # and it honors the raw and filter options
            _orig_reader(self)
            return
        while self.alive:
            data = self.serial.read(self.serial.in_waiting or 1)
            if not data:
                continue
            try:
                text = data.decode(self.rx_encoding, errors="replace")
            except Exception:
                text = data.decode(errors="replace")
            line_buffer += text
            while "\n" in line_buffer:
                line, line_buffer = line_buffer.split("\n", 1)
                # User hook
                line = patch_line(line)
                self.console.write(line + "\n")

    except OSError:
        # Also catches serial.SerialException and the PermissionError which
        # the original error handling may cause when TIOCSTI is disabled
        # Exit immediately without a traceback
        self.console.write("\033[1;31m* Serial error. Exit\033[0m\n")
        self.console.cleanup()
        os._exit(0)

#------------------------------------------------------------------------------

# Apply monkey-patch
miniterm.Miniterm.reader = reader

miniterm.main()
