#!/usr/bin/env python3
#====================================================================================
# install.py
#
# Installation script for makeEspArduino
# Normally started via the command "install" (Linux) or "install.cmd" (Windows)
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
import hashlib
import os
import re
import shutil
import stat
import subprocess
import sys
import time
import urllib.request
import zipfile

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
# Linux: commands which are installed when possible, the build works without them
OPTIONAL = {"ccache": "ccache"}
# Windows: commands which must be part of the Git installation
GIT_COMMANDS = ["sh", "sed", "awk", "find", "grep", "date", "cp", "rm", "mkdir", "touch"]
# Windows: make and ccache are downloaded, (directory name, url, sha256)
MAKE_NAME = "xpack-windows-build-tools-4.4.1-3"
MAKE_ZIP = ("https://github.com/xpack-dev-tools/windows-build-tools-xpack/releases/download/v4.4.1-3/"
            f"{MAKE_NAME}-win32-x64.zip",
            "113d4dfdbbc56dc9b865c9f75d38cd0da82f0d7094187e6f7a803fe6eef1d218")
CCACHE_NAME = "ccache-4.14.4-windows-x86_64"
CCACHE_ZIP = (f"https://github.com/ccache/ccache/releases/download/v4.14.4/{CCACHE_NAME}.zip",
              "e3084bd3660319dd27d561edb95e33a926b11ca1617985ea50ed8a2ec24fe80e")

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
    if WINDOWS:
        return input().strip() or default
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

def download(url, dst, sha256=None):
    curl = os.path.join(os.environ.get("SystemRoot", ""), "System32", "curl.exe")
    if WINDOWS and os.path.exists(curl):
        # Python only knows the root certificates which Windows has already fetched
        if subprocess.run([curl, "-fsSL", "--retry", "3", "--connect-timeout", "60", "-o", dst, url]).returncode:
            error(f"Failed to download {url}")
    else:
        try:
            with urllib.request.urlopen(url, timeout=60) as resp, open(dst, "wb") as f:
                shutil.copyfileobj(resp, f, 1 << 20)
        except OSError as e:
            error(f"Failed to download {url}: {e}")
    if sha256:
        with open(dst, "rb") as f:
            if hashlib.sha256(f.read()).hexdigest() != sha256:
                error(f"Wrong checksum for {url}")

#--------------------------------------------------------------------

def install_tools_windows():
    # Only make is used of the build tools, the archive also contains a limited shell
    for name, zip_inf, exe in ((MAKE_NAME, MAKE_ZIP, "bin/make.exe"), (CCACHE_NAME, CCACHE_ZIP, "ccache.exe")):
        if os.path.exists(os.path.join(install_root, name, exe)):
            continue
        info("  " + exe.split("/")[-1][:-4])
        zip_name = os.path.join(install_root, "download.zip")
        download(zip_inf[0], zip_name, zip_inf[1])
        with zipfile.ZipFile(zip_name) as z:
            z.extractall(install_root, [item for item in z.namelist() if item.endswith("/" + exe)])
        os.remove(zip_name)

#--------------------------------------------------------------------

def mk_path(path):
    return path.replace("\\", "/")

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
    optional = [package for command, package in OPTIONAL.items() if not shutil.which(command)]
    if shutil.which("apt-get"):
        missing += optional
    elif optional:
        info(f"  Note: install {' '.join(optional)} for faster builds")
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

def check_tools_windows():
    # Returns the directory with the Unix commands
    advice = "Install Git for Windows from https://git-scm.com or with: winget install Git.Git"
    if not shutil.which("git"):
        error(f"git was not found. {advice}")
    # <git>/mingw64/libexec/git-core
    git_root = os.path.abspath(os.path.join(run("git", "--exec-path").strip(), "..", "..", ".."))
    unix_dir = os.path.join(git_root, "usr", "bin")
    missing = [command for command in GIT_COMMANDS if not os.path.exists(os.path.join(unix_dir, command + ".exe"))]
    if missing:
        error(f"{', '.join(missing)} not found in {unix_dir}. {advice}")
    return unix_dir

#--------------------------------------------------------------------

def usable_path(path):
    # make can't handle spaces in paths and the Windows versions of the tools not all other characters
    return not re.search(r"[^A-Za-z0-9_:/\\.~+-]" if WINDOWS else r"\s", path)

#--------------------------------------------------------------------

def create_commands_windows(chips, unix_dir):
    mk_file = mk_path(os.path.join(src_dir, MK_NAME))
    # The git command is in another directory than the Unix commands
    git_dir = os.path.abspath(os.path.join(unix_dir, "..", "..", "cmd"))
    path = ";".join((os.path.join(install_root, MAKE_NAME, "bin"), os.path.join(install_root, CCACHE_NAME),
                     unix_dir, "%PATH%", git_dir))
    # The failing goto ends the batch file but not the line. Without it, cmd asks
    # "Terminate batch job (Y/N)?" when ctrl-C is used in the started program
    no_batch = "goto #_undefined_# 2>nul || "
    for chip in chips:
        chip_par = "" if chip == "esp8266" else f" CHIP={chip}"
        esp_root = mk_path(os.path.join(install_root, chip))
        # The path must only be changed for make, the escaped characters are for the inner cmd
        text = f'{no_batch}cmd /d /s /c "set "PATH={path}^"^&^& make -f {mk_file} ESP_ROOT={esp_root}{chip_par} %*"'
        # cmd reads the files with the OEM code page
        with open(os.path.join(bin_dir, CORES[chip][1] + ".cmd"), "w", newline="\r\n", encoding="oem") as f:
            f.write(f"@echo off\n{text}\n")

#--------------------------------------------------------------------

def add_to_path_windows(path):
    # Add to the path of the user, takes effect in new command windows
    import ctypes
    import winreg
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment", 0, winreg.KEY_READ | winreg.KEY_WRITE) as key:
        try:
            value, value_type = winreg.QueryValueEx(key, "Path")
        except FileNotFoundError:
            value, value_type = "", winreg.REG_EXPAND_SZ
        if path.lower() in [item.lower() for item in value.split(";")]:
            return
        winreg.SetValueEx(key, "Path", 0, value_type, ";".join(filter(None, (value.rstrip(";"), path))))
    HWND_BROADCAST, WM_SETTINGCHANGE, SMTO_ABORTIFHUNG = 0xFFFF, 0x1A, 2
    ctypes.windll.user32.SendMessageTimeoutW(HWND_BROADCAST, WM_SETTINGCHANGE, 0, "Environment", SMTO_ABORTIFHUNG, 1000, None)
    info(f"  {path} has been added to your PATH")

#--------------------------------------------------------------------

def create_commands_linux(chips):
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

info(f"==== Installing required tools for {ENV_NAME} ====")
home_dir = os.path.expanduser("~")
install_root = os.path.join(home_dir, "." + ENV_NAME)
if WINDOWS and not usable_path(install_root):
    # E.g. a user name with spaces
    install_root = os.path.join(os.environ.get("SystemDrive", "C:") + "\\", ENV_NAME + "_inst")
install_root = args.root or prompt("Installation root directory", install_root)
install_root = os.path.abspath(os.path.expanduser(install_root))
if not usable_path(install_root):
    error(f"The installation path contains spaces or special characters: {install_root}. Use --root to select another one")
src_dir = THIS_DIR
if not usable_path(src_dir):
    error(f"The path of {ENV_NAME} contains spaces or special characters: {src_dir}. Move it to another directory")
bin_dir = os.path.join(install_root, "bin") if WINDOWS else os.path.join(home_dir, ".local", "bin")
if args.bin_dir:
    bin_dir = os.path.abspath(os.path.expanduser(args.bin_dir))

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
unix_dir = check_tools_windows() if WINDOWS else check_tools_linux()
os.makedirs(install_root, exist_ok=True)
if WINDOWS:
    install_tools_windows()

info("Installing Python requirements...")
py_env_dir = os.path.join(install_root, "python_env")
py_bin_dir = os.path.join(py_env_dir, "Scripts" if WINDOWS else "bin")
py_exe = os.path.join(py_bin_dir, "python.exe" if WINDOWS else "python3")
run(sys.executable, "-m", "venv", py_env_dir)
run(py_exe, "-m", "pip", "-qq", "install", *PY_MODULES)

info(f"Downloading from GitHub into {install_root} ...")
for chip in chips:
    versions[chip] = install_core(chip, versions[chip])

info(f"Creating command line commands ({bin_dir})")
bin_present = os.path.isdir(bin_dir)
os.makedirs(bin_dir, exist_ok=True)
if WINDOWS:
    create_commands_windows(chips, unix_dir)
    os.makedirs(os.path.join(install_root, "tmp"), exist_ok=True)
else:
    create_commands_linux(chips)
settings = [f"# {ENV_NAME} setup information, generated by the install script",
            f"INSTALL_ROOT = {mk_path(install_root)}",
            f"INSTALL_DEFAULT ?= {1 if use_default else 0}",
            # Not used if the installation has been removed
            f"PYTHON ?= $(if $(wildcard {mk_path(py_exe)}),{mk_path(py_exe)},{'python' if WINDOWS else 'python3'})"]
with open(os.path.join(src_dir, "setup.mk"), "w", newline="\n") as f:
    f.write("\n".join(settings) + "\n")

info("\n==== Installation completed ====")
used_time = int(time.time() - start_time)
info(f"Used time: {used_time // 60:02d}:{used_time % 60:02d}")
for chip in chips:
    info(f"  {chip + ':':9} {versions[chip]}, command: {CORES[chip][1]}")
info(f"Test with: {CORES[chips[0]][1]} DEMO=1")
in_path = os.path.normcase(bin_dir) in [os.path.normcase(item) for item in os.environ["PATH"].split(os.pathsep)]
if WINDOWS and not args.bin_dir:
    add_to_path_windows(bin_dir)
if not in_path:
    if WINDOWS and not args.bin_dir:
        info("Open a new command window to enable the commands")
    elif not WINDOWS and not bin_present and not args.bin_dir:
        info('Run "source ~/.profile" or log in again to enable the commands in this command window')
    else:
        info(f"Note: {bin_dir} is not in PATH")
