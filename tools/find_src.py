#!/usr/bin/env python3
#====================================================================================
# find_src.py
#
# Search for source files and required header file directories
#
# Usage: find_src.py <exclude dirs> <exclude include dirs> <sketch> <libraries...>
#
# The environment variable CORE_INC_DIRS holds the directories of the core
#
# This file is part of makeESPArduino
# License: LGPL 2.1
# General and full license information is available at:
#    https://github.com/plerup/makeEspArduino
#
# Copyright (c) 2016-2026 Peter Lerup. All rights reserved.
#
#====================================================================================

import glob
import os
import re
import sys

A = re.ASCII
INCLUDE = re.compile(r'\s*#include\s*[<"]([^>"]+)', A)

src_files = {}
inc_dirs = set()
user_libs = {}
search_dirs = []
src_dirs = set()
checked_files = set()
# Core directories, searched by the compiler before all library directories
core_dirs = [d for d in os.environ.get("CORE_INC_DIRS", "").split() if os.path.isdir(d)]


def uniq(items):
    return list(dict.fromkeys(items))


def dirname(path):
    return os.path.dirname(path) or "."


def portable(path):
    # Paths are always written with forward slashes
    return path.replace(os.sep, "/")


def expand(pattern):
    # File names in a fixed order, independent of the file system
    return sorted((portable(name) for name in glob.glob(pattern)), key=lambda name: (name.lower(), name))


def excluded(pattern, path):
    return bool(pattern) and re.search(pattern, path) is not None

#------------------------------------------------------------------------------

def find_inc(file_name):
    # Recursively find include statements
    try:
        f = open(file_name, encoding="utf-8", errors="surrogateescape", newline="\n")
    except OSError:
        return
    file_dir = dirname(file_name)
    inc_dirs.add(file_dir)
    with f:
        for line in f:
            found = INCLUDE.match(line)
            if not found:
                continue
            match = found.group(1)
            if match in checked_files:
                continue
            checked_files.add(match)
            # Headers provided by the core are found there by the compiler.
            # Don't let a file with the same name in some unrelated library directory
            # pull in that directory and all its source files. A header located beside
            # the including file still takes precedence, just like in the compiler.
            if not os.path.isfile(file_dir + "/" + match) and \
               any(os.path.isfile(d + "/" + match) for d in core_dirs):
                continue
            for search_dir in search_dirs:
                inc_file = portable(os.path.realpath(search_dir + "/" + match))
                if not os.path.isfile(inc_file):
                    continue
                find_inc(inc_file)
                src_dir = dirname(inc_file)
                if src_dir not in src_dirs:
                    # Add all source files in this directory
                    # Can not only search for file with same name as sometimes
                    # the actual implementation of the header has another name
                    for ext in ("cpp", "c", "S"):
                        for src in expand(glob.escape(src_dir) + "/*." + ext):
                            if excluded(exclude_match, src):
                                continue
                            src_files[src] = True
                            find_inc(src)
                break

#------------------------------------------------------------------------------

def handle_duplicate(src, dst):
    # Handle possible duplicates by adding rules to use
    # copies of these files instead but with a unique prefix.
    # This is to avoid object file name clash
    sys.stderr.write("* Duplicate:\n    %s\n  copied to:\n    %s\n" % (src, dst))
    sys.stdout.write("%s: \n\tcp %s %s\n\n" % (dst, src, dst))
    del src_files[src]
    src_files[dst] = True

#------------------------------------------------------------------------------

if len(sys.argv) < 4:
    sys.exit("Usage: find_src.py <exclude dirs> <exclude include dirs> <sketch> <libraries...>")
sys.setrecursionlimit(10000)
sys.stdout.reconfigure(encoding="utf-8", errors="surrogateescape", newline="\n")

exclude_match = sys.argv[1]
exclude_match += ("|" if exclude_match else "") + "/LittleFS/lib/"  # Fix for now with LittleFS duplicate
exclude_match += "|/.git/"  # Avoid finding files in git directory

exclude_inc_match = sys.argv[2]
exclude_inc_match += ("|" if exclude_inc_match else "") + "/FastLED/src/"  # Known problem

# Parameters are within quotes to delay possible wildcard file name expansions
libs = portable(" ".join(sys.argv[3:])).split()

found = re.match(r"(.+)/examples/", libs[0]) if libs else None
if found:
    # The sketch is an example, add the corresponding src directory to the library list if it exists
    example_src = found.group(1) + "/src"
    if os.path.isdir(example_src):
        libs.append(example_src)

# First find possible explicit library source or archive files from the specified list
for i, path in enumerate(libs):
    if os.path.isdir(path):
        continue
    # File specification
    wildcard = "*" in path
    if not os.path.exists(path) and not wildcard:
        sys.stderr.write("* Warning: Ignoring non existing file specification %s\n" % path)
        continue
    libs[i] = dirname(path)
    # Mark as known source directory, except for sketch directory
    if i:
        src_dirs.add(libs[i])
    if re.search(r"\.(a|lib)$", path):
        # Library file
        user_libs[path] = True
    elif wildcard:
        # Wildcard source files
        for src in expand(path):
            src_files[src] = True
    else:
        # Single source file
        src_files[path] = True
libs = uniq(libs)

# Expand all sub directories of the specified library directories
# Keep the original order
# These directories will be included in the search for used header files
for lib in libs:
    for path, dirs, files in os.walk(lib):
        path = portable(path)
        if len(path) > 1 and path.endswith("/"):
            path = path[:-1]
        if not excluded(exclude_match, path):
            search_dirs.append(path)
search_dirs = uniq(search_dirs)

# Search for used header files in all the specified source files
for src in list(src_files):
    find_inc(src)

# Check for duplicates
name_cnt = {}
name_path = {}
for src in sorted(src_files):
    name = os.path.basename(src)
    name_cnt[name] = name_cnt.get(name, 0) + 1
    if name_cnt[name] > 1:
        if name_cnt[name] == 2:
            handle_duplicate(name_path[name], "$(BUILD_DIR)/1_" + name)
        handle_duplicate(src, "$(BUILD_DIR)/%d_%s" % (name_cnt[name], name))
    else:
        name_path[name] = src

# Print the result as makefile variable definitions
# Keep order
used_dirs = [d for d in search_dirs if d in inc_dirs and not excluded(exclude_inc_match, d)]
print("USER_INC_DIRS = " + "".join(d + " " for d in used_dirs))
print("USER_SRC = " + " ".join(sorted(src_files)))
print("USER_LIBS = " + " ".join(user_libs))
