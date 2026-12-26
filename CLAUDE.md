# makeEspArduino

A GNU makefile (`makeEspArduino.mk`) plus Python helpers in `tools/` for building
ESP8266 and ESP32 Arduino projects without the Arduino IDE. `README.md` is the user
documentation.

## How it works

There are two environment modes, and a change must work in both:

- **Package install**: `ESP_ROOT` is not set. `arduino-cli` resolves the platform path
  and all properties. The toolchain is *not* under `$(ESP_ROOT)/tools` in this mode.
- **Git checkout**: `ESP_ROOT` points at a clone of the core. `platform.txt` and
  `boards.txt` are parsed directly.

`install` (which starts `install.py`) clones the cores into `~/.makeEspArduino` and
writes `setup.mk` beside the makefile. With that file present, an unset `ESP_ROOT`
selects the installed core, i.e. git checkout mode; `INSTALL_DEFAULT=0` gives package
mode. Test the installer only with `--root` and `--bin_dir` in a scratch directory, and
remove the generated `setup.mk` afterwards.

Two makefiles are generated into the build directory and included:

- `arduino.mk` from `tools/parse_arduino.py`: compile, link, upload and filesystem
  commands. Change build commands there, not in the main makefile.
- `src_list.mk` from `tools/find_src.py`: user sources and include directories, found
  by following `#include` lines. It is a heuristic and does not evaluate `#ifdef`.

Locate toolchain binaries via `$(TOOL_PREFIX)` (derived from the resolved C compiler),
never by searching directories.

## Verifying a change

Run `test/run.sh`. The same tests run in GitHub Actions (`.github/workflows/test.yml`),
but only against the latest cores, so the old cores must be tested locally.

- `test/run.sh scripts` tests the helper scripts against the fixtures in
  `test/fixtures`. It takes a second and needs no toolchain.
- `test/run.sh build` builds the demo sketch and runs the targets which need no board,
  for the installed esp8266 and esp32 packages and for the git checkouts given in
  `ESP8266_ROOT` and `ESP32_ROOT`. It takes a few minutes.

Bugs typically show up for only one chip in one mode, so run the build tests for both
chips in both modes before a change is considered done. Add a fixture test when fixing
a bug in a helper script. When changing `parse_arduino.py`, also compare the generated
`arduino.mk` before and after for a real core.

To build by hand: `make -f makeEspArduino.mk DEMO=1 BUILD_ROOT=<tmp dir>`, adding
`CHIP=esp32` and/or `ESP_ROOT=<clone>`.

`VERBOSE=1` shows the full commands. A hang before any output means a helper script
called while make is parsing is stuck.

## Compatibility

- Keep old cores working (ESP8266 2.6.3 with esptool 2.8) as well as the latest ESP32
  commit. New core releases regularly break the property parsing.
- ESP8266 esptool uses underscore command names (`read_flash`), ESP32 esptool v5 uses
  hyphens (`read-flash`). Use the `ESPTOOL_*` name variables.
- Linux is the primary platform. `os/*.mk` holds overrides for macOS, OpenBSD and
  Windows. macOS and OpenBSD can usually not be tested, so say so when changing them.
- Windows is native: `make.exe` runs recipes with the `sh` of Git for Windows, which
  `espmake.cmd` puts in `PATH`. Cygwin is not supported. Use `ifdef WINDOWS` for what
  differs. Rules:
  - Paths are in the form `C:/dir` everywhere. Never use `/tmp` or `/dev/null` as a
    file for a native program; use `TMP_DIR`.
  - Only use commands which are part of Git for Windows.
  - `python3` is a Microsoft Store link there; use `$(PYTHON)`.
  - `platform.txt` has `.windows` variants written for `cmd`. `parse_arduino.py` uses
    the general (shell) variants of the hooks instead and converts backslashes.
  - `install.cmd` must have CRLF line endings, everything else LF (`.gitattributes`).
  - The Git `sh` cuts command lines from make at about 8100 characters without an
    error. The archive commands get their object files via a file for that reason
    (`obj_list`). Suspect this limit when another long command misbehaves; whether it
    is reached depends on the length of the build path.
- Helpers are Python and use only the standard library plus pyserial. Perl is no longer
  used. Their output must not depend on the system: write LF line endings and paths
  with forward slashes.

## Hardware

Flash targets overwrite the connected board. Unless told otherwise, back up first with
`dump_flash` (ESP8266 needs an explicit `DUMP_SIZE` for the whole flash) and put the
original back with `restore_flash` when done. With several boards connected, the flash
targets probe the ports for the right chip type, which resets the probed boards.

## Conventions

- Every user-settable variable is in the variable reference in `README.md`; a script
  test fails when one is missing. The common ones are also listed by the `help` target.
- User-visible changes go in `CHANGELOG.md` under "Unreleased", with an upgrade note
  when existing behaviour changes. The heading gets the version and date at release.
- Variables that do not affect the build output must be excluded from the build state
  check (`STATE_INF`), otherwise passing them triggers a full rebuild.
- Each file carries the project header with license and copyright lines.
