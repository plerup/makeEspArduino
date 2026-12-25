#!/usr/bin/env python3
#====================================================================================
# crash_tool.py
#
# Analyzes crash dumps for esp8266 and esp32
# Completely based on the work in these two repos:
#  https://github.com/me-no-dev/EspExceptionDecoder
#  https://github.com/littleyoda/EspStackTraceDecoder
#
# Usage: crash_tool.py <addr2line command> <elf file>
#        The stack trace is read from standard input
#
# This file is part of makeESPArduino
# License: LGPL 2.1
# General and full license information is available at:
#    https://github.com/plerup/makeEspArduino
#
# Copyright (c) 2020-2026 Peter Lerup. All rights reserved.
#
#====================================================================================

import os
import re
import shutil
import subprocess
import sys

EXCEPTIONS = (
    "Illegal instruction",
    "SYSCALL instruction",
    "InstructionFetchError: Processor internal physical address or data error during instruction fetch",
    "LoadStoreError: Processor internal physical address or data error during load or store",
    "Level1Interrupt: Level-1 interrupt as indicated by set level-1 bits in the INTERRUPT register",
    "Alloca: MOVSP instruction, if caller's registers are not in the register file",
    "IntegerDivideByZero: QUOS, QUOU, REMS, or REMU divisor operand is zero",
    "reserved",
    "Privileged: Attempt to execute a privileged operation when CRING ? 0",
    "LoadStoreAlignmentCause: Load or store to an unaligned address",
    "reserved",
    "reserved",
    "InstrPIFDataError: PIF data error during instruction fetch",
    "LoadStorePIFDataError: Synchronous PIF data error during LoadStore access",
    "InstrPIFAddrError: PIF address error during instruction fetch",
    "LoadStorePIFAddrError: Synchronous PIF address error during LoadStore access",
    "InstTLBMiss: Error during Instruction TLB refill",
    "InstTLBMultiHit: Multiple instruction TLB entries matched",
    "InstFetchPrivilege: An instruction fetch referenced a virtual address at a ring level less than CRING",
    "reserved",
    "InstFetchProhibited: An instruction fetch referenced a page mapped with an attribute that does not permit instruction fetch",
    "reserved",
    "reserved",
    "reserved",
    "LoadStoreTLBMiss: Error during TLB refill for a load or store",
    "LoadStoreTLBMultiHit: Multiple TLB entries matched for a load or store",
    "LoadStorePrivilege: A load or store referenced a virtual address at a ring level less than CRING",
    "reserved",
    "LoadProhibited: A load referenced a page mapped with an attribute that does not permit loads",
    "StoreProhibited: A store referenced a page mapped with an attribute that does not permit stores",
)

GREEN, RED, BLUE = 32, 31, 34


def bold(color, text):
    sys.stdout.write("\033[1;%dm%s\033[0m" % (color, text))
    sys.stdout.flush()


if len(sys.argv) != 3:
    sys.exit("Usage: crash_tool.py <addr2line command> <elf file>")
addr2line, elf_file_name = sys.argv[1:]
if not (os.path.isfile(addr2line) or shutil.which(addr2line)):
    sys.exit("Failed to locate addr2line: %s" % addr2line)
max_width = shutil.get_terminal_size().columns

bold(GREEN, "Paste your stack trace here!\n\n")
addr = []
reason = ""
for line in sys.stdin:
    if "<<<stack" in line:
        break
    found = re.search(r"Exception \((\d+)\):", line)
    if found:
        number = int(found.group(1))
        reason = line + (EXCEPTIONS[number] if number < len(EXCEPTIONS) else "")
    found = re.search(r"Guru Meditation Error: (.+)", line)
    if found:
        reason = found.group(1)
    addr += re.findall(r"40[0-2][0-9a-f]{5}", line)
    if "Backtrace:" in line:
        break
print()
bold(RED, reason + "\n\n")
bold(GREEN, "=== Stack trace ===\n\n")
res = subprocess.run([addr2line, "-aipfC", "-e", elf_file_name] + addr, stdin=subprocess.DEVNULL,
                     stdout=subprocess.PIPE, universal_newlines=True, errors="replace")
for line in res.stdout.split("\n"):
    found = re.search(r"\S+:\s+(.+) at (\S+)", line)
    if not found:
        continue
    bold(BLUE, found.group(1) + "\n")
    path = found.group(2)
    if len(path) > max_width - 2:
        path = ".." + path[-(max_width - 4):]
    print("  " + path)
print()
