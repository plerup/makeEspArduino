#!/usr/bin/env python3
#====================================================================================
# board_op.py
#
# Performs search operations on the Arduino boards file
#
# Usage: board_op.py <boards file> <board> <operation>
#
# This file is part of makeESPArduino
# License: LGPL 2.1
# General and full license information is available at:
#    https://github.com/plerup/makeEspArduino
#
# Copyright (c) 2020-2026 Peter Lerup. All rights reserved.
#
#====================================================================================

import re
import sys

A = re.ASCII
if len(sys.argv) != 4:
    sys.exit("Usage: board_op.py <boards file> <board> <operation>")
file_name, board_name, op = sys.argv[1:]
sys.stdout.reconfigure(encoding="utf-8", errors="surrogateescape", newline="\n")

flash_def_match = r"\.menu\.(?:FlashSize|eesz)\.([^.]+)=(.+)"
lwip_def_match = r"\.menu\.(?:LwIPVariant|ip)\.(\w+)=(.+)"

try:
    with open(file_name, encoding="utf-8", errors="surrogateescape", newline="\n") as f:
        board_conf = f.read()
except OSError:
    sys.exit("Failed to open: %s" % file_name)

# Match the complete board identifier at the start of a line only
board_match = "^" + re.escape(board_name)


def first(pattern):
    found = re.search(pattern, board_conf, re.M | A)
    return found.group(1) if found else ""


def list_matches(title, pattern, form):
    print(title)
    for line in board_conf.split("\n"):
        found = re.match(pattern, line, A)
        if found:
            print(form % found.groups())


result = ""
if op == "first":
    result = first(r"(\w+)\.name=")
elif op == "check":
    result = "1" if re.search(board_match + r"\.name=", board_conf, re.M) else ""
elif op == "first_flash":
    result = first(board_match + flash_def_match)
elif op == "first_lwip":
    result = first(board_match + lwip_def_match)
elif op == "list_names":
    list_matches("=== Available boards ===", r"([\w\-]+)\.name=(.+)", "%-20s %s")
elif op == "list_flash":
    list_matches("=== Memory configurations for board: %s ===" % board_name,
                 board_match + flash_def_match, "%-10s %s")
elif op == "list_lwip":
    list_matches("=== lwip configurations for board: %s ===" % board_name,
                 board_match + lwip_def_match, "%-10s %s")

sys.stdout.write(result)
