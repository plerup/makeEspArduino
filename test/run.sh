#!/usr/bin/env bash
#====================================================================================
# run.sh
#
# Tests for makeEspArduino
#
# Usage: test/run.sh [scripts] [build]
#
#   scripts  Tests of the helper scripts using small fixture files.
#            Fast, requires only Python.
#   build    Builds the demo sketch for all available ESP Arduino installations
#            and runs the make targets which don't require a connected board.
#
# Both are run when no parameter is given.
#
# The build tests use the Arduino package installations of esp8266 and esp32 when
# arduino-cli and the corresponding platform are available. Git checkouts are
# tested when specified via these environment variables (several directories
# can be given, separated by spaces):
#
#   ESP8266_ROOT   Git checkout(s) of the ESP8266 Arduino core
#   ESP32_ROOT     Git checkout(s) of the ESP32 Arduino core
#
# Other environment variables:
#
#   TEST_ROOT      Directory for build output. Default is a new temporary
#                  directory, removed afterwards if all tests passed.
#
# This file is part of makeESPArduino
# License: LGPL 2.1
# General and full license information is available at:
#    https://github.com/plerup/makeEspArduino
#
# Copyright (c) 2026 Peter Lerup. All rights reserved.
#
#====================================================================================

set -u

# On Windows (Git for Windows): all paths are in Windows format, stop the shell from converting arguments
export MSYS_NO_PATHCONV=1 MSYS2_ARG_CONV_EXCL="*"

# pwd -W gives the Windows form of the path (C:/...) in the shell of Git for Windows
TEST_DIR=$(cd "$(dirname "$0")" && { pwd -W 2>/dev/null || pwd; })
ROOT_DIR=$(dirname "$TEST_DIR")
TOOLS=$ROOT_DIR/tools
# The command python3 is on Windows normally only a link to the Microsoft Store
if [ -z "${PYTHON:-}" ]; then
  if python3 -c "" >/dev/null 2>&1; then PYTHON=python3; else PYTHON=python; fi
fi
MAKEFILE=$ROOT_DIR/makeEspArduino.mk
FIX=$TEST_DIR/fixtures

if [ -n "${TEST_ROOT:-}" ]; then
  mkdir -p "$TEST_ROOT" || exit 1
  KEEP_ROOT=1
else
  TEST_ROOT=$(mktemp -d "${TMPDIR:-/tmp}/mkESP_test.XXXXXX") || exit 1
  TEST_ROOT=$(cd "$TEST_ROOT" && { pwd -W 2>/dev/null || pwd; })
  KEEP_ROOT=
fi
OUT=$TEST_ROOT/out.txt

# Used for detecting a hanging script, not available by default on all systems
TIMEOUT=
for cmd in timeout gtimeout; do
  if command -v $cmd >/dev/null 2>&1; then
    TIMEOUT="$cmd 30"
    break
  fi
done

PASSED=0
FAILED=0
FAILED_NAMES=()

#------------------------------------------------------------------------------

pass() {
  PASSED=$((PASSED+1))
  echo "  ok    $1"
}

fail() {
  FAILED=$((FAILED+1))
  FAILED_NAMES+=("$GROUP: $1")
  echo "  FAIL  $1"
  if [ -s "$OUT" ]; then
    tail -n 15 "$OUT" | cut -c1-300 | sed 's/^/        | /'
  fi
}

group() {
  GROUP=$1
  echo
  echo "== $1"
}

# run <command...>            Run a command, output and exit code are saved
run() {
  "$@" >"$OUT" 2>&1 </dev/null
  STATUS=$?
}

# Checks of the latest run, the first parameter is always the test name
exit_ok()   { if [ "$STATUS" -eq 0 ]; then pass "$1"; else fail "$1 (exit code $STATUS)"; fi; }
exit_fail() { if [ "$STATUS" -ne 0 ]; then pass "$1"; else fail "$1 (expected a failure)"; fi; }
has()       { if grep -Eq -- "$2" "$OUT"; then pass "$1"; else fail "$1 (missing: $2)"; fi; }
has_not()   { if grep -Eq -- "$2" "$OUT"; then fail "$1 (unexpected: $2)"; else pass "$1"; fi; }
is_file()   { if [ -s "$2" ]; then pass "$1"; else : >"$OUT"; fail "$1 (missing file: $2)"; fi; }

#====================================================================================
# Helper script tests
#====================================================================================

parse() {
  # parse <board> <flash def> <lwip variant> [files...]
  local board=$1 flash=$2 lwip=$3
  shift 3
  [ $# -eq 0 ] && set -- "$FIX/core/boards.txt" "$FIX/core/platform.txt"
  run env -u ARDUINO_CLI_PROPERTIES $TIMEOUT $PYTHON "$TOOLS/parse_arduino.py" "$FIX/core" "$board" "$flash" "" "${PARSE_OS:-linux}" "$lwip" "$@"
}

script_tests() {
  group "parse_arduino.py"
  parse tboard "" ""
  exit_ok   "literal braces in a property value don't cause a hang"
  has       "first menu option is the default"          '^C_COM=.* -DFLASH=1M -DLWIP=lm '
  has       "menu option overrides base board property" '^F_CPU \?= 160000000L$'
  has       "property is replaced by make variable"     '^C_COM=.* -DF_CPU=\$\(F_CPU\) '
  has       "tool local properties are resolved"        '^UPLOAD_COM\?="[^"]*/core/tools/esptool" --port "\$\(UPLOAD_PORT\)" write "\$\(BUILD_DIR\)/\$\(MAIN_NAME\)\.bin"$'
  has       "compiler path is available"                '^CC_FILE = .*/core/bin/test-gcc$'
  has       "esptool path is available"                 '^ESPTOOL_FILE = .*/core/tools/esptool$'
  has       "board properties are used"                 '^MCU = testmcu$'
  has       "extra flags are appended"                  '^C_COM=.* -DEXTRA \$\(BUILD_EXTRA_FLAGS\) '
  has_not   "no unexpanded property is left"            '^[A-Z_]+ *\??=.*\{[a-z_.]+\}'
  has       "optimization has a debug variant"          '^COMP_OPT_FLAGS \?= \$\(if \$\(filter 1,\$\(DEBUG_BUILD\)\),-Og,-Os\)$'
  has       "optimization flags are a make variable"    '^CPP_COM=.* \$\(COMP_OPT_FLAGS\) '
  has       "gdb is found via a nested property"        '^GDB_FILE \?= .*/core/gdb/bin/test-elf-gdb$'
  has       "openocd is available"                      '^OPENOCD_FILE \?= .*/core/openocd/bin/openocd$'
  has       "openocd script of the chip is selected"    '^OPENOCD_CFG \?= board/test-builtin\.cfg$'

  parse tboard 4M hb
  exit_ok   "explicit flash and lwip selection"
  has       "selected flash option is used"             '^C_COM=.* -DFLASH=4M -DLWIP=hb '
  has       "flash option name is shown"                '^FLASH_INFO=4MB$'
  has       "lwip option name is shown"                 '^LWIP_INFO=Higher Bandwidth$'

  parse tboard nosuch nosuch
  has       "unknown options fall back to the default"  '^C_COM=.* -DFLASH=1M -DLWIP=lm '

  parse nosuchboard "" ""
  exit_fail "unknown board is rejected"
  has       "unknown board is reported"                 'Unknown board nosuchboard'

  parse tboard "" "" "$FIX/core/boards.txt" "$FIX/core/platform.txt" "$FIX/core/recursive.txt"
  exit_fail "self referring property is rejected"
  has       "self referring property is reported"       'Recursive property definition: loop\.prop'

  PARSE_OS=windows parse tboard "" ""
  exit_ok   "variants for Windows"
  has       "the variant of a tool is used"             '^ESPTOOL_FILE = .*/core/tools/esptool\.exe$'
  has       "paths get forward slashes"                 '/core/bin/sub/test-size\.exe'
  has       "the general variant of a hook is used"     'echo general hook'
  has_not   "the cmd variant of a hook is not used"     'cmd /c'
  parse tboard "" ""
  has       "the general variants are used on Linux"    '^ESPTOOL_FILE = .*/core/tools/esptool$'

  #----------------------------------------------------------------------------
  group "board_op.py"
  local op="$PYTHON $TOOLS/board_op.py $FIX/core/boards.txt"
  run $op tboard check;        has     "existing board is accepted"          '^1$'
  run $op board check;         has_not "partial board name is rejected"      '.'
  run $op tboar check;         has_not "truncated board name is rejected"    '.'
  run $op tboard first_flash;  has     "first flash layout of the board"     '^1M$'
  run $op tboard first_lwip;   has     "first lwip variant of the board"     '^lm$'
  run $op tboard list_flash;   has     "flash layouts are listed"            '^4M +4MB$'
  has_not                              "layouts of other boards are not listed" '^8M'
  run $op tboard list_lwip;    has     "lwip variants are listed"            '^hb +Higher Bandwidth$'
  run $op tboard list_names;   has     "boards are listed"                   '^x_tboard +Other Test Board$'

  #----------------------------------------------------------------------------
  group "find_src.py"
  local src=$FIX/src
  find_src() {
    # find_src <core dirs> <exclude>
    run env CORE_INC_DIRS="$1" $PYTHON "$TOOLS/find_src.py" "$2" "" "$src/sketch/sketch.ino" "" "" "$src/libs" ""
  }
  find_src "$src/core" ""
  exit_ok   "source search"
  has       "sketch is included"                        '^USER_SRC = .*/sketch/sketch\.ino'
  has       "library source is found via its header"    '^USER_SRC = .*/libs/mylib/mylib\.cpp'
  has       "library directory is an include directory" '^USER_INC_DIRS = .*/libs/mylib '
  has_not   "stub of a core header is not used"         '^USER_(SRC|INC_DIRS) = .*/stubs/'
  has       "duplicate file names get unique copies"    '^USER_SRC = \$\(BUILD_DIR\)/1_util\.cpp \$\(BUILD_DIR\)/2_util\.cpp '
  has       "copy rule for duplicate file"              '^	cp .*/libs/dupb/util\.cpp \$\(BUILD_DIR\)/[12]_util\.cpp$'
  has_not   "original duplicates are not compiled"      '^USER_SRC = .*/libs/dup[ab]/util\.cpp'
  has       "library is included without exclude"       '^USER_SRC = .*/libs/excluded/ex\.cpp'

  find_src "$src/core" "/excluded/"
  has_not   "excluded directory is not used"            '^USER_(SRC|INC_DIRS) = .*/excluded/'

  # Verifies that the fixture really has the problem which the core check solves
  find_src "" ""
  has       "stub is found when the core is unknown"    '^USER_SRC = .*/stubs/tests/Print\.cpp'

  #----------------------------------------------------------------------------
  group "documentation"
  local var missing=
  for var in $(grep -oE '^ *[A-Z][A-Z0-9_]+ \?=' "$MAKEFILE" | tr -d ' ?=' | sort -u); do
    grep -Eq "(^|[^A-Z0-9_])$var([^A-Z0-9_]|\$)" "$ROOT_DIR/README.md" || missing="$missing $var"
  done
  echo "Variables missing in README.md:$missing" >"$OUT"
  if [ -z "$missing" ]; then
    pass "all user variables are described in README.md"
  else
    fail "all user variables are described in README.md"
  fi

  #----------------------------------------------------------------------------
  group "find_port.py"
  run $PYTHON - "$TOOLS" <<'PYEOF'
import sys
sys.path.insert(0, sys.argv[1])
import find_port
cases = {
    "ESP8266EX": "esp8266", "ESP8285": "esp8266",
    "ESP32-D0WDQ6": "esp32", "ESP32-PICO-D4": "esp32", "ESP32-U4WDH": "esp32",
    "ESP32-S2": "esp32s2", "ESP32-S3": "esp32s3", "ESP32-C3": "esp32c3",
    "ESP32-C6": "esp32c6", "ESP32-C61": "esp32c61", "ESP32-H2": "esp32h2",
    "ESP32-P4": "esp32p4",
}
bad = ["%s -> %s, expected %s" % (c, find_port.chip_to_mcu(c), m)
       for c, m in cases.items() if find_port.chip_to_mcu(c) != m]
print("\n".join(bad))
sys.exit(1 if bad else 0)
PYEOF
  exit_ok   "chip names are converted to mcu names"

  group "install.py"
  run $PYTHON "$ROOT_DIR/install.py" --help
  exit_ok   "the options are shown"
  has       "the options of the questions are listed" "--chips CHIPS +The cores"
  # Stops before anything is downloaded or created
  run $PYTHON "$ROOT_DIR/install.py" --use_defaults --root="$TEST_ROOT/install" --chips=esp8266,avr
  exit_fail "an unknown chip is rejected"
  has       "the unknown chip is named" "Unknown chip: avr"
  if [ ! -e "$TEST_ROOT/install" ]; then pass "nothing is installed"; else fail "nothing is installed"; fi
}

#====================================================================================
# Build tests
#====================================================================================

build_case() {
  # build_case <name> <default board> <backtrace address> [make parameters...]
  local name=$1 board=$2 addr=$3
  shift 3
  local dir=$TEST_ROOT/$name
  local bdir=$dir/WiFiScan_$board
  local mk=(make -f "$MAKEFILE" DEMO=1 USE_CCACHE=0 BUILD_ROOT="$dir" "$@")

  group "build: $name"
  rm -rf "$dir"
  run "${mk[@]}"
  exit_ok   "build of the demo sketch"
  has       "build is completed"                 '^Build complete'
  has       "memory summary is shown"            '^ +Flash: +[1-9][0-9]+ bytes'
  is_file   "binary is created"                  "$bdir/WiFiScan.bin"
  if [ ! -s "$bdir/WiFiScan.bin" ]; then
    echo "  --    remaining tests of $name skipped"
    return
  fi

  run "${mk[@]}"
  exit_ok   "build without changes"
  has_not   "nothing is compiled again"          '\.(c|cpp|S)$'

  run "${mk[@]}" ram_usage
  exit_ok   "ram_usage"
  has       "ram_usage lists variables"          '^[0-9]+ [bB] '

  run "${mk[@]}" obj_info
  exit_ok   "obj_info"
  has       "obj_info shows sizes"               '^[A-Za-z0-9_.-]+ +[1-9][0-9]* '

  "${mk[@]}" crash >"$OUT" 2>&1 <<<"Backtrace: 0x$addr:0x3ffb0000"
  STATUS=$?
  exit_ok   "crash"
  has       "crash prints a stack trace"         'Stack trace'

  run "${mk[@]}" fs FS_DIR="$FIX/fsdata"
  exit_ok   "fs"
  is_file   "filesystem image is created"        "$bdir/FS.bin"

  run "${mk[@]}" lib
  exit_ok   "lib"
  is_file   "library is created"                 "$bdir/WiFiScan.a"

  run "${mk[@]}" list_lib
  exit_ok   "list_lib"
  has       "list_lib shows the sketch"          'WiFiScan\.ino'

  run env VSCODE_NO_START=1 "${mk[@]}" VS_CODE_DIR="$dir/vs" vscode
  exit_ok   "vscode"
  has_not   "vscode parameters cause no rebuild"  'doing a full rebuild'
  is_file   "vscode build task is created"        "$dir/vs/.vscode/tasks.json"
  run cat "$dir/vs/.vscode/tasks.json"
  has       "vscode task has the make parameters" 'USE_CCACHE=0 '
  has_not   "vscode task has no editor parameters" 'VS_CODE_DIR'
  case $name in
    esp32*)
      is_file "vscode debug configuration is created" "$dir/vs/.vscode/launch.json"
      has     "vscode task for debugging is created"  'WiFiScan debug'
      has     "vscode debug task builds and flashes"  ' debug_server"'
      run cat "$dir/vs/.vscode/settings.json"
      has     "vscode hides the slow task dialog"     'hideSlowPreLaunchWarning": true'
      run "${mk[@]}" UPLOAD_PORT=none -n openocd
      has     "openocd command uses the chip script"  'bin/openocd.* -f board/esp32' ;;
    *)
      run "${mk[@]}" UPLOAD_PORT=none openocd
      exit_fail "openocd is rejected for esp8266" ;;
  esac

  run "${mk[@]}" UPLOAD_PORT=none -n build_flash
  has       "build_flash flashes a new build"     'write[-_]flash'
  touch "$bdir/last_flash"
  run "${mk[@]}" UPLOAD_PORT=none -n build_flash
  has_not   "build_flash skips a flashed build"   'write[-_]flash'
  rm -f "$bdir/last_flash"

  run "${mk[@]}" list_boards
  exit_ok   "list_boards"
  has       "list_boards shows the default"      "^$board "

  run "${mk[@]}" list_lwip;        exit_ok "list_lwip"
  run "${mk[@]}" list_flash_defs;  exit_ok "list_flash_defs"

  run "${mk[@]}" info
  exit_ok   "info"
  has       "info shows the core location"       'ESP_ROOT: +([A-Za-z]:)?/'

  run "${mk[@]}" help
  exit_ok   "help"
  has       "help lists the parameters"          '^ +UPLOAD_PORT '

  run "${mk[@]}" BOARD=nosuchboard
  exit_fail "invalid board is rejected"

  # A project file with the same name as a core file, once for each chip type
  local chip=esp8266
  [[ " $* " == *" CHIP=esp32 "* ]] && chip=esp32
  if [[ " $COLLIDE_DONE " != *" $chip "* ]]; then
    COLLIDE_DONE="$COLLIDE_DONE $chip"
    run make -f "$MAKEFILE" USE_CCACHE=0 BUILD_ROOT="$dir" "$@" SKETCH="$FIX/collide/collide.ino"
    exit_ok   "project file named as a core file"
    is_file   "the project file is compiled"       "$dir/collide_$board/WMath.cpp.o"
    is_file   "the core file is compiled"          "$dir/collide_$board/core_obj/WMath.cpp.o"
  fi

  # The build state only depends on the variables which affect the build
  run make -f "$MAKEFILE" -n "$@" BUILD_ROOT="$dir" USE_CCACHE=0 DEMO=1
  has_not   "the order of the parameters is not a state change" 'Build state has changed'
  run "${mk[@]}" -n UPLOAD_PORT=/dev/none FLASH_FILE=x.bin DUMP_SIZE=4096
  has_not   "port and dump parameters are not a state change" 'Build state has changed'

  # Must be last, removes the build directory
  run "${mk[@]}" -n BUILD_EXTRA_FLAGS=-DTEST_STATE
  has       "changed parameter gives a full rebuild" 'Build state has changed'
}

build_tests() {
  local found= cores= root n
  COLLIDE_DONE=

  if command -v arduino-cli >/dev/null 2>&1; then
    cores=$(arduino-cli core list 2>/dev/null)
    if grep -q '^esp8266:esp8266 ' <<<"$cores"; then
      build_case esp8266_package generic 40201234 INSTALL_DEFAULT=0
      found=1
    fi
    if grep -q '^esp32:esp32 ' <<<"$cores"; then
      build_case esp32_package esp32 400d1234 CHIP=esp32 INSTALL_DEFAULT=0
      # Other chip variants, with another toolchain and native USB
      build_case esp32s3_package esp32s3 42001234 CHIP=esp32 BOARD=esp32s3 INSTALL_DEFAULT=0
      build_case esp32c3_package esp32c3 42001234 CHIP=esp32 BOARD=esp32c3 INSTALL_DEFAULT=0
      found=1
    fi
  fi
  n=0
  for root in ${ESP8266_ROOT:-}; do
    n=$((n+1))
    build_case "esp8266_git_$n" generic 40201234 ESP_ROOT="$root"
    found=1
  done
  n=0
  for root in ${ESP32_ROOT:-}; do
    n=$((n+1))
    build_case "esp32_git_$n" esp32 400d1234 CHIP=esp32 ESP_ROOT="$root"
    found=1
  done
  if [ -z "$found" ]; then
    group "build"
    : >"$OUT"
    fail "no ESP Arduino installation found, see the header of this file"
  fi
}

#====================================================================================

[ $# -eq 0 ] && set -- scripts build
for what in "$@"; do
  case $what in
    scripts) script_tests ;;
    build)   build_tests ;;
    *)       echo "Usage: $0 [scripts] [build]" >&2; exit 2 ;;
  esac
done

echo
echo "Passed: $PASSED, failed: $FAILED"
if [ "$FAILED" -gt 0 ]; then
  printf '  %s\n' "${FAILED_NAMES[@]}"
  echo "Build output is kept in: $TEST_ROOT"
  exit 1
fi
rm -f "$OUT"
[ -z "$KEEP_ROOT" ] && rm -rf "$TEST_ROOT"
exit 0
