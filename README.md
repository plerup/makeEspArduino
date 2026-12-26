# makeEspArduino

[![Test](https://github.com/plerup/makeEspArduino/actions/workflows/test.yml/badge.svg)](https://github.com/plerup/makeEspArduino/actions/workflows/test.yml)

A Makefile-based build system for ESP8266 and ESP32 Arduino projects,
for Linux, Windows and macOS.

makeEspArduino provides a command-line build environment for the
[ESP8266 Arduino core](https://github.com/esp8266/Arduino) and
[Arduino-ESP32](https://github.com/espressif/arduino-esp32). It is
intended for projects that want to remain compatible with the Arduino
ecosystem while using `make` for reproducible, automated, or
production-oriented builds.

The build recipes are derived from the Arduino core's `platform.txt`,
`boards.txt`, and related configuration files rather than being
duplicated in the Makefile. Source and library dependencies are
discovered recursively from `#include` directives, and libraries may be
located outside the directory hierarchy required by the Arduino IDE.

makeEspArduino supports:

-   ESP8266 and ESP32 Arduino cores
-   an install script which sets up the cores and their tools
-   Arduino Boards Manager installations
-   Explicit ESP Arduino git checkouts
-   automatic source and library discovery
-   serial, OTA, and HTTP upload
-   SPIFFS and LittleFS images
-   parallel builds and ccache
-   Visual Studio Code configuration generation
-   crash and memory analysis tools

## Contents

- [Installation](#installation)
- [Using other ESP Arduino installations](#using-other-esp-arduino-installations)
- [Getting help](#getting-help)
- [Building projects](#building-projects)
- [Selecting the target](#selecting-the-target)
- [Inspecting the resolved configuration](#inspecting-the-resolved-configuration)
- [Configuration](#configuration)
- [Variable reference](#variable-reference)
- [Shortcut commands](#shortcut-commands)
- [Advanced usage](#advanced-usage)
- [Flash operations](#flash-operations)
- [Building a filesystem](#building-a-filesystem)
- [Specifying custom partition schemes](#specifying-custom-partition-schemes)
- [Additional flash I/O operations](#additional-flash-io-operations)
- [Building an object file library](#building-an-object-file-library)
- [Monitor](#monitor)
- [Misc build features](#misc-build-features)
- [User defined make rules](#user-defined-make-rules)
- [Setting used version of ESP Arduino](#setting-used-version-of-esp-arduino)
- [Using Visual Studio Code](#using-visual-studio-code)
- [Debugging](#debugging)
- [Crash analysis](#crash-analysis)
- [Compiler preprocessor](#compiler-preprocessor)
- [Memory usage analysis](#memory-usage-analysis)
- [Operating system specifics](#operating-system-specifics)
- [Troubleshooting](#troubleshooting)
- [Release notes](#release-notes)
- [Testing](#testing)

## Installation

Clone makeEspArduino and run its install script:

``` sh
git clone https://github.com/plerup/makeEspArduino.git
cd makeEspArduino
./install
```

On Windows the script is started in a command window with:

``` bat
install.cmd
```

The script works on Linux, macOS and Windows and sets up everything which is
needed. It clones the ESP8266 and/or ESP32 Arduino core from GitHub, installs
their compilers and tools, creates a Python environment with pyserial, and
creates the commands `espmake` and `espmake32`. ccache is downloaded when it
is missing, and also a Python of its own when the one of the system is too
old for the ESP32 core. On Windows, make is downloaded as well.

Everything is placed in one directory, by default `~/.makeEspArduino`, so
nothing else on the system is changed and the installation is removed by
deleting that directory. The script asks for:

-   the installation directory
-   the chips to install: `esp8266`, `esp32` or `both`. The ESP32 core with
    its tools requires several gigabytes
-   the version of each core: a tag, a branch or `latest` for the latest release
-   whether these cores should be used when `ESP_ROOT` is not specified,
    instead of an Arduino package installation

Each question has an option with the same meaning, and `--use_defaults`
gives an installation without questions:

``` sh
./install --use_defaults --chips=esp32 --esp32=3.3.11
```

See the head of the file `install` for all the options.

Then build and flash the demo with:

``` sh
espmake DEMO=1 flash
espmake32 DEMO=1 flash
```

For a specific board, set `BOARD` to its Arduino board identifier. The
available identifiers are shown by `list_boards`:

``` sh
espmake32 BOARD=XIAO_ESP32C6 DEMO=1 flash
espmake32 list_boards
```

On Linux and macOS the commands are placed in `~/.local/bin`. On Windows
they are placed in the directory `bin` of the installation, which is added
to the path of the user. See [Windows](#windows) for more information.

### Updating

makeEspArduino itself is updated with `git pull` in its directory. The
commands use the makefile and the tools of that directory, so this is
enough for a new version of makeEspArduino to be used.

Run the install script again after the pull, with the same answers as
before, when:

-   the [release notes](CHANGELOG.md) say that the script installs something
    new
-   a newer version of a core is wanted. With `latest` as the version, a
    core is replaced when there is a later release of it

A core which already has the requested version is not downloaded again, so
this takes only a few seconds when nothing has changed. A core in the
installation directory is replaced as a whole, which means that changes
made in it are lost.

The first build after an update can be a full rebuild.

## Using other ESP Arduino installations

Other systems than Linux, macOS and Windows have to be set up this way, as
the install script is not available for them. There are settings for
OpenBSD in `os/OpenBSD.mk`. They were contributed in 2021 and have not been
tested with later versions of makeEspArduino.

The install script is the recommended way, but makeEspArduino can also
build with a core which has been installed in another way. The core to
use is selected like this:

1.  If `ESP_ROOT` is specified, it is the directory of a git checkout of
    the core. The commands `espmake` and `espmake32` do this for the cores
    of the install script.
2.  Otherwise the core of the install script is used, when the makefile
    is called directly and the script has been run with the default answer
    to its last question.
3.  Otherwise an Arduino package installation is used. This can be
    forced with `INSTALL_DEFAULT=0`.

The `info` target shows which core a build uses.

Without the install script these are required on the host: GNU Make,
Python 3 and [pyserial](https://pyserial.readthedocs.io/)
(`python3 -m pip install pyserial`).

### Arduino package installation

In this mode makeEspArduino uses an ESP8266 or ESP32 core installed
through the Arduino package system, with Arduino IDE Boards Manager or
Arduino CLI. For example:

``` sh
arduino-cli core install esp8266:esp8266
arduino-cli core install esp32:esp32
```

`arduino-cli` is required in this mode. It is used as the authoritative
resolver for:

-   the installed platform location
-   the selected board and its default menu settings
-   compiler and SDK locations
-   esptool and other package-managed tools
-   Arduino build and upload properties

This avoids depending on the internal directory structure used by
Arduino Boards Manager. The actual compilation and dependency handling
are still performed by makeEspArduino.

Build and flash the demo for ESP8266 and for ESP32:

``` sh
make -f makeEspArduino.mk DEMO=1 flash
make -f makeEspArduino.mk CHIP=esp32 DEMO=1 flash
```

### Git checkout

`ESP_ROOT` points to an ESP8266 Arduino or Arduino-ESP32 git checkout,
which is then used directly. This is useful when a project needs strict
control over the framework version, uses the framework as a git
submodule, or builds against an unreleased development branch.

The compiler and tools must have been installed with the procedure of
the upstream repository. For ESP8266:

``` sh
git clone https://github.com/esp8266/Arduino.git ~/esp8266
cd ~/esp8266
git submodule update --init
cd tools
python3 get.py
```

and for ESP32:

``` sh
git clone https://github.com/espressif/arduino-esp32.git ~/esp32
cd ~/esp32
git submodule update --init
cd tools
python3 get.py
```

Then build with:

``` sh
make -f makeEspArduino.mk ESP_ROOT=~/esp8266 DEMO=1 flash
make -f makeEspArduino.mk ESP_ROOT=~/esp32 CHIP=esp32 DEMO=1 flash
```

Always follow the tool installation instructions of the particular
core version, these procedures may change between releases. Rerun
them when changing tags or branches.

## Getting help

The Makefile contains descriptions of the available targets,
configuration variables, and their defaults:

``` sh
make -f makeEspArduino.mk help
```

If the shortcut command has been installed:

``` sh
espmake help
```

## Building projects

If `SKETCH` is not specified, makeEspArduino looks for a sketch in the
current directory.

Build a sketch in the current directory:

``` sh
espmake
```

Specify a sketch explicitly:

``` sh
espmake SKETCH=/path/to/project/project.ino
```

A sketch inside the selected ESP Arduino tree can also be referenced
through `ESP_ROOT`:

``` sh
espmake SKETCH="$(ESP_ROOT)/libraries/Ticker/examples/TickerBasic/TickerBasic.ino"
```

Common targets include:

``` sh
espmake
espmake flash
espmake run
espmake clean
espmake list_boards
espmake list_lib
```

## Selecting the target

`CHIP` selects the platform:

``` text
esp8266
esp32
```

ESP8266 is the default. Set `CHIP=esp32` for ESP32-family targets.

`BOARD` is the board identifier from the Arduino core's `boards.txt`,
not necessarily the display name shown by the Arduino IDE.

Examples:

``` sh
espmake CHIP=esp8266 BOARD=generic
espmake CHIP=esp32 BOARD=esp32
espmake CHIP=esp32 BOARD=XIAO_ESP32C6
```

Use `list_boards` to see the board identifiers available in the selected
core:

``` sh
espmake CHIP=esp32 list_boards
```

Board-specific Arduino menu defaults are applied when the configuration
is generated. They can then be overridden through the corresponding
makeEspArduino variables where supported.

### Flash layout and partitions

ESP8266 and ESP32 use different flash-layout models.

For ESP8266, `FLASH_DEF` selects the flash layout from the board's `eesz` /
flash-size menu. That selection controls the application layout and the
filesystem region.

For ESP32, `FLASH_DEF` is not used. Flash layout is defined by a partition
table. `PARTITION_SCHEME` can be used to select an Arduino
`PartitionScheme` menu entry, for example:

```sh
espmake CHIP=esp32 BOARD=esp32 PARTITION_SCHEME=huge_app
```

If `PARTITION_SCHEME` is empty, the board/core default is used. A custom
partition table can still be supplied through `PART_FILE` where supported by
the selected core/build flow.

## Inspecting the resolved configuration

makeEspArduino writes the effective Arduino configuration to:

``` text
$(BUILD_DIR)/arduino.mk
```

This is the first place to look when comparing a makeEspArduino build
with Arduino IDE/CLI behavior. It contains resolved values and recipes
such as:

``` make
F_CPU ?= 160000000L
FLASH_MODE ?= dio
MCU = esp32c6
INCLUDE_VARIANT = XIAO_ESP32C6
```

as well as compiler, linker, prebuild, partition, and upload commands.

For additional build diagnostics:

``` sh
espmake VERBOSE=1
```

## Configuration

Configuration variables can be supplied on the command line:

``` sh
espmake BOARD=generic UPLOAD_PORT=/dev/ttyUSB0
```

For persistent project settings, create a `config.mk` in the current
directory or in the sketch directory. makeEspArduino will include it
automatically.

Example:

``` make
BOARD = XIAO_ESP32C6
CHIP = esp32
UPLOAD_PORT = /dev/ttyACM0
LIBS += $(ROOT)/libraries
```

Alternatively, a project Makefile can define its variables before
including makeEspArduino:

``` make
SKETCH = $(CURDIR)/MyProject.ino
BOARD = generic

include $(HOME)/makeEspArduino/makeEspArduino.mk
```

A different project configuration file can be selected with `PROJ_CONF`.

A global `config.mk` can also be used. It is read from the directory
`makeEspArduino` below **CONFIG_ROOT**. The default for this is operating
system dependent, on Linux it is `$XDG_CONFIG_HOME` or `~/.config`.

## Variable reference

All variables can be set on the command line, in a `config.mk` or in a
makefile which includes makeEspArduino.mk. *Board* as default means that
the value is taken from the definition of the selected board in the ESP
Arduino core. More information about most of the variables is available
in the sections further down.

### Project and target

| Variable | Default | Description |
|---|---|---|
| `SKETCH` | First sketch in the current directory | Main source file |
| `DEMO` | | Set to 1 to build the WiFiScan example of the core |
| `CHIP` | `esp8266` | `esp8266` or `esp32` |
| `BOARD` | `generic` or `esp32` | Name of the target board, see `list_boards` |
| `FLASH_DEF` | First layout of the board | ESP8266 flash layout, see `list_flash_defs` |
| `PARTITION_SCHEME` | Board | ESP32 partition scheme |
| `PART_FILE` | | ESP32 custom partition table file |
| `LWIP_VARIANT` | First variant of the board | Variant of the lwip library, see `list_lwip` |
| `F_CPU` | Board | CPU frequency |
| `FLASH_MODE` | Board | Flash mode, e.g. `dio` |
| `FLASH_SPEED` | Board | Flash frequency |
| `CORE_DEBUG_LEVEL` | Board | Debug level of the core |
| `USB_CDC` | Board | ESP32: 1 or 0 for USB CDC serial output on boot |
| `MAIN_NAME` | Name of the sketch | Name of the build output files |

### Source files and libraries

| Variable | Default | Description |
|---|---|---|
| `LIBS` | | Additional directories and files to include in the build |
| `CUSTOM_LIBS` | | Library directories which are searched before `LIBS` |
| `EXPAND_LIBS` | | Set to 1 to build all source files in `LIBS` |
| `EXCLUDE_DIRS` | | Directories to exclude from the search, separated with `\|` |
| `EXCLUDE_INC` | | Directories to exclude from the include path, separated with `\|` |
| `ARDUINO_LIBS` | Libraries of the sketchbook | Arduino library directories, package installation only |

### Build

| Variable | Default | Description |
|---|---|---|
| `TMP_DIR` | `/tmp`, on Windows `tmp` in the installation directory | Directory for temporary files |
| `BUILD_ROOT` | `$(TMP_DIR)/mkESP` | Root directory for all build output |
| `BUILD_DIR` | `$(BUILD_ROOT)/<name>_<board>` | Directory for the intermediate build files |
| `BUILD_EXTRA_FLAGS` | | Additional parameters for the compilation commands |
| `C_PRE_PROC_FLAGS` | | Additional preprocessor parameters |
| `C_EXTRA`, `CPP_EXTRA`, `S_EXTRA` | | Additional parameters for C, C++ and assembler files |
| `LD_EXTRA` | | Additional parameters for the link command |
| `<file name>_CFLAGS` | | Additional compile parameters for one source file |
| `COMP_WARNINGS` | Board | Compilation warning options |
| `DEBUG_BUILD` | | ESP32: set to 1 to compile with the optimization for debugging of the core (`-Og`, without its `-g3`, which makes gdb very slow for RISC-V chips) |
| `COMP_OPT_FLAGS` | Core | ESP32: optimization options of the compilation |
| `BUILD_THREADS` | Number of CPU cores | Number of parallel build threads |
| `USE_CCACHE` | 1 when ccache is installed | Set to 0 to disable the use of ccache |
| `USE_PREBUILD` | 1 for ESP32 | Run the prebuild commands of the core |
| `NO_USER_OBJ_LIB` | | ESP8266: set to 1 to link the user object files directly |
| `IGNORE_STATE` | | Set to 1 to disable the automatic rebuild after changed parameters |
| `VERBOSE` | | Set to 1 to show all executed commands |
| `USER_RULES` | | Makefile with additional rules to include |
| `FILES_TO_CLEAN` | | Additional files to remove by `clean` |
| `DEFAULT_GOAL` | `all` | Target to build when none is specified |
| `LIB_OUT_FILE` | `$(BUILD_DIR)/<name>.a` | Output file of the `lib` target |

### Environment

| Variable | Default | Description |
|---|---|---|
| `ESP_ROOT` | | Git checkout of the ESP Arduino core. When not set, the core of the install script or the Arduino package installation is used |
| `INSTALL_DEFAULT` | Set by the install script | Set to 0 to use the Arduino package installation instead of the cores of the install script when `ESP_ROOT` is not set |
| `ARDUINO_CLI` | Found via the path | The arduino-cli command, package installation only |
| `ARDUINO_FQBN` | `<chip>:<chip>:<board>` | Board identifier for arduino-cli, package installation only |
| `ARDUINO_ROOT` | `~/.arduino15` | Arduino configuration directory, used for locating the sketchbook |
| `ARDUINO_EXTRA_DESC` | | Additional Arduino description files, read before the ones of the core |
| `CONFIG_ROOT` | `$XDG_CONFIG_HOME` or `~/.config` | Location of the global `makeEspArduino/config.mk` |
| `PROJ_CONF` | `config.mk` in the sketch directory | Project configuration file |
| `PYTHON` | `python3` | Python interpreter used for the helper tools |

### Upload and monitor

| Variable | Default | Description |
|---|---|---|
| `UPLOAD_PORT` | First USB serial port, see [Flash operations](#flash-operations) | Serial port for flashing |
| `PROBE_PORT` | 1 for flash operations | Set to 0 to disable the search for a port with the right chip type |
| `UPLOAD_SPEED` | Board | Baud rate for flashing |
| `UPLOAD_RESET` | Board | Reset method parameters for esptool |
| `MONITOR_PORT` | `$(UPLOAD_PORT)` | Serial port for the monitor |
| `MONITOR_SPEED` | `115200` | Baud rate for the monitor |
| `MONITOR_PAR` | `--rts=0 --dtr=0` | Additional parameters for the monitor |
| `OTA_ADDR` | | Address of the device for `ota` and `ota_fs` |
| `OTA_PORT` | `8266` or `3232` | OTA port of the device |
| `OTA_HPORT` | | Port to use on the host during OTA |
| `OTA_PWD` | | OTA password |
| `HTTP_ADDR` | | Address of the device for `http` |
| `HTTP_URI` | `/update` | Path of the update page |
| `HTTP_USR` | `user` | User name for the update page |
| `HTTP_PWD` | `password` | Password for the update page |
| `HTTP_OPT` | `--progress-bar -o /dev/null` | Additional parameters for curl |

### Filesystem and flash dump

| Variable | Default | Description |
|---|---|---|
| `FS_TYPE` | `littlefs` | Filesystem type, `littlefs` or `spiffs` |
| `FS_DIR` | `data` in the sketch directory | Directory with the content of the filesystem |
| `FS_IMAGE` | `$(BUILD_DIR)/FS.bin` | Generated filesystem image |
| `MK_FS_PATH` | Tool of the core | Command for creating and extracting filesystem images |
| `DUMP_DIR` | `$(BUILD_ROOT)/dump/<name>_<board>` | Directory for data read from the device |
| `FLASH_FILE` | `$(DUMP_DIR)/esp_flash.bin` | File for `dump_flash` and `restore_flash` |
| `DUMP_ADDR` | `0` | Start address for `dump_flash` and `restore_flash` |
| `DUMP_SIZE` | Size of `FLASH_DEF` (ESP8266), `ALL` (ESP32) | Size to read with `dump_flash` |
| `FS_DUMP_DIR` | `$(DUMP_DIR)/file_system` | Directory for the files extracted by `dump_fs` |
| `FS_DUMP_IMAGE` | `$(DUMP_DIR)/FS.bin` | Filesystem image read by `dump_fs` |

### Other operations

| Variable | Default | Description |
|---|---|---|
| `SRC_FILE` | | Source file for the `preproc` target |
| `REQ_GIT_VERSION` | | Version tag for the `set_git_version` target |
| `OBJ_INFO_FORM` | `0` | Set to 1 for tab separated output from `obj_info` |
| `OBJ_INFO_SORT` | `1` | Sort column for `obj_info`, 0 to 4 |
| `VS_CODE_DIR` | Found automatically | Directory for the Visual Studio Code configuration |
| `VSCODE_INC_EXTRA` | | Additional include directories for Visual Studio Code |
| `VSCODE_PROJ_NAME` | Found automatically | Visual Studio Code workspace file to open |
| `VSCODE_MAKE_COM` | The make command in use | Make command of the tasks in Visual Studio Code |
| `VSCODE_MAKE_PAR` | Variables of the command line | Make parameters of the tasks in Visual Studio Code |
| `GDB_PORT` | `3333` | Port of OpenOCD which gdb connects to |
| `GDB_INIT` | Connect, reset and stop at `setup` | Start parameters for gdb |
| `OPENOCD_CFG` | Core, per chip | Configuration script for OpenOCD |
| `OPENOCD_SERIAL` | Device of the upload port | Serial number of the JTAG device to use |
| `OPENOCD_RTOS` | `hwthread` | What OpenOCD shows as threads: the CPU cores (`hwthread`) or the tasks (`FreeRTOS`) |
| `OPENOCD_ATTACH` | Restart the program | OpenOCD parameters for what is done when gdb connects |
| `OPENOCD_DETACH` | Continue the program and end OpenOCD | The same for when gdb disconnects, used by `debug_server` |

### Command overrides

These variables hold complete commands or paths and are normally not
changed: `ESPTOOL`, `ESPTOOL_ALT`, `ESPTOOL_BASE`, `ESPTOOL_COM`, `MONITOR_COM`,
`OTA_TOOL`, `HTTP_TOOL`, `MAIN_EXE`, `OS_NAME`, `CMD_LINE`, `GDB_FILE`,
`GDB_COM`, `OPENOCD_FILE`, `OPENOCD_SCRIPTS` and `OPENOCD_COM`.

## Shortcut commands

The install script creates the commands `espmake` and `espmake32` for the
cores which it installs. For a core in another location, the `install`
target can create the same commands:

``` sh
make -f makeEspArduino.mk ESP_ROOT=~/esp8266 install
make -f makeEspArduino.mk ESP_ROOT=~/esp32 CHIP=esp32 install
```

Installation to the default system location may require elevated
privileges.

## Advanced usage

The makefile has several variables which control the build. There are
different ways to change the defaults of these variables.

The simplest and most direct way to do this is by specifying the
variables and their values on the command line.

The more permanent way is to create a special makefile with the
appropriate values for the variables and then include this in the build.
This can be achieved either by including makeEspArduino.mk in this file
or the other way around by letting makeEspArduino.mk include it. The
advantage with the latter method is that the makefile doesn't need to
know the location of makeEspArduino.mk, more about this in the examples
below.

The most important variables in the makefile are listed below:

**SKETCH** is the path to the main source file. As stated above, if this
is missing then makeEspArduino will try to locate it in the current
directory.

**LIBS** is a variable which is used to specify your own additional
library source or linker archive files. As stated above, makeEspArduino
will do an automatic search for header files used by all involved source
files in the build. This is achieved by checking for *#include*
statements and for each found such statement, search for a corresponding
existing header file anywhere in a list of directories. The search is
started in the sketch source file and then recursively following any
found file which in turn will be searched for new *#include* statements.
By default this list contains all the directories underneath the
ESP/Arduino *libraries* root and possible standard Arduino libraries,
but the list can be extended using this variable.

This way you can specify an additional list of directories which
contains header and/or source files that you want to be included in the
build. The different entries in the list are separated with space. If an
entry contains a path to a directory then that directory and all its sub
directories will be included in the search list for header files. If a
header file is found in that directory then all source files (*.cpp,
*.c, \*.S) also found there will be added to the build. This is due to
the fact that there is not always a one-to-one relationship between a
header file name and the corresponding implementation source file.

It is also possible to specify an explicit source file or a wildcard in
a list entry. In that case only the source files matching this will be
added and the corresponding directory will added to the header file
directory search list.

Library files (.a or .lib) can also be specified here and these will be
added to the linker command.

If the sketch is located in an */example/* directory the possible
corresponding */src/* directory will automatically be added to the
directory search list.

Example:

    LIBS = $(MY_ROOT)/lib1 $(MY_ROOT)/lib2/my_file.cpp $(MY_ROOT)/lib3/*.c $(MY_ROOT)/lib3/my_lib.a

You can always use the rule **list_lib** to check what include
directories and source files that was found during the search.

The automatic search for used files via included header files does not
work if the corresponding implementation source file are located in
another directory than the header file. If you have problem with this,
you can set the variable **EXPAND_LIBS** and then all source files in
the directories specified via the LIBS variable will be added to the
build. This may lead to compiling unnecessary files though.

If you for some reason want to exclude some sub directories from the
search list you can specify this using the variable **EXCLUDE_DIRS**.
The value is interpreted a regular expressions so multiple directories
must be separated with \| . In the same way the variable **EXCLUDE_INC**
can be used to exclude directories from the list of found include
directories.

**CHIP** Set to either esp8266 (default) or esp32

**BOARD** The type of ESP8266 or ESP32 board you are using. Use the rule
**list_boards** to show what's available.

**FLASH_DEF** selects the ESP8266 flash layout. It is not used for ESP32.

**PARTITION_SCHEME** selects an ESP32 Arduino `PartitionScheme` menu entry.
If it is not specified, the board/core default partition scheme is used.

**BUILD_DIR** All intermediate build files (object, map files etc.) are
stored in a separate directory controlled by this variable. By default
this is set to a name consisting of the project and board names. This is
just the directory name, the root of this directory is controlled by the
variable **BUILD_ROOT**. Default for this is /tmp/mkESP but it can be
set to a non-temporary location if so is desired.

**BUILD_EXTRA_FLAGS** this variable can be setup to add additional
parameters for the compilation commands. It will be placed last and
thereby it is possible to override the preceding default ones.

For ESP32, **USB_CDC** can be set to `1` or `0` to explicitly enable or
disable USB CDC serial output on boot. If it is not specified, the selected
board/core configuration is left unchanged. This is useful on boards using
native USB where `Serial` output otherwise may not appear on the USB serial
port.

Example:

    espmake32 USB_CDC=1

It is also possible to set file specific compilation parameters by
defining a variable which starts with the name of the actual source file
followed by the string \*\*\_CFLAGS\*\*. Example:

    my_class.cpp_CFLAGS = -DOPTION=1

In this case the parameter -DOPTION=1 will be applied when compiling the
file *m_class.cpp*. Please note that just the file name, not the path,
should be used.

There are some other important variables which corresponds to the
settings which you normally do in the "Tools" menu in the Arduino IDE.
The makefile will parse the Arduino IDE configuration files and use the
same defaults as you would get when after selecting a board in the
"Tools" menu.

The result of the parsing is stored as variables in a separate
intermediate makefile named 'arduino.mk' in the directory defined by the
variable **BUILD_DIR**. Look into this file if you need to control even
more detailed settings variables.

**VERBOSE** Define this variable if you want to trace all the executed
operations in the build

As stated above you can always get a description of all makefile
operations, configuration variables and their default values via the
'help' function

    espmake help

### Build time and version information

makeESPArduino will also automatically produce header and c files which
contain information about the time when the build (link) was performed.
This file also includes the git descriptions (tag) of the used version
of the ESP/Arduino environment and the project source (when applicable).
This can be used by the project source files to provide stringent
version information from within the software. The information is put
into a global struct variable named "\_BuildInfo" with the following
string constant fields:

| Name | Value |
| --- | --- |
| **src_version** | Source code git version |
| **date** | Build date |
| **time** | Build time |
| **env_version** | ESP Arduino version |

### Including the makefile

The easiest way to control the makefile is by defining the desired
values of the control variables in your own makefile and then include
makeEspArduino.mk. Example:

    # My makefile
    SKETCH = $(ESP_ROOT)/libraries/Ticker/examples/TickerBasic/TickerBasic.ino

    UPLOAD_PORT = /dev/ttyUSB1
    BOARD = esp210

    include $(HOME)/makeEspArduino/makeEspArduino.mk

Another possibility is to do this the other way around, i.e. let
makeEspArduino include your makefile instead. This can be achieved by
naming your makefile "config.mk". makeEspArduino will always check for a
file with this name in the current directory or in the same directory as
the sketch. If you want to use another name for your makefile you can
specify this via the variable PROJ_CONF on the command line. Example of
such a makefile:

    # config.mk
    THIS_DIR := $(realpath $(dir $(realpath $(lastword $(MAKEFILE_LIST)))))
    ROOT := $(THIS_DIR)/..
    LIBS =  \
      $(ROOT)/libraries \
      $(ROOT)/ext_lib

    UPLOAD_SPEED = 115200

It is of course also always possible to control the variable values in
the makefile by defining them as environment variables in the shell.
Example:

    export UPLOAD_PORT=/dev/ttyUSB2

A global config file which will apply to all builds can also be defined.
The name of this file is also "config.mk". The location of this file can
be defined via the variable **MAKEESPARDUINO_CONFIGS_ROOT** The default
value is the OS specific standard config directory, i.e.

    Linux:  $(HOME)/.config/makeEspArduino (or $(XDG_CONFIG_HOME)/makeEspArduino)
    Mac:    $(HOME)/Library/makeEspArduino
    Windows: $(LOCALAPPDATA)/makeEspArduino

Please note that the local config file can always override definitions
in the global one.

## Flash operations

Serial flashing uses the upload recipe defined by the selected ESP
Arduino core.

For an Arduino package installation, the compiler, esptool, filesystem
tools and other external package dependencies are resolved by Arduino
CLI. makeEspArduino does not depend on their physical layout under the
Arduino package directory.

For a git checkout, the required tools must first be installed using the
setup procedure supplied by the corresponding ESP8266 or ESP32 Arduino
repository.

The serial port is controlled by `UPLOAD_PORT`. If it is not specified,
makeEspArduino uses pyserial to select the first detected USB serial port.

When several USB serial devices are connected, the flash operations use
esptool to ask each one for its chip type and select the first port
whose chip matches the selected board. Please note that this resets the
probed boards and adds a few seconds per port. It can be disabled with
`PROBE_PORT=0`, in which case the first port is used. The **monitor**
target never probes.

Set `UPLOAD_PORT` explicitly to avoid the search, when several boards of
the same chip type are connected, or when a non-USB serial port should be
used.

The upload baud rate is controlled by `UPLOAD_SPEED`. Its default is
taken from the selected board configuration. Higher speeds such as
921600 may work depending on the board and host interface.

## Building a filesystem

There are also rules in the makefile which can be used for building and
uploading a complete flash filesystem to the ESP. This is basically the
same functionality as the one available in the Arduino IDE,
https://github.com/esp8266/Arduino/blob/master/doc/filesystem.rst#uploading-files-to-file-system

LittleFS is the default filesystem. SPIFFS remains available for existing
projects by setting **FS_TYPE=spiffs**. The selected filesystem is specified
with the **FS_TYPE** variable.

For ESP8266, the size and flash location are determined by the selected
`FLASH_DEF` and exposed by the core through its historical `build.spiffs_*`
properties. For ESP32, makeEspArduino uses the partition table selected by
`PARTITION_SCHEME` (or the board/core default) and resolved by the core's
prebuild step at `$(BUILD_DIR)/partitions.csv`.

The filesystem content is made up of everything within a directory
specified via the variable **FS_DIR**. By default this variable is set
to a subdirectory named **data** in the sketch directory.

Use the rule **flash_fs** or **ota_fs** to generate a filesystem image
and upload it to the ESP. The **flash_fs** target writes the image directly
to the filesystem partition selected by `FS_START`.

All the settings for the filesystem are taken from the selected board's
configuration.

The **dump_fs** target reads the complete filesystem partition from the
device and extracts its files into **FS_DUMP_DIR**, which defaults to the
`file_system` directory in the dump directory, **DUMP_DIR**. The default for
this is `dump/<project>_<board>` below **BUILD_ROOT**. It is located outside
the build directory and is hence not removed by **clean** or by an automatic
rebuild.

To restore such a dump, use **flash_fs** with **FS_DIR** set to the dumped
directory, for example:

    espmake flash_fs FS_DIR=/tmp/mkESP/dump/my_project_board/file_system

For ESP32 these operations use the filesystem partition resolved from the
selected partition table. For ESP8266 they use the filesystem start and size
provided by the selected flash layout.

## Specifying custom partition schemes

You may wish to specify a custom partitioning table, as defined in the
[ESP32
docs](https://docs.espressif.com/projects/esp-idf/en/latest/esp32/api-guides/partition-tables.html).
You can do this by changing the **PART_FILE** variable in your make
file. The default partition table is taken from the selected board/core
configuration. Set `PART_FILE` when an explicit custom partition table
is required.

## Additional flash I/O operations

The makefile has rules for dumping and restoring flash memory to and from
a raw binary file. This can be convenient for saving a specific state or
software for which no source code is available.

The rules are named **dump_flash** and **restore_flash**. The binary file is
controlled by **FLASH_FILE**, which defaults to `esp_flash.bin` in the dump
directory, **DUMP_DIR**. **DUMP_ADDR** specifies the flash start address for both operations.
**DUMP_SIZE** specifies how much data **dump_flash** reads.

For ESP32, `DUMP_SIZE` defaults to `ALL`, allowing esptool to determine the
complete flash size. For ESP8266, the default dump size is derived from the
selected `FLASH_DEF`. A partial dump can be made by specifying both the start
address and size; the same start address must be supplied when restoring that
binary file.

Examples:

    espmake dump_flash FLASH_FILE=my_flash.bin
    espmake dump_flash FLASH_FILE=app.bin DUMP_ADDR=0x10000 DUMP_SIZE=0x100000
    espmake restore_flash FLASH_FILE=app.bin DUMP_ADDR=0x10000

Reading the flash of an ESP32 board connected via the built in USB of the
chip can fail with "Packet content transfer stopped". This is a bug in
esptool 5.3.1, which is the version included in ESP32 Arduino 3.3 and 4.0.
The read is then automatically repeated with a later esptool, which the
install script puts in its Python environment (`ESPTOOL_ALT`). Version
5.7.0 is known to work.

Without such an esptool the read is repeated without the stub flasher of
esptool, which is several times slower and does not help for all chips,
the ESP32-C5 is one example. Install a later esptool in that case, with
`python3 -m pip install esptool`.

The direct flash maintenance operations use the esptool command syntax
appropriate for the selected ESP8266 or ESP32 core.

## Building an object file library

It is also possible to build a library containing all the object files
referenced in the build (excluding the sketch itself). This can e.g. be
used to build separately compiled version controlled libraries which are
then used in other build projects.

Example:

    espmake lib

## Monitor

makeEspArduino provides a **monitor** target for connecting to the board's
serial port. By default it uses the included `tools/miniterm.py`, a small
wrapper around pyserial's miniterm implementation. The wrapper exits cleanly
without a Python traceback on serial errors and allows project-specific
modification of complete output lines.

The monitor port defaults to `UPLOAD_PORT`, and the default baud rate is
115200. The monitor command can be replaced completely with `MONITOR_COM`.

To modify monitor output, provide a Python module named `miniterm_patch.py`
that is importable by the monitor process and defines:

``` python
def patch_line(line: str):
    return line
```

The function is called for every complete line received from the serial port.
It can be used for filtering, timestamping, colorization, decoding, or other
project-specific output transformations. If the module is not available, the
output is passed through unchanged.

The **run** target performs a combined flash and monitor operation.

## Misc build features

### Using ccache

If you want to speed up your builds with makeEspArduino you can install
ccache on your system, https://ccache.dev/. The install script downloads
it into the installation directory when it is not already available.

Once installed makeEspArduino will automatically use it during the build
by preceding all C and C++ compilation commands with ccache.

In case you have ccache installed but don't want to use it for the
build, you can set the variable **USE_CCACHE=0**

### Cross compilation

If you want some other prefix to the C compiler command line the
following variables are available: **C_COM_PREFIX** and
**CPP_COM_PREFIX**

### Parallel builds

The actual make operation is performed using parallel build compilation
threads. By default all CPU cores of the machine are used. You can
however limit the number of compilation threads started by setting the
**BUILD_THREADS** variable to a desired alternate number.

### Automatic rebuild

A record of the command line parameters and git versions used in the
last build is stored in the build directory. If any of these are changed
during the next build, e.g. changing a variable definition, a complete
rebuild is made in order to ensure that all possible changes are
applied. If you don't want this function just define the variable
**IGNORE_STATE**.

### Intermediate object archive

For ESP8266, makeEspArduino links user object files through an archive by
default. This historically reduces RAM usage in some builds by allowing the
linker to discard unused objects more effectively. Set **NO_USER_OBJ_LIB=1**
to link the user object files directly instead.

ESP32 does not use this option; user object files are linked directly, matching
the Arduino-ESP32 build recipe.

## User defined make rules

makeEspArduino has make rules for all the types of input files that are
normally part of a build of Arduino for esp. If you want to add other
type of files there are two variables which can be used for this
purpose.

**USER_SRC_PATTERN** Files matching this pattern will be included in the
automatic search for source files. Must be prefixed with a "\|".
Example:

    USER_SRC_PATTERN = |my_ext

**USER_RULES** This variable is used to define the path to a makefile
which contains the actual make rules for the user specific source files.
Example of contents for such a file:

    $(BUILD_DIR)/%.my_ext.o: %.my_ext
      echo Running my make rule for $<
      my_command $<

## Setting used version of ESP Arduino

The rule **set_git_version** can be used to control which version tag to
be used in the git repo specified via **ESP_ROOT**. It will perform the
necessary git and copy operations to ensure that the repo is setup
correctly for the tag specified via the variable **REQ_GIT_VERSION**.
Example:

    espmake set_git_version REQ_GIT_VERSION=2.6.3

## Using Visual Studio Code

Visual Studio Code is a great editor which can be used together with
makeEspArduino. The rule `vscode` generates the configuration for a sketch
and then starts Visual Studio Code, when it is available in the path:

    espmake vscode

These things are added to the configuration, with the name of the main
sketch:

-   **An IntelliSense configuration** for the C/C++ extension, in
    `c_cpp_properties.json`. It contains the include directories, the
    defines and the compiler of the build, taken from the parameters of the
    C++ compilation command. Select it with the command
    "C/C++: Select a Configuration..." or by clicking on the configuration
    name in the status bar.
-   **A debug configuration**, in `launch.json`, for ESP32. See
    [Debugging](#debugging).
-   **Tasks**, in `tasks.json`, for build, clean and flash. They are named
    as the sketch, with " clean" and " flash" added for the latter two.
    Run the build task with "Terminal" -\> "Run Build
    Task..." (Ctrl+Shift+B) and select the name of the sketch. It builds
    with makeEspArduino in the directory where `vscode` was run, and the
    compilation errors are listed in the "Problems" view, where a click on
    an error opens the source file at that line.

The task runs make with the same makefile, `ESP_ROOT` and command line
variables, such as `BOARD`, as when `vscode` was run. Run `vscode` again
with other variables to change them.

Running `vscode` again for the same sketch replaces its entries and
leaves the other ones in the files as they are. A build task which has
been made the default one in the editor remains so.

The configuration files are placed in a directory named `.vscode`. Its
location is found automatically or is specified with the variable
`VS_CODE_DIR`. Automatically means that the parent directories of the
sketch are searched for an existing `.vscode` directory. When there is
none, it is created in the sketch directory. When there is a project file
(`*.code-workspace`) in the found directory, Visual Studio Code is started
with that one. `VSCODE_PROJ_NAME` specifies another project file and
`VSCODE_INC_EXTRA` adds include directories to the IntelliSense
configuration.

## Debugging

ESP32 projects can be debugged with gdb via JTAG. The ESP32 Arduino core
includes the required tools, gdb and OpenOCD, and makeEspArduino uses the
settings of the core for the chip of the selected board. ESP8266 is not
supported.

The chips with built in USB, such as ESP32-S3, C3, C5 and C6, have JTAG on
that USB connection, which means that nothing but the USB cable is needed
for a board which uses it. The original ESP32 requires an external JTAG
adapter connected to GPIO 12 to 15. The default OpenOCD script of the core
is then for the adapter of the ESP-WROVER-KIT; specify the script of
another adapter with `OPENOCD_CFG`.

On Linux the user must have access to the USB device. This is normally
done with the udev rules file of OpenOCD, `60-openocd.rules`, which is
found in the `share/openocd/contrib` directory of the tool.

On Windows the JTAG part of the built in USB needs the driver of Espressif.
The driver which Windows selects by itself, and the WinUSB driver of Zadig,
do not work: OpenOCD then stops with `LIBUSB_ERROR_NOT_FOUND`. Download the
driver with the `idf-env` tool of Espressif
(<https://dl.espressif.com/dl/idf-env/idf-env.exe>) and install it from a
command window started as administrator, with the board connected:

    idf-env.exe driver install --espressif
    pnputil /add-driver %USERPROFILE%\.espressif\tools\idf-driver\idf-driver-esp32-usb-jtag-2021-07-15\USB_JTAG_debug_unit.inf /install

Accept the question from Windows about installing the software and then
reconnect the board. The serial port of the board is not affected.

The number of breakpoints is limited by the chip. On an ESP32-C5 stepping
stops working, and the program runs on to the next breakpoint, when more
than one breakpoint is set. Remove breakpoints which are not needed.

Build and flash with `DEBUG_BUILD=1`. The code is then compiled with the
optimization for debugging of the core, as it is otherwise hard to follow
in the debugger:

    espmake32 BOARD=XIAO_ESP32S3 DEBUG_BUILD=1 flash

**In Visual Studio Code**, with the C/C++ extension, run `vscode` with the
same variables and then start debugging with F5 (select the configuration
with the name of the sketch in the "Run and Debug" view):

    espmake32 BOARD=XIAO_ESP32S3 DEBUG_BUILD=1 vscode

Each session starts with a task named "<sketch> debug". It builds the
project when a source file has changed, flashes the board when the build
is newer than what was last flashed, and then starts OpenOCD. The program
is restarted and stops at `setup`. OpenOCD ends together with the session. Breakpoints, single stepping and
inspection of variables are then available. The chips have few hardware
breakpoints, two for ESP32 and ESP32-S3. An OpenOCD which is still running
from somewhere else must be stopped first, the task otherwise fails with
"Address already in use".

**From the command line**, use two terminals:

    espmake32 BOARD=XIAO_ESP32S3 DEBUG_BUILD=1 openocd
    espmake32 BOARD=XIAO_ESP32S3 DEBUG_BUILD=1 gdb

`gdb` connects to OpenOCD, which restarts the program, and sets a
breakpoint at `setup`. Enter `c` to run to that point.

The threads shown in the debugger are the CPU cores of the chip. The
sketch normally runs on the last core. `OPENOCD_RTOS=FreeRTOS` shows the
tasks of FreeRTOS as threads instead, but the first stop after OpenOCD has
been started is then reported in the wrong thread.

With several boards connected, OpenOCD uses the one of the upload port
when that is the built in USB of the chip. The serial monitor can be used
at the same time as the debugger.

## Crash analysis

The rule **crash** will enable you to paste the output of a program
crash for esp8266 or esp32. Explanatory reason and call stack traceback
will be listed with source file and line number for each call found.

## Compiler preprocessor

Sometimes it can be useful to see the actual full source file content
once all include files and macros have been expanded. The rule
**preproc** is available for this purpose. The path of the source file
to be analyzed is specified via the variable **SRC_FILE**. Example:

    espmake preproc SRC_FILE=my_file.ino

## Memory usage analysis

There are two rules which can be used for analyzing the memory usage of
a build.

**ram_usage** will show the names of the variables in ram together with
their size sorted in descending size order

**obj_info** will show the flash and RAM memory usage for each
individual object file. The different portions of the RAM usage will
also be shown. A listing is produced with columns for the different
values. The listing is formatted by space separated constant width
fields but this can be changed to tab separated instead by defining the
variable OBJ_INFO_FORM to 1. The listing is by default sorted by
descending RAM values but this can be also be changed by defining the
variable OBJ_INFO_SORT to a value between 0 and 4.

## Operating system specifics

makeEspArduino is intended to work completely on all the operating
systems specified above. All the required specific setting for the
actual operating system is stored in separate makefiles in the sub
director **/os**.

### Windows

makeEspArduino runs natively on Windows, in a normal command window. A
native GNU make is used together with the shell and the Unix commands
which are part of [Git for Windows](https://git-scm.com). Cygwin, MSYS2
or WSL are not needed, and Cygwin is no longer supported.

The install script, `install.cmd`, sets up everything. It requires Git
for Windows and Python, and installs them with `winget` if they are
missing. It downloads make and ccache and creates the commands `espmake` and
`espmake32`, which set the required path before make is started.

Things which are different on Windows:

-   All paths must be given with forward slashes, e.g.
    `SKETCH=C:/projects/blink/blink.ino`, and must not contain spaces
-   Serial ports have names like `COM5`
-   Temporary files, including the build directories, are stored in the
    directory `tmp` of the installation
-   Builds take considerably longer time than on Linux, as starting
    programs is slow on Windows
-   The Arduino package installation mode (`arduino-cli`) has not been
    tested on Windows. Use the cores of the install script


If your project has additional specific requirements you can add them
under conditional statements of **\$(OS)** in your project makefiles

## Troubleshooting

The targets **info** and **help** show the version of makeEspArduino and of
the selected ESP Arduino core. Use `VERBOSE=1` to see all executed commands.

| Message or problem | Cause and solution |
|---|---|
| `arduino-cli is required when ESP_ROOT is not specified` | Install arduino-cli, or set `ESP_ROOT` to a git checkout of the core |
| `arduino-cli could not resolve installed platform` | The platform for the chip is not installed in the Arduino package installation, or `CHIP` or `BOARD` is wrong. Check with `arduino-cli core list` and `arduino-cli board listall` |
| `Invalid board` | The name is not defined by the core. The complete name must be given, see `list_boards` |
| `No sketch specified or found` | Run the command in the sketch directory or specify `SKETCH`. Use `DEMO=1` to test the installation |
| `Upload port not found or defined` | No USB serial device was found, pyserial is not installed, or none of several connected boards has the chip type of the selected board. Specify `UPLOAD_PORT` |
| The upload fails with a permission error | The user must have access to the serial port, on Linux normally via the group `dialout` |
| `Build state has changed, doing a full rebuild` | A variable on the command line or a git version was changed since the last build. This is the intended behavior, see **IGNORE_STATE** |
| A source file in the sketch directory is not built | Source files are found via the header files which are included. Include a header file located in the same directory, or add the file to `LIBS` |
| Unexpected files are built, or symbols are defined several times | A header file name is matched by a file in an unrelated library. Check with `list_lib` and use `EXCLUDE_DIRS` |
| The build stopped working after an update of the ESP Arduino core | New versions of the cores sometimes require changes in makeEspArduino. Update makeEspArduino, and if that doesn't help, report an issue with the output from `info` |

## Release notes

The changes of each release, including what to consider when upgrading,
are described in [CHANGELOG.md](CHANGELOG.md).

## Testing

The script `test/run.sh` is used for verifying changes of makeEspArduino itself.

    test/run.sh scripts

tests the helper scripts with a set of small fixture files. It only requires
python3.

    test/run.sh build

builds the demo sketch and runs the make targets which don't require a
connected board. This is done for the Arduino package installations of
esp8266 and esp32, when available, and for the git checkouts specified via
the environment variables `ESP8266_ROOT` and `ESP32_ROOT`.

Both parts are run when no parameter is given.
