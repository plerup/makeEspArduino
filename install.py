#!/usr/bin/env python3
#====================================================================================
# install.py
#
# Installation script for makeEspArduino
# Normally started via the command "install"
#
# Installs the ESP8266 and/or ESP32 Arduino cores as git checkouts together with
# their compilers and tools, and a Python environment for the helper tools.
# Everything is placed in an installation directory of its own.
#
# This file is part of makeESPArduino
# License: LGPL 2.1
# General and full license information is available at:
#    https://github.com/plerup/makeEspArduino
#
# Copyright (c) 2026 Peter Lerup. All rights reserved.
#
#====================================================================================

import argparse
import os
import re
import shutil
import stat
import subprocess
import sys
import time

WINDOWS = sys.platform == "win32"

ENV_NAME = "makeEspArduino"
MK_NAME = ENV_NAME + ".mk"
THIS_DIR = os.path.dirname(os.path.realpath(__file__))

# The cores which can be installed: git repository and the name of the command
CORES = {
    "esp8266": ("esp8266/Arduino", "espmake"),
    "esp32": ("espressif/arduino-esp32", "espmake32"),
}
PY_MODULES = ["pyserial", "requests"]

# Linux: required commands and the corresponding apt packages
REQUIRED = {"git": "git", "make": "make"}

#--------------------------------------------------------------------

def error(mess):
    sys.exit(f"* Error: {mess}")

#--------------------------------------------------------------------

def info(mess):
    print(mess, flush=True)

#--------------------------------------------------------------------

def prompt(mess, default):
    if args.use_defaults:
        return default
    print(f"{mess} [{default}]: ", end="", flush=True)
    try:
        # The standard input is not available when the script has been piped to the shell
        with open("/dev/tty") as tty:
            resp = tty.readline()
    except OSError:
        resp = sys.stdin.readline()
    return resp.strip() or default

#--------------------------------------------------------------------

def is_yes(text):
    return str(text).strip().lower() in ("y", "yes", "1", "true")

#--------------------------------------------------------------------

def run(*command, **kwargs):
    # Run command without any output unless error occurs
    res = subprocess.run(command, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                         universal_newlines=True, errors="replace", **kwargs)
    if res.returncode:
        print(f"** Command failed! {' '.join(command)} **\n{res.stdout}")
        sys.exit(1)
    return res.stdout

#--------------------------------------------------------------------

def remove_dir(path):
    def retry(func, name, _):
        # Files in git repos are read only, which prevents removal on some systems
        os.chmod(name, stat.S_IWRITE)
        func(name)
    if os.path.islink(path):
        os.unlink(path)
    elif os.path.exists(path):
        shutil.rmtree(path, onerror=retry)

#--------------------------------------------------------------------

def git_version(path):
    res = subprocess.run(["git", "-c", "safe.directory=*", "-C", path, "describe", "--tags", "--always", "--dirty"],
                         stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, universal_newlines=True)
    return res.stdout.strip() or "Unknown"

#--------------------------------------------------------------------

def latest_release(repo):
    # The highest version tag of the form x.y.z, i.e. no release candidates
    tags = run("git", "ls-remote", "--tags", "--refs", f"https://github.com/{repo}.git")
    versions = [tuple(int(n) for n in found.groups())
                for found in re.finditer(r"refs/tags/v?(\d+)\.(\d+)\.(\d+)$", tags, re.M)]
    if not versions:
        error(f"No release found for {repo}")
    return ".".join(str(n) for n in max(versions))

#--------------------------------------------------------------------

def install_core(chip, version):
    repo = CORES[chip][0]
    dst = os.path.join(install_root, chip)
    if version == "latest":
        version = latest_release(repo)
    if os.path.isdir(os.path.join(dst, "cores", chip)) and git_version(dst) == version and \
       os.path.exists(os.path.join(dst, "tools", ".installed")):
        info(f"  {chip} {version} is already installed")
        return version
    info(f"  {repo} ({version})")
    remove_dir(dst)
    # Shallow clone of the specific version
    run("git", "-c", "core.longpaths=true", "clone", "-q", "--depth", "1", "--branch", version,
        "--recurse-submodules", "--shallow-submodules", f"https://github.com/{repo}.git", dst)
    info(f"  Compiler and tools for {chip}, this can take some time...")
    # The output is only shown when the command fails
    run(py_exe, "get.py", cwd=os.path.join(dst, "tools"))
    # An interrupted installation would otherwise be taken as complete
    with open(os.path.join(dst, "tools", ".installed"), "w") as f:
        f.write(version + "\n")
    return version

#--------------------------------------------------------------------

def check_tools_linux():
    sudo = [] if os.geteuid() == 0 else ["sudo"]
    missing = [package for command, package in REQUIRED.items() if not shutil.which(command)]
    if missing:
        if not shutil.which("apt-get"):
            error(f"These commands must be installed first: {' '.join(missing)}")
        info(f"  Installing: {' '.join(missing)}")
        if sudo:
            info("  Admin rights are required for this")
        subprocess.run([*sudo, "apt-get", "-qq", "update"])
        if subprocess.run([*sudo, "env", "DEBIAN_FRONTEND=noninteractive", "apt-get", "-qq", "install", "-y", *missing]).returncode:
            error("Failed to install the required commands")
    if shutil.which("id") and "dialout" not in run("id", "-nG").split() and os.path.exists("/dev"):
        info("  Note: the user is not a member of the group dialout, which normally is required for")
        info("        access to the serial ports. Add it with: sudo usermod -a -G dialout $USER")

#--------------------------------------------------------------------

def usable_path(path):
    # make can't handle spaces in paths
    return not re.search(r"\s", path)

#--------------------------------------------------------------------

def create_commands(chips):
    for chip in chips:
        name = CORES[chip][1]
        dst = os.path.join(bin_dir, name)
        if os.path.lexists(dst):
            os.remove(dst)
        chip_par = "" if chip == "esp8266" else f" CHIP={chip}"
        with open(dst, "w", newline="\n") as f:
            f.write("#!/bin/sh\n"
                    f"# Generated by the install script of {ENV_NAME}\n"
                    f'exec make -f "{os.path.join(src_dir, MK_NAME)}" ESP_ROOT="{os.path.join(install_root, chip)}"{chip_par} "$@"\n')
        os.chmod(dst, 0o755)
        other = shutil.which(name)
        if other and os.path.realpath(other) != os.path.realpath(dst):
            info(f"  Note: another {name} command, {other}, comes first in PATH")

#--------------------------------------------------------------------

parser = argparse.ArgumentParser(prog="install", description=f"Installation of {ENV_NAME}")
parser.add_argument("--use_defaults", action="store_true", help="No prompts, default values are used")
parser.add_argument("--root", help="Installation root directory")
parser.add_argument("--bin_dir", help="Directory for the command shortcuts")
parser.add_argument("--chips", help="The cores to install: esp8266, esp32 or both")
parser.add_argument("--esp8266", metavar="VERSION", help="Tag or branch of the ESP8266 Arduino repo, or latest")
parser.add_argument("--esp32", metavar="VERSION", help="Tag or branch of the ESP32 Arduino repo, or latest")
parser.add_argument("--default", choices=["yes", "no"],
                    help="Use the installed cores when ESP_ROOT is not specified")
args = parser.parse_args()

if WINDOWS:
    error("Installation on Windows is not supported yet")

info(f"==== Installing required tools for {ENV_NAME} ====")
home_dir = os.path.expanduser("~")
install_root = args.root or prompt("Installation root directory", os.path.join(home_dir, "." + ENV_NAME))
install_root = os.path.abspath(os.path.expanduser(install_root))
if not usable_path(install_root):
    error(f"The installation path contains spaces: {install_root}. Use --root to select another one")
src_dir = THIS_DIR
if not usable_path(src_dir):
    error(f"The path of {ENV_NAME} contains spaces: {src_dir}. Move it to another directory")
bin_dir = os.path.abspath(os.path.expanduser(args.bin_dir or os.path.join(home_dir, ".local", "bin")))

chips = (args.chips or prompt("ESP chips to install, esp8266, esp32 or both", "both")).lower()
chips = list(CORES) if chips == "both" else re.split(r"[,\s]+", chips.strip())
unknown = [chip for chip in chips if chip not in CORES]
if unknown or not chips:
    error(f"Unknown chip: {' '.join(unknown)}. Use esp8266, esp32 or both")
versions = {}
for chip in chips:
    versions[chip] = getattr(args, chip) or prompt(f"{chip} Arduino version, tag, branch or latest", "latest")
use_default = is_yes(args.default or prompt(
    "Use these cores when ESP_ROOT is not specified, instead of an Arduino package installation", "yes"))

start_time = time.time()
info("Checking required system tools...")
check_tools_linux()
os.makedirs(install_root, exist_ok=True)

info("Installing Python requirements...")
py_env_dir = os.path.join(install_root, "python_env")
py_bin_dir = os.path.join(py_env_dir, "bin")
py_exe = os.path.join(py_bin_dir, "python3")
run(sys.executable, "-m", "venv", py_env_dir)
run(py_exe, "-m", "pip", "-qq", "install", *PY_MODULES)

info(f"Downloading from GitHub into {install_root} ...")
for chip in chips:
    versions[chip] = install_core(chip, versions[chip])

info(f"Creating command line commands ({bin_dir})")
bin_present = os.path.isdir(bin_dir)
os.makedirs(bin_dir, exist_ok=True)
create_commands(chips)
settings = [f"# {ENV_NAME} setup information, generated by the install script",
            f"INSTALL_ROOT = {install_root}",
            f"INSTALL_DEFAULT ?= {1 if use_default else 0}",
            f"PYTHON ?= $(if $(wildcard {py_exe}),{py_exe},python3)"]
with open(os.path.join(src_dir, "setup.mk"), "w", newline="\n") as f:
    f.write("\n".join(settings) + "\n")

info("\n==== Installation completed ====")
used_time = int(time.time() - start_time)
info(f"Used time: {used_time // 60:02d}:{used_time % 60:02d}")
for chip in chips:
    info(f"  {chip + ':':9} {versions[chip]}, command: {CORES[chip][1]}")
info(f"Test with: {CORES[chips[0]][1]} DEMO=1")
in_path = os.path.normcase(bin_dir) in [os.path.normcase(item) for item in os.environ["PATH"].split(os.pathsep)]
if not in_path:
    if not bin_present and not args.bin_dir:
        info('Run "source ~/.profile" or log in again to enable the commands in this command window')
    else:
        info(f"Note: {bin_dir} is not in PATH")
