#!/usr/bin/env python3
#====================================================================================
# parse_arduino.py
#
# Parses Arduino configuration files and writes the content
# of a corresponding makefile
#
# Usage: parse_arduino.py <esp root> <board> <flash def> <partition scheme>
#                         <os name> <lwip variant> <description files...>
#
# This file is part of makeESPArduino
# License: LGPL 2.1
# General and full license information is available at:
#    https://github.com/plerup/makeEspArduino
#
# Copyright (c) 2016-2026 Peter Lerup. All rights reserved.
#
#====================================================================================

import os
import re
import sys

A = re.ASCII
PROP_LINE = re.compile(r"(\w[\w\-.]+)=(.*)", A)
PROP_REF = re.compile(r"\{([\w\-.]+)\}", A)


class Vars(dict):
    # An undefined property is an empty string
    def __missing__(self, key):
        return ""


def is_set(val):
    return val not in (None, "", "0")


def first_set(*vals):
    for val in vals:
        if is_set(val):
            return val
    return vals[-1]


def die(text):
    sys.stdout.flush()
    sys.stderr.write(text + "\n")
    sys.exit(1)


def out(text):
    sys.stdout.write(text + "\n")


def read_lines(file_name):
    # The files are handled as they are, whatever their encoding is
    try:
        with open(file_name, encoding="utf-8", errors="surrogateescape", newline="\n") as f:
            for line in f:
                yield line.rstrip(" \t\r\n\f\v")
    except OSError:
        die("Failed to open: %s" % file_name)


def esptool_name(text):
    return text.replace(".esptool_py.", ".esptool.")


def hex_value(text):
    try:
        return int(text, 16)
    except ValueError:
        return 0

#------------------------------------------------------------------------------

if len(sys.argv) < 7:
    die("Usage: parse_arduino.py <esp root> <board> <flash def> <partition scheme> <os name> <lwip variant> <files...>")

esp_root, board, flash_size, partition_scheme, os_name, lwip_variant = sys.argv[1:7]
files = sys.argv[7:]
sys.stdout.reconfigure(encoding="utf-8", errors="surrogateescape", newline="\n")

vars = Vars()
os_match = re.compile(r"(.+)\." + os_name + "$")
board_prefix = board + "."
menu_prefix = board + ".menu."


def def_var(name, var):
    out("%s ?= %s" % (var, vars[name]))
    vars[name] = "$(%s)" % var


def multi_com(match):
    pattern = re.compile(match)
    return " && \\\n".join(vars[name] for name in sorted(vars) if pattern.fullmatch(name))


def set_os_variant(key):
    found = os_match.search(key)
    if not found:
        return
    name, value = found.group(1), vars[key]
    if os_name == "windows":
        # The commands are run by the shell of Git for Windows and not by cmd. The general
        # variants of the hooks, which are shell commands, are therefore used instead of
        # the ones for Windows, and so are commands which are cmd files
        if name.startswith("recipe.hooks.") or re.search(r'\.cmd"?$', value):
            return
        # Paths are always written with forward slashes
        value = value.replace("\\", "/")
    vars[name] = value


def set_make_context():
    # Some defaults and makeEspArduino build-context properties.
    # These are re-applied after an arduino-cli property import so CLI resolves the
    # board/platform configuration while makeEspArduino remains in control of its
    # own build paths and generated file names.
    vars["runtime.platform.path"] = esp_root
    vars["includes"] = "$(C_INCLUDES)"
    vars["runtime.ide.version"] = "10605"
    vars["runtime.ide.path"] = esp_root
    vars["build.arch"] = "$(UC_CHIP)"
    vars["build.project_name"] = "$(MAIN_NAME)"
    vars["build.path"] = "$(BUILD_DIR)"
    vars["build.core.path"] = "$(BUILD_DIR)"
    vars["object_files"] = "$^ $(BUILD_INFO_OBJ)"
    vars["archive_file_path"] = "$(CORE_LIB)"
    vars["build.sslflags"] = "$(SSL_FLAGS)"
    vars["build.mmuflags"] = "$(MMU_FLAGS)"
    vars["build.vtable_flags"] = "$(VTABLE_FLAGS)"
    vars["build.source.path"] = "$(dir $(SKETCH))"
    vars["build.variant.path"] = "$(ESP_ROOT)/variants/" + board
    vars["runtime.os"] = "$(OS)"
    vars["build.fqbn"] = "generic"
    vars["_id"] = board


set_make_context()

# Parse the Arduino description files. For a git checkout these are the
# authoritative configuration source, preserving the historical parser
# behavior. For a Boards Manager installation arduino-cli is authoritative;
# here we only retain raw board menu entries needed for makeEspArduino's
# explicit FLASH_DEF/LWIP_VARIANT overrides and verify that the board exists.
cli_properties = os.environ.get("ARDUINO_CLI_PROPERTIES", "")
raw_vars = {}
board_defined = False
# The first declared option of every board menu, in the order of the files
menu_default = {}
menu_option = re.compile(re.escape(menu_prefix) + r"([^.]+)\.([^.]+)(?:\..*)?=(.*)$")
for file_name in files:
    for line in read_lines(file_name):
        # A menu option is declared by the option label itself:
        #   board.menu.MenuId.OptionId=Display text
        # It may have no subordinate build/upload properties at all.
        # Therefore detect the option from both the label and any nested
        # properties. Otherwise an empty/default option can be skipped and
        # the next option with a .build.* property selected incorrectly.
        found = menu_option.match(line)
        if found:
            menu_default.setdefault(found.group(1), found.group(2))

        found = PROP_LINE.match(line)
        if not found:
            continue
        raw_key, raw_val = found.groups()
        raw_vars[raw_key] = raw_val
        if raw_key == board + ".name":
            board_defined = True

        if cli_properties:
            continue

        key = esptool_name(raw_key)
        val = esptool_name(raw_val)

        # In git-checkout mode, defer board menu entries until all files have
        # been read. Arduino selects one option per menu (the first declared
        # option when no FQBN option is supplied), and the selected menu
        # properties override the base board properties.
        if key.startswith(menu_prefix):
            continue

        if key.startswith(board_prefix):
            key = key[len(board_prefix):]
        if not is_set(vars.get(key)):
            vars[key] = val
        set_os_variant(key)


def has_option(menu, option):
    prefix = "%s%s.%s." % (menu_prefix, menu, option)
    return any(key.startswith(prefix) for key in raw_vars)


if not cli_properties:
    # Apply Arduino board-menu defaults for a git checkout. The Arduino build
    # system selects the first declared option of each menu when the FQBN does not
    # explicitly select one. Menu properties then override base board properties.
    # makeEspArduino's historical FLASH_DEF and LWIP_VARIANT selectors override the
    # corresponding default option when the requested option exists.
    menu_selected = dict(menu_default)
    for menu in ("FlashSize", "eesz"):
        if has_option(menu, flash_size):
            menu_selected[menu] = flash_size
    for menu in ("LwIPVariant", "ip"):
        if has_option(menu, lwip_variant):
            menu_selected[menu] = lwip_variant
    # ESP32 partition selection is independent of ESP8266 FLASH_DEF.
    if is_set(partition_scheme) and has_option("PartitionScheme", partition_scheme):
        menu_selected["PartitionScheme"] = partition_scheme

    # Apply the selected option of every menu. Assignment is intentional:
    # Arduino menu properties override base board properties.
    menu_prop = re.compile(re.escape(menu_prefix) + r"([^.]+)\.([^.]+)\.(.+)$")
    for key, val in raw_vars.items():
        found = menu_prop.match(key)
        if not found:
            continue
        menu, option, dst = found.groups()
        if menu_selected.get(menu) != option:
            continue
        dst = esptool_name(dst)
        vars[dst] = esptool_name(val)
        set_os_variant(dst)
else:
    # For a Boards Manager installation import the *complete* board/platform
    # property set selected by Arduino CLI. The makefile requests
    # --show-properties=unexpanded: Arduino therefore performs the difficult work
    # of selecting board/menu defaults and package dependencies, while references
    # such as {build.flash_mode} remain available for makeEspArduino substitutions.
    if not os.path.isfile(cli_properties) or os.path.getsize(cli_properties) == 0:
        die("* Missing arduino-cli property file %s" % cli_properties)
    for line in read_lines(cli_properties):
        found = PROP_LINE.match(line)
        if found:
            vars[esptool_name(found.group(1))] = esptool_name(found.group(2))

    # CLI properties may contain build-context values meaningful to Arduino's
    # own build command. Restore makeEspArduino's corresponding placeholders.
    set_make_context()

    # Preserve makeEspArduino's explicit flash-size, partition, and LwIP selectors. These
    # are user-facing make variables predating FQBN board options. Apply all
    # properties belonging to the requested menu option on top of the CLI
    # defaults, without reimplementing default-menu selection.
    selectors = [(r"(?:FlashSize|eesz)", flash_size), (r"(?:LwIPVariant|ip)", lwip_variant)]
    if is_set(partition_scheme):
        selectors.append((r"PartitionScheme", partition_scheme))
    for menu, option in selectors:
        option_prop = re.compile(re.escape(menu_prefix) + menu + r"\." + re.escape(option) + r"\.(.+)$")
        for key, val in raw_vars.items():
            found = option_prop.match(key)
            if found:
                vars[esptool_name(found.group(1))] = val

# Make the display names of the board menu options available for the
# information printed after a build, e.g. menu.eesz.4M2M
menu_label = re.compile(re.escape(menu_prefix) + r"([^.]+\.[^.]+)$")
for key, val in raw_vars.items():
    found = menu_label.match(key)
    if found and not is_set(vars.get("menu." + found.group(1))):
        vars["menu." + found.group(1)] = val

if not board_defined:
    die("* Unknown board %s" % board)

# Disable the new options handling as makeEspArduino already has this functionality
vars["build.opt.flags"] = ""
if not is_set(vars.get("upload.resetmethod")):
    vars["upload.resetmethod"] = "--before default_reset --after hard_reset"
out("# Board definitions")
def_var("build.code_debug", "CORE_DEBUG_LEVEL")
def_var("build.f_cpu", "F_CPU")
def_var("build.flash_mode", "FLASH_MODE")
def_var("build.cdc_on_boot", "CDC_ON_BOOT")
def_var("build.flash_freq", "FLASH_SPEED")
def_var("upload.resetmethod", "UPLOAD_RESET")
def_var("upload.speed", "UPLOAD_SPEED")
vars["serial.port"] = "$(UPLOAD_PORT)"

# Arduino tool recipes use a local property namespace. For example, inside
# tools.esptool.upload.pattern, {path}, {cmd}, {upload.flash_prefix} and
# {upload.pattern_args} refer to properties below tools.esptool.*. Qualify
# every such reference before the normal global expansion below. This keeps
# the parser aligned with the Arduino platform specification as new tool-local
# properties are added, instead of special-casing individual placeholders.
tool_prop = re.compile(r"tools\.([^.]+)\.")
for key in list(vars):
    found = tool_prop.match(key)
    if not found:
        continue
    tool_prefix = "tools.%s." % found.group(1)
    vars[key] = PROP_REF.sub(
        lambda ref: "{%s%s}" % (tool_prefix if tool_prefix + ref.group(1) in vars else "", ref.group(1)),
        vars[key])

# Some platform versions include upload.pattern_args in upload.pattern, while
# older ones expect the caller to append it. Remember which form this
# platform uses before property expansion so arguments are emitted exactly once.
upload_pattern_has_args = re.search(r"\{(?:tools\.esptool\.)?upload\.pattern_args\}",
                                    vars["tools.esptool.upload.pattern"])

# The optimization flags of the ESP32 core have a variant for debugging
opt_debug = vars["compiler.optimization_flags.debug"]
if is_set(opt_debug):
    # Macro debug information (-g3) makes the gdb for RISC-V need more than ten
    # seconds for each source file it enters, the normal level is kept
    opt_debug = " ".join(f for f in opt_debug.split() if f != "-g3")
    out("COMP_OPT_FLAGS ?= $(if $(filter 1,$(DEBUG_BUILD)),%s,%s)" % (opt_debug, vars["compiler.optimization_flags"]))
    vars["compiler.optimization_flags"] = "$(COMP_OPT_FLAGS)"

vars["compiler.cpreprocessor.flags"] += " $(C_PRE_PROC_FLAGS)"
vars["build.extra_flags"] += " $(BUILD_EXTRA_FLAGS)"
# Expand all variables
quoted_define = re.compile(r'(-D\w+=)"([^"]+)"', A)
for key in sorted(vars):
    # Repeat as long as a property reference is actually replaced. A value may
    # also contain literal braces, e.g. Tcl syntax in debug configurations, and
    # those must be left as they are.
    val = vars[key]
    count = 0
    while True:
        val, replaced = PROP_REF.subn(lambda ref: vars[ref.group(1)], val, count=1)
        if not replaced:
            break
        val = val.replace('""', "", 1)
        vars[key] = val
        count += 1
        # A property referring to itself grows for every replacement
        if count > 1000 or len(val) > 1000000:
            die("* Recursive property definition: %s" % key)
    # Some additional replacements
    val = re.sub(r" -o\s+$", "", val, count=1, flags=A)
    vars[key] = quoted_define.sub(r'\1\\"\2\\"', val)
def_var("compiler.warning_flags", "COMP_WARNINGS")

# Debugging with gdb and OpenOCD, this is only defined by the ESP32 core
if is_set(vars["debug.server.openocd.path"]):
    out("# Debugging")
    out("GDB_FILE ?= %s%s-gdb" % (vars["debug.toolchain.path"], vars["debug.toolchain.prefix"]))
    out("OPENOCD_FILE ?= %s" % vars["debug.server.openocd.path"])
    out("OPENOCD_SCRIPTS ?= %s" % vars["debug.server.openocd.scripts_dir"])
    out("OPENOCD_CFG ?= %s" % vars["debug.server.openocd.scripts.0"])

# Print the makefile content
out("MCU = %s" % vars["build.mcu"])
out("INCLUDE_VARIANT = %s" % vars["build.variant"])
out("VTABLE_FLAGS?=-DVTABLES_IN_FLASH")
out("MMU_FLAGS?=-DMMU_IRAM_SIZE=0x8000 -DMMU_ICACHE_SIZE=0x8000")
out("SSL_FLAGS?=")
out("BOOT_LOADER?=%s/bootloaders/eboot/eboot.elf" % esp_root)
# ESP32 defines esptool through tools.esptool.*, while ESP8266 uses
# runtime.tools.esptool.path together with compiler.elf2hex.cmd.
# Use the properties supplied by the platform instead of assuming either layout.
esptool_path = first_set(vars["tools.esptool.path"], vars["tools.esptool_py.path"],
                         vars["runtime.tools.esptool.path"])
esptool_cmd = first_set(vars["tools.esptool.cmd"], vars["tools.esptool_py.cmd"],
                        vars["compiler.elf2hex.cmd"])
if is_set(esptool_cmd):
    esptool_file = esptool_cmd
    # Some platforms, notably ESP8266 git checkouts, define cmd as an
    # absolute executable path and leave tools.esptool.path empty.
    if not re.match(r"(?:/|[A-Za-z]:[\\/])", esptool_cmd) and is_set(esptool_path):
        esptool_file = "%s/%s" % (esptool_path, esptool_cmd)
    out("ESPTOOL_FILE = %s" % esptool_file)

if cli_properties:
    fs_tool = os.environ.get("MK_FS_MATCH", "")
    if fs_tool:
        fs_path = first_set(vars["runtime.tools.%s.path" % fs_tool], vars["tools.%s.path" % fs_tool])
        if not is_set(fs_path):
            die("* arduino-cli did not resolve runtime.tools.%s.path" % fs_tool)
        out("MK_FS_PATH = %s/%s" % (fs_path, first_set(vars["tools.%s.cmd" % fs_tool], fs_tool)))
# Full path of the C compiler, used for locating the other toolchain binaries
out("CC_FILE = %s%s" % (vars["compiler.path"], vars["compiler.c.cmd"]))
out("# Commands")
out("C_COM=$(C_COM_PREFIX) %s" % vars["recipe.c.o.pattern"])
out("CPP_COM=$(CPP_COM_PREFIX) %s" % vars["recipe.cpp.o.pattern"])
out("S_COM=%s" % vars["recipe.S.o.pattern"])
out('LIB_COM="%s%s" %s' % (vars["compiler.path"], vars["compiler.ar.cmd"], vars["compiler.ar.flags"]))
out("CORE_LIB_COM=%s" % vars["recipe.ar.pattern"])
out("LD_COM=%s" % vars["recipe.c.combine.pattern"])
if not is_set(vars["build.partitions"]):
    out("PART_FILE?=%s/tools/partitions/default.csv" % esp_root)
val = first_set(vars["recipe.objcopy.eep.pattern"], vars["recipe.objcopy.partitions.bin.pattern"])
val = re.sub(r'"([^"]+\.csv)"', lambda found: "$(PART_FILE)", val, count=1)
out("GEN_PART_COM=%s" % val)
val = re.sub(r'[^"]+/bootloaders/eboot/eboot.elf', lambda found: "$(BOOT_LOADER)",
             multi_com(r"recipe\.objcopy\.hex.*\.pattern"), count=1)
if not is_set(val):
    val = multi_com(r"recipe\.objcopy\.bin.*\.pattern")
out("OBJCOPY=%s" % val)
out("SIZE_COM=%s" % vars["recipe.size.pattern"])
upload_com = vars["tools.esptool.upload.pattern"]
if not upload_pattern_has_args:
    upload_com += " " + vars["tools.esptool.upload.pattern_args"]
out("UPLOAD_COM?=%s" % upload_com)
if is_set(vars["build.spiffs_start"]):
    # ESP8266 keeps the historical build.spiffs_* names even for LittleFS.
    out("FS_START?=%s" % vars["build.spiffs_start"])
    out("FS_SIZE?=0x%X" % (hex_value(vars["build.spiffs_end"]) - hex_value(vars["build.spiffs_start"])))
elif is_set(vars["build.partitions"]):
    # ESP32 PREBUILD resolves the selected partition table here.
    out("PART_FILE?=$(BUILD_DIR)/partitions.csv")
    out("COMMA=,")
    # Keep these recursive so partition parsing only happens when an FS target
    # actually needs the values. Dollar signs are doubled for GNU Make so awk
    # receives its own field references ($2 and $3). The comment character is given
    # as an octal code, as make 3.81 takes a "#" as the start of a comment here.
    out("FS_SPEC=$(subst $(COMMA), ,$(shell awk -F, '/^[[:space:]]*\\043/ {next} "
        '{gsub(/[[:space:]]/,"",$$2); gsub(/[[:space:]]/,"",$$3); '
        'if ($$2 == "data" && $$3 == "spiffs") {print; exit}}\' $(PART_FILE)))')
    out("FS_START=$(word 4,$(FS_SPEC))")
    out("FS_SIZE=$(word 5,$(FS_SPEC))")
if not is_set(vars["build.spiffs_blocksize"]):
    vars["build.spiffs_blocksize"] = "4096"
out("FS_BLOCK_SIZE?=%s" % vars["build.spiffs_blocksize"])
out('MK_FS_COM?="$(MK_FS_PATH)" -b $(FS_BLOCK_SIZE) -s $(FS_SIZE) -c $(FS_DIR) $(FS_IMAGE)')
out('EXTRACT_FS_COM?="$(MK_FS_PATH)" -b $(FS_BLOCK_SIZE) -s $(FS_SIZE) -u $(FS_DUMP_DIR) $(FS_DUMP_IMAGE)')
val = multi_com(r"recipe\.hooks*\.prebuild.*\.pattern")
val = val.replace("/usr/bin/env ", "")
val = re.sub(r'bash -c "(.+)"', lambda found: found.group(1), val)
val = re.sub(r"(#define .+0x)(`)", lambda found: '"\\' + found.group(1) + '"' + found.group(2), val, count=1)
out("PREBUILD=%s" % val)
out("PRELINK=%s" % multi_com(r"recipe\.hooks\.linking\.prelink.*\.pattern"))
out("MEM_FLASH=%s" % vars["recipe.size.regex"])
out("MEM_RAM=%s" % vars["recipe.size.regex.data"])
if is_set(flash_size):
    out("FLASH_INFO=%s" % first_set(vars["menu.FlashSize." + flash_size], vars["menu.eesz." + flash_size]))
if is_set(partition_scheme):
    out("PARTITION_INFO=%s" % vars["menu.PartitionScheme." + partition_scheme])
out("LWIP_INFO=%s" % first_set(vars["menu.LwIPVariant." + lwip_variant], vars["menu.ip." + lwip_variant]))
