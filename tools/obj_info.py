#!/usr/bin/env python3
#====================================================================================
# obj_info.py
#
# Show memory usage for object files
#
# Usage: obj_info.py <size command> <format> <sort column> <object files...>
#
#   format        1 for tab separated output
#   sort column   0 to 4: Flash, RAM, data, rodata, bss
#
# This file is part of makeESPArduino
# License: LGPL 2.1
# General and full license information is available at:
#    https://github.com/plerup/makeEspArduino
#
# Copyright (c) 2021-2026 Peter Lerup. All rights reserved.
#
#====================================================================================

import os
import re
import subprocess
import sys

A = re.ASCII
size_com, form_type, sort_arg = sys.argv[1:4]
obj_files = sys.argv[4:]
tabs = form_type.strip() == "1"
form = "%s\t%s\t%s\t%s\t%s\t%s" if tabs else "%-38.38s %7s %7s %7s %7s %7s"
try:
    sort_index = max(0, min(4, int(sort_arg)))
except ValueError:
    sort_index = 1
sys.stdout.reconfigure(newline="\n")

print(form % ("File", "Flash", "RAM", "data", "rodata", "bss"))
if not tabs:
    print("-" * 78)

SECTIONS = (
    (0, re.compile(r"(?:\.irom0\.text|\.text|\.text1|\.data|\.rodata)\S*\s+([0-9]+)", A)),
    (2, re.compile(r"^.data\S*\s+([0-9]+)", A)),
    (3, re.compile(r"^.rodata\S*\s+([0-9]+)", A)),
    (4, re.compile(r"^.bss\S*\s+([0-9]+)", A)),
)

info = []
for obj_file in obj_files:
    name = os.path.basename(obj_file)
    if not name.endswith(".o"):
        continue
    sizes = [0] * 5
    res = subprocess.run([size_com, "-A", obj_file], stdout=subprocess.PIPE,
                         stderr=subprocess.DEVNULL, universal_newlines=True)
    for line in res.stdout.split("\n"):
        for index, pattern in SECTIONS:
            found = pattern.search(line)
            if found:
                sizes[index] += int(found.group(1))
    sizes[1] = sizes[2] + sizes[3] + sizes[4]
    info.append((name[:-2], sizes))

for name, sizes in sorted(info, key=lambda item: (-item[1][sort_index], -item[1][0], item[0])):
    print(form % ((name,) + tuple(sizes)))
