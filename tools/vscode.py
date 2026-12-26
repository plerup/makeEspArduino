#!/usr/bin/env python3
#====================================================================================
# vscode.py
#
# Generates Visual Studio Code properties, task and debug config files
# based on the compile command line and then starts VS Code
#
# Usage: vscode.py [-n <name>] [-m <make command>] [-w <workspace dir>] [-d <dir>]
#                  [-i <include dirs>] [-p <workspace file>]
#                  [-g <gdb> -e <elf file> [-r <gdb port>]]
#                  <compile command...>
#
# This file is part of makeESPArduino
# License: LGPL 2.1
# General and full license information is available at:
#    https://github.com/plerup/makeEspArduino
#
# Copyright (c) 2020-2026 Peter Lerup. All rights reserved.
#
#====================================================================================

import getopt
import glob
import json
import os
import re
import subprocess
import sys


def file_to_string(file_name):
    try:
        with open(file_name, encoding="utf-8") as f:
            return f.read()
    except OSError:
        return ""


def read_json(file_name, default):
    text = file_to_string(file_name)
    return json.loads(text) if text.strip() else default


def write_json(file_name, data):
    with open(file_name, "w", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps(data, indent=3) + "\n")


def abs_path(path):
    return os.path.realpath(path).replace(os.sep, "/")


def find_dir_upwards(match):
    start = abs_path(".")
    home = abs_path(os.path.expanduser("~"))
    path = start
    while path != home and os.path.dirname(path) != path:
        test = path + "/" + match
        if os.path.exists(test):
            return test
        path = os.path.dirname(path)
    return start + "/" + match


def make_portable(text):
    # Use variables in paths when possible
    text = text.replace(workspace_dir, "${workspaceFolder}")
    home_var = "${env:USERPROFILE}" if sys.platform == "win32" else "${env:HOME}"
    return text.replace(abs_path(os.path.expanduser("~")), home_var)

#------------------------------------------------------------------------------

# Parameters
opt_list, args = getopt.getopt(sys.argv[1:], "n:m:w:d:i:p:g:e:r:")
opts = dict(opt_list)
name = opts.get("-n") or "Linux"
make_com = opts.get("-m") or "espmake"
workspace_dir = opts.get("-w") or ""
proj_file = opts.get("-p") or ""
cwd = opts.get("-d") or os.getcwd().replace(os.sep, "/")
comp_path = args.pop(0) if args else ""
if comp_path == "ccache" and args:
    comp_path = args.pop(0)

config_dir_name = ".vscode"
if not workspace_dir:
    workspace_dir = os.path.dirname(find_dir_upwards(config_dir_name))
if not proj_file:
    proj_file = (sorted(glob.glob(glob.escape(workspace_dir) + "/*.code-workspace")) + [""])[0]
config_dir = workspace_dir + "/" + config_dir_name
os.makedirs(config_dir, exist_ok=True)

# == C & C++ configuration
# Build this configuration from command line defines and includes
defines = []
includes = []
inc_prefix = ""
while args:
    arg = args.pop(0)
    # Response file, this is where the core defines and include directories are found
    if arg.startswith("@") and os.path.isfile(arg[1:]):
        args[0:0] = file_to_string(arg[1:]).split()
        continue
    if arg == "-D" and args:
        arg += args.pop(0)
    # Include directories may be specified relative to a common prefix
    if arg == "-iprefix":
        inc_prefix = args.pop(0) if args else ""
        continue
    if re.fullmatch(r"-iwithprefix(before)?", arg):
        # These are far too many to list, use one recursive wildcard for the whole tree
        if args:
            args.pop(0)
        if inc_prefix and os.path.isdir(inc_prefix):
            includes.append(inc_prefix + "**")
            inc_prefix = ""
        continue
    found = re.search(r"-D\s*(\S+)", arg)
    if found:
        # May be a quoted value, in a response file the quotes are escaped
        defines.append(re.sub(r'\\?"', '"', found.group(1)))
    found = re.search(r"-I\s*(\S+)", arg)
    if found and os.path.exists(found.group(1)):
        includes.append(abs_path(found.group(1)))
# Optional additional include directories
includes += (opts.get("-i") or "").split()

this_config = {
    "name": name,
    "includePath": [make_portable(inc) for inc in includes],
    "defines": [make_portable(define) for define in defines],
    "compilerPath": make_portable(comp_path),
    "cStandard": "gnu99",
    "cppStandard": "gnu++11",
}

# Insert or replace this configuration
prop_file_name = config_dir + "/c_cpp_properties.json"
props = read_json(prop_file_name, {"version": 4, "configurations": []})
configs = props.setdefault("configurations", [])
for index, config in enumerate(configs):
    if config.get("name") == name:
        configs[index] = this_config
        break
else:
    configs.append(this_config)
write_json(prop_file_name, props)

# == Add tasks with the current name
task_file_name = config_dir + "/tasks.json"
task_conf = read_json(task_file_name, {"version": "2.0.0", "tasks": []})
tasks = task_conf.setdefault("tasks", [])


def put_task(label, make_par, extra=None):
    this_task = {
        "label": label,
        "type": "shell",
        "command": (make_portable(make_com) + " " + make_par).strip(),
        "options": {"cwd": make_portable(cwd)},
        "problemMatcher": ["$gcc"],
        "group": "build",
    }
    this_task.update(extra or {})
    for index, task in enumerate(tasks):
        if task.get("label") == label:
            # A task with this name exists, make sure that possible default build setting is kept
            if "group" in this_task:
                this_task["group"] = task.get("group", this_task["group"])
            tasks[index] = this_task
            break
    else:
        tasks.append(this_task)


put_task(name, "")
put_task(name + " clean", "clean")
put_task(name + " flash", "flash")

# == Debugging via JTAG, when gdb and OpenOCD are defined for the chip
gdb = opts.get("-g") or ""
if gdb:
    gdb_port = opts.get("-r") or "3333"
    if os.path.isfile(gdb + ".exe"):
        gdb += ".exe"
    # A background task is run before each debug session. It builds, flashes
    # when the build has changed and starts OpenOCD, which ends with the session. The second matcher tells the editor when OpenOCD is ready
    # for the connection from gdb. A pattern is required in it, and it is only
    # valid with a file, a location and a message. Otherwise the editor waits
    # for the task forever.
    server_name = name + " debug"
    tasks[:] = [task for task in tasks if task.get("label") != name + " openocd"]
    put_task(server_name, "debug_server", {
        "isBackground": True,
        "problemMatcher": ["$gcc", {
            "owner": "openocd",
            "pattern": {"regexp": "^(\\S+):(\\d+): (Error: .*)$", "file": 1, "location": 2, "message": 3},
            "background": {
                "activeOnStart": True,
                "beginsPattern": "Open On-Chip Debugger",
                "endsPattern": "Listening on port \\d+ for gdb connections",
            },
        }],
    })
    # The debugger connects to OpenOCD by itself when the address is given, which
    # makes OpenOCD restart the program. It then runs the commands below and
    # continues the program. The stop at setup is taken as the entry point by the
    # debugger, and is only shown with stopAtEntry.
    setup = ["set remote hardware-watchpoint-limit 2"] if "xtensa" in os.path.basename(gdb) else []
    connected = ["maintenance flush register-cache", "thb setup"]
    this_launch = {
        "name": name,
        "type": "cppdbg",
        "request": "launch",
        "program": make_portable(opts.get("-e") or ""),
        "cwd": make_portable(cwd),
        "MIMode": "gdb",
        "miDebuggerPath": make_portable(gdb),
        "miDebuggerServerAddress": "localhost:" + gdb_port,
        "setupCommands": [{"text": command} for command in setup],
        "postRemoteConnectCommands": [{"text": command} for command in connected],
        "stopAtEntry": True,
        "externalConsole": False,
        "preLaunchTask": server_name,
    }
    launch_file_name = config_dir + "/launch.json"
    launch_conf = read_json(launch_file_name, {"version": "0.2.0", "configurations": []})
    launches = launch_conf.setdefault("configurations", [])
    for index, launch in enumerate(launches):
        if launch.get("name") == name:
            launches[index] = this_launch
            break
    else:
        launches.append(this_launch)
    write_json(launch_file_name, launch_conf)
    # The build and flash before a session takes time, no "Waiting for preLaunchTask" dialog
    settings_file_name = config_dir + "/settings.json"
    settings = read_json(settings_file_name, {})
    settings["debug.hideSlowPreLaunchWarning"] = True
    write_json(settings_file_name, settings)

write_json(task_file_name, task_conf)

# Launch Visual Studio Code
if not proj_file:
    proj_file = workspace_dir
print("Starting VS Code - %s ..." % proj_file)
sys.stdout.flush()
if os.environ.get("VSCODE_NO_START"):
    sys.exit(0)
# Remove all MAKE variables to avoid conflict when building inside VS Code
env = {key: val for key, val in os.environ.items() if not key.startswith("MAKE")}
subprocess.call('code "%s"' % proj_file, shell=True, env=env)
