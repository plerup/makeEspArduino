#====================================================================================
# makeESPArduino
#
# A makefile for ESP8266 and ESP32 Arduino projects.
#
# License: LGPL 2.1
# General and full license information is available at:
#    https://github.com/plerup/makeEspArduino
#
# Copyright (c) 2016-2026 Peter Lerup. All rights reserved.
#
#====================================================================================

# On Windows a native make is used together with the shell and Unix commands of Git for Windows
ifeq ($(OS),Windows_NT)
  WINDOWS = 1
  SHELL := sh.exe
  # All paths are in Windows format (C:/...), stop the shell from converting arguments
  export MSYS_NO_PATHCONV = 1
  export MSYS2_ARG_CONV_EXCL = *
  EXE = .exe
endif

START_TIME := $(shell date +%s)
__THIS_FILE := $(abspath $(lastword $(MAKEFILE_LIST)))
__TOOLS_DIR := $(dir $(__THIS_FILE))tools
OS ?= $(shell uname -s)

# Include possible settings from the install script
-include $(dir $(__THIS_FILE))setup.mk

# Include possible operating-system-specific settings
-include $(dir $(__THIS_FILE))/os/$(OS).mk

# Include possible global user settings
CONFIG_ROOT ?= $(if $(XDG_CONFIG_HOME),$(XDG_CONFIG_HOME),$(HOME)/.config)
-include $(CONFIG_ROOT)/makeEspArduino/config.mk

# Include possible project-specific settings
-include $(firstword $(PROJ_CONF) $(dir $(SKETCH))config.mk)

# Freeze the configuration makefiles before generated include files are read.
# GNU make restarts after remaking an included makefile, so using MAKEFILE_LIST
# directly as a prerequisite of arduino.mk can cause it to be regenerated twice.
ARDUINO_CONFIG_MAKEFILES := $(MAKEFILE_LIST)

# Build threads; by default, use all available CPU cores
BUILD_THREADS ?= $(shell nproc)
MAKEFLAGS += -j $(BUILD_THREADS)

# Build verbosity; silent by default
ifndef VERBOSE
  MAKEFLAGS += --silent
endif

# Utility functions
uc = $(subst z,Z,$(subst y,Y,$(subst x,X,$(subst w,W,$(subst v,V,$(subst u,U,$(subst t,T,$(subst s,S,$(subst r,R,$(subst q,Q,$(subst p,P,$(subst o,O,$(subst n,N,$(subst m,M,$(subst l,L,$(subst k,K,$(subst j,J,$(subst i,I,$(subst h,H,$(subst g,G,$(subst f,F,$(subst e,E,$(subst d,D,$(subst c,C,$(subst b,B,$(subst a,A,$(1)))))))))))))))))))))))))))
lc = $(subst Z,z,$(subst Y,y,$(subst X,x,$(subst W,w,$(subst V,v,$(subst U,u,$(subst T,t,$(subst S,s,$(subst R,r,$(subst Q,q,$(subst P,p,$(subst O,o,$(subst N,n,$(subst M,m,$(subst L,l,$(subst K,k,$(subst J,j,$(subst I,i,$(subst H,h,$(subst G,g,$(subst F,f,$(subst E,e,$(subst D,d,$(subst C,c,$(subst B,b,$(subst A,a,$(1)))))))))))))))))))))))))))
git_description = $(shell git -C $(1) describe --tags --always --dirty 2>/dev/null || echo Unknown)
time_string = $(shell date +$(1))

# Version of makeEspArduino itself, available when installed as a git clone
MKESP_VERSION = $(call git_description,$(dir $(__THIS_FILE)))
find_files = $(shell find $2 | awk '/.*\.($1)$$/')

# ESP chip family
CHIP ?= esp8266
UC_CHIP := $(call uc,$(CHIP))
IS_ESP32 := $(if $(filter-out esp32,$(CHIP)),,1)

# Python interpreter used by helper tools
PYTHON ?= python3

# Serial flashing parameters
# If no port is specified, use the first USB serial device reported by pyserial.
# When several devices are found, and the port is to be used for flash
# operations, esptool is used for finding the first one which has the chip
# type of the selected board. This resets the probed boards and can be
# disabled with PROBE_PORT=0.
# The search is only done when the port is actually needed, and then only once.
PROBE_PORT_GOALS = upload flash upload_fs flash_fs run dump_flash dump_fs restore_flash erase_flash openocd build_flash debug_server
PROBE_PORT ?= $(if $(filter $(PROBE_PORT_GOALS),$(GOALS)),1,0)
FIND_UPLOAD_PORT = $(shell $(PYTHON) $(__TOOLS_DIR)/find_port.py $(if $(filter 1,$(PROBE_PORT)),--probe $(MCU) $(ESPTOOL_READ_MAC) $(ESPTOOL_BASE)))
UPLOAD_PORT ?= $(eval UPLOAD_PORT := $(FIND_UPLOAD_PORT))$(UPLOAD_PORT)

# Monitor definitions
MONITOR_SPEED ?= 115200
MONITOR_PORT ?= $(UPLOAD_PORT)
MONITOR_PAR ?= --rts=0 --dtr=0
MONITOR_COM ?= $(PYTHON) $(__TOOLS_DIR)/miniterm.py --exit-char 3 $(MONITOR_PAR) $(MONITOR_PORT) $(MONITOR_SPEED)

# OTA parameters
OTA_ADDR ?=
OTA_HPORT ?=
OTA_PORT ?= $(if $(IS_ESP32),3232,8266)
OTA_PWD ?=
OTA_ARGS = --progress --ip="$(OTA_ADDR)" --port="$(OTA_PORT)"
ifneq ($(OTA_HPORT),)
  OTA_ARGS += --host_port="$(OTA_HPORT)"
endif
ifneq ($(OTA_PWD),)
  OTA_ARGS += --auth="$(OTA_PWD)"
endif

# HTTP update parameters
HTTP_ADDR ?=
HTTP_URI ?= /update
HTTP_USR ?= user
HTTP_PWD ?= password
HTTP_OPT ?= --progress-bar -o /dev/null

# Build output directory
TMP_DIR ?= /tmp
BUILD_ROOT ?= $(TMP_DIR)/mkESP
BUILD_DIR ?= $(BUILD_ROOT)/$(MAIN_NAME)_$(BOARD)

# Filesystem and corresponding disk directories
FS_TYPE ?= littlefs
FS_TYPE_LC := $(call lc,$(FS_TYPE))
FS_TYPE_UC := $(call uc,$(FS_TYPE))
MK_FS_MATCH = mk$(FS_TYPE_LC)
FS_DIR ?= $(dir $(SKETCH))data

# Directory for data read from the device. Located outside the build
# directory so that it is not affected by clean or automatic rebuilds
DUMP_DIR ?= $(BUILD_ROOT)/dump/$(MAIN_NAME)_$(BOARD)
FS_DUMP_DIR ?= $(DUMP_DIR)/file_system
FS_DUMP_IMAGE ?= $(DUMP_DIR)/FS.bin

# Make the selected filesystem available to project code
BUILD_EXTRA_FLAGS += -DFS_$(FS_TYPE_UC)=1 -DFS_TYPE=\"$(FS_TYPE_LC)\"

# Optional ESP32 USB CDC serial output on boot override
ifneq ($(IS_ESP32),)
  ifneq ($(USB_CDC),)
    BUILD_EXTRA_FLAGS += -DARDUINO_USB_CDC_ON_BOOT=$(USB_CDC)
  endif
endif

# The default board must be known before resolving an installed platform with arduino-cli
BOARD ?= $(if $(IS_ESP32),esp32,generic)

# Use the core from the install script when no other location is specified
ifndef ESP_ROOT
  ifeq ($(INSTALL_DEFAULT),1)
    ifneq ($(wildcard $(INSTALL_ROOT)/$(CHIP)/cores/$(CHIP)),)
      ESP_ROOT := $(INSTALL_ROOT)/$(CHIP)
    endif
  endif
endif

# ESP Arduino directories
ifndef ESP_ROOT
  # For a Boards Manager installation, arduino-cli is the authority for both
  # the installed platform and all package-managed tool locations.
  ARDUINO_INSTALL := 1
  ARDUINO_CLI ?= $(shell command -v arduino-cli 2>/dev/null)
  ifeq ($(ARDUINO_CLI),)
    $(error arduino-cli is required when ESP_ROOT is not specified. Download from: https://arduino.github.io/arduino-cli/ )
  endif
  ARDUINO_FQBN ?= $(CHIP):$(CHIP):$(BOARD)
  ESP_ROOT := $(shell $(ARDUINO_CLI) board details -b '$(ARDUINO_FQBN)' --show-properties=expanded 2>/dev/null | sed -n 's/^runtime.platform.path=//p' | head -1)
  ifeq ($(ESP_ROOT),)
    $(error arduino-cli could not resolve installed platform $(ARDUINO_FQBN))
  endif

  # ARDUINO_ROOT is only used for sketchbook/library preferences, never for
  # discovering platform tools.
  ARDUINO_ROOT ?= $(HOME)/.arduino15
  ARDUINO_PREFS = $(wildcard $(ARDUINO_ROOT)/preferences.txt)
  ifeq ($(ARDUINO_PREFS),)
    ARDUINO_LIBS ?= $(ARDUINO_ROOT)/libraries $(HOME)/Arduino/libraries
  else
    ARDUINO_LIBS ?= $(shell grep -o "sketchbook.path=.*" $(ARDUINO_PREFS) 2>/dev/null | cut -f2- -d=)/libraries
  endif
  ESP_ARDUINO_VERSION := $(notdir $(ESP_ROOT))
else
  # Location defined; assume that it is a git clone
  ESP_ARDUINO_VERSION = $(call git_description,$(ESP_ROOT))
  MK_FS_PATH ?= $(lastword $(wildcard $(ESP_ROOT)/tools/$(MK_FS_MATCH)/$(MK_FS_MATCH)$(EXE)))
endif
ESP_ROOT := $(abspath $(ESP_ROOT))
ESP_LIBS = $(ESP_ROOT)/libraries
SDK_ROOT = $(ESP_ROOT)/tools/sdk
TOOLS_ROOT = $(ESP_ROOT)/tools

# Validate the selected ESP Arduino version
ifeq ($(wildcard $(ESP_ROOT)/cores/$(CHIP)),)
  $(error $(ESP_ROOT) is not a valid directory for $(CHIP))
endif

# For a git checkout the filesystem tool is local to the checkout. For a
# Boards Manager installation MK_FS_PATH is emitted by parse_arduino.py from
# arduino-cli's resolved runtime.tools.* properties.
ifeq ($(ARDUINO_INSTALL),)
  ifeq ($(wildcard $(MK_FS_PATH)),)
    $(error Invalid file system: "$(FS_TYPE)")
  endif
endif

# Validate the selected board
BOARD_OP = $(PYTHON) $(__TOOLS_DIR)/board_op.py $(ESP_ROOT)/boards.txt
ifeq ($(shell $(BOARD_OP) $(BOARD) check),)
  $(error Invalid board: $(BOARD))
endif

# ESPTOOL_FILE is emitted by parse_arduino.py from platform properties.
MCU ?= $(CHIP)
ESPTOOL ?= $(ESPTOOL_FILE)
ifeq ($(IS_ESP32),)
  # ESP8266 tools.esptool.cmd is the bundled Python interpreter. Use a small
  # wrapper to load the esptool and pyserial packages installed beside upload.py.
  ESPTOOL_BASE ?= $(ESPTOOL) -I $(__TOOLS_DIR)/esptool_wrap.py $(ESP_ROOT)/tools
else
  ESPTOOL_BASE ?= $(ESPTOOL)
endif
ESPTOOL_COM ?= $(ESPTOOL_BASE) --baud=$(UPLOAD_SPEED) --port $(UPLOAD_PORT) --chip $(MCU)

# Detect whether the specified goal involves building
GOALS := $(if $(MAKECMDGOALS),$(MAKECMDGOALS),all)
BUILDING := $(if $(filter $(GOALS), monitor list_boards list_flash_defs list_lwip set_git_version install help tools_dir preproc info),,1)

# Sketch (main program) selection
ifeq ($(BUILDING),)
  SKETCH = /dev/null
endif
ifdef DEMO
  SKETCH := $(if $(IS_ESP32),$(ESP_LIBS)/WiFi/examples/WiFiScan/WiFiScan.ino,$(ESP_LIBS)/ESP8266WiFi/examples/WiFiScan/WiFiScan.ino)
else
  SKETCH ?= $(wildcard *.ino *.pde)
endif
SKETCH := $(realpath $(wildcard $(SKETCH)))
ifeq ($(SKETCH),)
  $(error No sketch specified or found. Use "DEMO=1" for testing)
endif
ifeq ($(wildcard $(SKETCH)),)
  $(error Sketch $(SKETCH) not found)
endif
SRC_GIT_VERSION := $(call git_description,$(dir $(SKETCH)))

# Main output files
SKETCH_NAME := $(basename $(notdir $(SKETCH)))
MAIN_NAME ?= $(SKETCH_NAME)
MAIN_EXE ?= $(BUILD_DIR)/$(MAIN_NAME).bin
FS_IMAGE ?= $(BUILD_DIR)/FS.bin

# Build file extensions
OBJ_EXT = .o
DEP_EXT = .d

# Special tool definitions
OTA_TOOL ?= $(PYTHON) $(TOOLS_ROOT)/espota.py
HTTP_TOOL ?= curl

# Core source files
CORE_DIR = $(ESP_ROOT)/cores/$(CHIP)
CORE_SRC := $(call find_files,S|c|cpp,$(CORE_DIR))
# The core object files are kept in a directory of their own, with the same
# structure as the core. A project source file can thereby have the same name
# as a file in the core.
CORE_OBJ_DIR = $(BUILD_DIR)/core_obj
CORE_OBJ := $(patsubst $(CORE_DIR)/%,$(CORE_OBJ_DIR)/%$(OBJ_EXT),$(CORE_SRC))
CORE_LIB = $(BUILD_DIR)/arduino.ar
USER_OBJ_LIB = $(BUILD_DIR)/user_obj.ar

# Find project-specific source files and include directories
_LIBS = $(LIBS)
ifdef EXPAND_LIBS
  _LIBS := $(call find_files,S|c|cpp,$(_LIBS))
endif
SRC_LIST = $(BUILD_DIR)/src_list.mk
FIND_SRC_CMD = $(__TOOLS_DIR)/find_src.py
$(SRC_LIST): $(MAKEFILE_LIST) $(FIND_SRC_CMD) | $(BUILD_DIR)
	$(if $(BUILDING),echo "- Finding all involved files for the build ...",)
	CORE_INC_DIRS='$(CORE_DIR)' $(PYTHON) $(FIND_SRC_CMD) "$(EXCLUDE_DIRS)" "$(EXCLUDE_INC)" $(SKETCH) "$(realpath $(CUSTOM_LIBS))" "$(_LIBS)" $(ESP_LIBS) $(ARDUINO_LIBS) >$(SRC_LIST)

ifneq ($(MAKECMDGOALS),clean)
-include $(SRC_LIST)
endif

ifeq ($(suffix $(SKETCH)),.ino)
  # Use a sketch copy with the correct C++ extension
  SKETCH_CPP = $(BUILD_DIR)/$(notdir $(SKETCH)).cpp
  USER_SRC := $(subst $(SKETCH),$(SKETCH_CPP),$(USER_SRC))
endif

USER_OBJ := $(patsubst %,$(BUILD_DIR)/%$(OBJ_EXT),$(notdir $(USER_SRC)))
USER_DIRS := $(sort $(dir $(USER_SRC)))

# ESP8266 flash layout and ESP32 partition scheme
ifeq ($(IS_ESP32),)
  FLASH_DEF ?= $(shell $(BOARD_OP) $(BOARD) first_flash)
else
  PARTITION_SCHEME ?=
endif

# Use the first LwIPVariant definition for the board as the default
LWIP_VARIANT ?= $(shell $(BOARD_OP) $(BOARD) first_lwip)

# Handle possible state changes, e.g. Make command-line parameters or changed Git versions
# The variables given on the command line, as recorded by make itself
CMD_LINE ?= $(MAKEOVERRIDES)
CMD_LINE := $(CMD_LINE)
IGNORE_STATE ?= $(if $(BUILDING),,1)
ifeq ($(IGNORE_STATE),)
  STATE_LOG := $(BUILD_DIR)/state.txt
  STATE_INF := $(sort $(foreach par,$(CMD_LINE),$(if $(findstring =,$(par)),$(par),))) \
               $(SRC_GIT_VERSION) $(ESP_ARDUINO_VERSION)
  # Ignore changes of port, speed and dump parameters, they don't affect the build
  STATE_INF := $(filter-out UPLOAD_% PROBE_PORT=% FLASH_FILE=% DUMP_% FS_DUMP_% ESPTOOL_ALT=% GDB_% OPENOCD_% VS_CODE_DIR=% VSCODE_%,$(STATE_INF))
  PREV_STATE_INF := $(if $(wildcard $(STATE_LOG)),$(shell cat $(STATE_LOG)),$(STATE_INF))
  ifneq ($(PREV_STATE_INF),$(STATE_INF))
    $(info * Build state has changed, doing a full rebuild *)
    $(shell rm -rf "$(BUILD_DIR)")
  endif
  STATE_SAVE := $(shell mkdir -p $(BUILD_DIR) ; echo '$(STATE_INF)' >$(STATE_LOG))
endif

# Extract the actual build commands from the Arduino description files
ARDUINO_MK = $(BUILD_DIR)/arduino.mk
OS_NAME ?= linux
ARDUINO_DESC := $(sort $(wildcard $(ESP_ROOT)/*.txt))

# Boards Manager installations must provide the complete resolved board/property
# set from arduino-cli, but keep property references unexpanded so makeEspArduino
# overrides (F_CPU, FLASH_MODE, etc.) can still propagate through the recipes.
# Git checkouts do not use this file.
ARDUINO_CLI_PROPERTIES :=
ifneq ($(ARDUINO_INSTALL),)
  ARDUINO_CLI_PROPERTIES := $(BUILD_DIR)/arduino-cli.properties

$(ARDUINO_CLI_PROPERTIES): | $(BUILD_DIR)
	$(if $(BUILDING),echo "- Resolving Arduino platform properties ...",)
	@tmp="$@.tmp"; rm -f "$$tmp"; \
	$(ARDUINO_CLI) board details -b '$(ARDUINO_FQBN)' --show-properties=unexpanded >"$$tmp" || { \
	  rm -f "$$tmp"; \
	  echo "* arduino-cli failed to resolve $(ARDUINO_FQBN)" >&2; \
	  exit 1; \
	}; \
	mv "$$tmp" "$@"
endif

$(ARDUINO_MK): $(ARDUINO_DESC) $(ARDUINO_CLI_PROPERTIES) $(ARDUINO_CONFIG_MAKEFILES) $(__TOOLS_DIR)/parse_arduino.py | $(BUILD_DIR)
	$(if $(BUILDING),echo "- Parsing Arduino configuration files ...",)
	ARDUINO_CLI_PROPERTIES='$(ARDUINO_CLI_PROPERTIES)' MK_FS_MATCH='$(MK_FS_MATCH)' $(PYTHON) $(__TOOLS_DIR)/parse_arduino.py '$(ESP_ROOT)' $(BOARD) '$(FLASH_DEF)' '$(PARTITION_SCHEME)' '$(OS_NAME)' '$(LWIP_VARIANT)' $(ARDUINO_EXTRA_DESC) $(ARDUINO_DESC) >$(ARDUINO_MK)

ifneq ($(MAKECMDGOALS),clean)
-include $(ARDUINO_MK)
endif

# Compilation directories and paths
INCLUDE_DIRS += $(CORE_DIR) $(ESP_ROOT)/variants/$(INCLUDE_VARIANT) $(BUILD_DIR)
C_INCLUDES := $(foreach dir,$(INCLUDE_DIRS) $(USER_INC_DIRS),-I$(dir))
VPATH += $(USER_DIRS)

# Automatically generated build-information source file
# Makes the build date and Git descriptions at the time of the actual build
# available as string constants in the program
BUILD_INFO_H = $(BUILD_DIR)/buildinfo.h
BUILD_INFO_CPP = $(BUILD_DIR)/buildinfo.c++
BUILD_INFO_OBJ = $(BUILD_INFO_CPP)$(OBJ_EXT)
BUILD_DATE = $(call time_string,"%Y-%m-%d")
BUILD_TIME = $(call time_string,"%H:%M:%S")

$(BUILD_INFO_H): | $(BUILD_DIR)
	@echo "typedef struct { const char *date, *time, *src_version, *env_version; } _tBuildInfo; extern _tBuildInfo _BuildInfo;" >$@

# Use ccache if it is available and not explicitly disabled (USE_CCACHE=0)
USE_CCACHE ?= $(if $(shell command -v ccache 2>/dev/null),1,0)
ifeq ($(USE_CCACHE),1)
  C_COM_PREFIX = ccache
  CPP_COM_PREFIX = $(C_COM_PREFIX)
endif

# Generated header files
GEN_H_FILES += $(BUILD_INFO_H)

# Special handling needed for esp32 build_opt.h
ifneq ($(IS_ESP32),)
BUILD_OPT_NAME = build_opt.h
BUILD_OPT_SRC = $(wildcard $(dir $(SKETCH))$(BUILD_OPT_NAME))
BUILD_OPT_DST = $(BUILD_DIR)/$(BUILD_OPT_NAME)
GEN_H_FILES += $(BUILD_OPT_DST)
$(BUILD_OPT_DST): $(BUILD_OPT_SRC) | $(BUILD_DIR)
	$(if $(BUILD_OPT_SRC),cp $(BUILD_OPT_SRC) $@,: >$@)
	touch $(BUILD_DIR)/file_opts
endif

# Build output root directory
$(BUILD_DIR):
	mkdir -p $(BUILD_DIR)

# Create a C++ file from the sketch
$(SKETCH_CPP): $(SKETCH)
	echo "#include <Arduino.h>" >$@
	cat $(abspath $<) >>$@

# Build rules for the different source file types
$(BUILD_DIR)/%.cpp$(OBJ_EXT): %.cpp $(ARDUINO_MK) | $(GEN_H_FILES)
	@echo  $(<F)
	$(CPP_COM) $(CPP_EXTRA) $($(<F)_CFLAGS) $(abspath $<) -o $@

$(BUILD_DIR)/%.c$(OBJ_EXT): %.c $(ARDUINO_MK) | $(GEN_H_FILES)
	@echo  $(<F)
	$(C_COM) $(C_EXTRA) $($(<F)_CFLAGS) $(abspath $<) -o $@

$(BUILD_DIR)/%.S$(OBJ_EXT): %.S $(ARDUINO_MK) | $(GEN_H_FILES)
	@echo  $(<F)
	$(S_COM) $(S_EXTRA) $(abspath $<) -o $@

# The same rules for the files of the core
$(CORE_OBJ_DIR)/%.cpp$(OBJ_EXT): $(CORE_DIR)/%.cpp $(ARDUINO_MK) | $(GEN_H_FILES)
	@echo  $(<F)
	@mkdir -p $(@D)
	$(CPP_COM) $(CPP_EXTRA) $($(<F)_CFLAGS) $< -o $@

$(CORE_OBJ_DIR)/%.c$(OBJ_EXT): $(CORE_DIR)/%.c $(ARDUINO_MK) | $(GEN_H_FILES)
	@echo  $(<F)
	@mkdir -p $(@D)
	$(C_COM) $(C_EXTRA) $($(<F)_CFLAGS) $< -o $@

$(CORE_OBJ_DIR)/%.S$(OBJ_EXT): $(CORE_DIR)/%.S $(ARDUINO_MK) | $(GEN_H_FILES)
	@echo  $(<F)
	@mkdir -p $(@D)
	$(S_COM) $(S_EXTRA) $< -o $@

# List of object files for an archive command: archive, files
ifdef WINDOWS
  # The shell of Git for Windows cuts command lines at about 8100 characters without
  # an error. The names of the object files are therefore given in a file
  obj_list = $(file >$(1).rsp,$(2))@$(1).rsp
else
  obj_list = $(2)
endif

$(CORE_LIB): $(CORE_OBJ)
	@echo Creating core archive
	rm -f $@
	$(CORE_LIB_COM) $(call obj_list,$@,$^)

$(USER_OBJ_LIB): $(USER_OBJ)
	@echo Creating object archive
	rm -f $@
	$(LIB_COM) $@ $(call obj_list,$@,$^)

# Possible user-specific additional Make rules
ifdef USER_RULES
include $(USER_RULES)
endif

# ESP8266 historically benefits from linking user objects through an archive.
# ESP32 follows the Arduino core and links user object files directly.
ifeq ($(IS_ESP32),)
  USER_OBJ_DEP = $(if $(NO_USER_OBJ_LIB),$(USER_OBJ),$(USER_OBJ_LIB))
else
  USER_OBJ_DEP = $(USER_OBJ)
endif

# Linking the executable
$(MAIN_EXE): $(CORE_LIB) $(USER_LIBS) $(USER_OBJ_DEP)
	@echo Linking $(MAIN_EXE)
	$(PRELINK)
	@echo "  Versions: $(SRC_GIT_VERSION), $(ESP_ARDUINO_VERSION)"
	@echo 	'#include <buildinfo.h>' >$(BUILD_INFO_CPP)
	@echo '_tBuildInfo _BuildInfo = {"$(BUILD_DATE)","$(BUILD_TIME)","$(SRC_GIT_VERSION)","$(ESP_ARDUINO_VERSION)"};' >>$(BUILD_INFO_CPP)
	$(CPP_COM) $(BUILD_INFO_CPP) -o $(BUILD_INFO_OBJ)
	$(LD_COM) $(LD_EXTRA)
	$(GEN_PART_COM)
	$(OBJCOPY)
	$(SIZE_COM) | $(PYTHON) $(__TOOLS_DIR)/mem_use.py "$(MEM_FLASH)" "$(MEM_RAM)"
ifneq ($(LWIP_INFO),)
	@printf "LwIPVariant: $(LWIP_INFO)\n"
endif
ifneq ($(FLASH_INFO),)
	@printf "Flash layout: $(FLASH_INFO)\n\n"
endif
ifneq ($(PARTITION_INFO),)
	@printf "Partition scheme: $(PARTITION_INFO)\n\n"
endif
	@echo "Build complete. Elapsed time: $$(( $$(date +%s) - $(START_TIME) )) seconds"
	@echo

# Flashing operations
CHECK_PORT = $(if $(UPLOAD_PORT),\
                   @echo === Using upload port: $(UPLOAD_PORT) @ $(UPLOAD_SPEED),\
                   @echo "*** Upload port not found or defined" && exit 1)
upload flash: all
	$(CHECK_PORT)
	$(UPLOAD_COM)
	@touch $(LAST_FLASH)

# Build, and flash when the build is later than what was last flashed from this build directory
LAST_FLASH = $(BUILD_DIR)/last_flash
flash_needed = $(shell { [ ! -f "$(LAST_FLASH)" ] || [ "$(MAIN_EXE)" -nt "$(LAST_FLASH)" ]; } && echo 1)
build_flash: all
	$(if $(flash_needed),$(CHECK_PORT),@echo "- The current build has already been flashed")
	$(if $(flash_needed),$(UPLOAD_COM))
	$(if $(flash_needed),@touch $(LAST_FLASH))

ota: all
ifeq ($(OTA_ADDR),)
	@echo == Error: Address of device must be specified via OTA_ADDR
	exit 1
endif
	$(OTA_PRE_COM)
	$(OTA_TOOL) $(OTA_ARGS) --file="$(MAIN_EXE)"

http: all
ifeq ($(HTTP_ADDR),)
	@echo == Error: Address of device must be specified via HTTP_ADDR
	exit 1
endif
	$(HTTP_TOOL) $(HTTP_OPT) -F image=@$(MAIN_EXE) --user $(HTTP_USR):$(HTTP_PWD) http://$(HTTP_ADDR)$(HTTP_URI)
	@echo "\n"

$(FS_IMAGE): prebuild $(ARDUINO_MK) $(shell find $(FS_DIR)/ 2>/dev/null)
	@if [ -z "$(FS_SIZE)" ]; then \
	  echo "== Error: No filesystem partition is available"; \
	  exit 1; \
	fi
	@echo Generating filesystem image: $(FS_IMAGE)
	$(MK_FS_COM)

fs: $(FS_IMAGE)

upload_fs flash_fs: $(FS_IMAGE)
	$(CHECK_PORT)
	@echo Flashing filesystem image to $(call dump_hex,$(FS_START)): $(FS_IMAGE)
	$(ESPTOOL_COM) $(ESPTOOL_RESET) $(ESPTOOL_WRITE_FLASH) $(FS_START) $(FS_IMAGE)

ota_fs: $(FS_IMAGE)
ifeq ($(OTA_ADDR),)
	@echo == Error: Address of device must be specified via OTA_ADDR
	exit 1
endif
	$(OTA_TOOL) $(OTA_ARGS) --spiffs --file="$(FS_IMAGE)"

run: flash
	$(MONITOR_COM)

monitor:
	$(if $(MONITOR_PORT),,@echo "*** Monitor port not found or defined" && exit 1)
	$(MONITOR_COM)

FLASH_FILE ?= $(DUMP_DIR)/esp_flash.bin
DUMP_ADDR ?= 0

# ESP8266 cores use the traditional underscore command names. Current ESP32
# tool packages use esptool v5 with hyphenated command names.
ifeq ($(IS_ESP32),)
  DUMP_SIZE ?= $(shell $(PYTHON) $(__TOOLS_DIR)/size_conv.py bytes '$(FLASH_DEF)')
  ESPTOOL_READ_FLASH = read_flash
  ESPTOOL_WRITE_FLASH = write_flash
  ESPTOOL_ERASE_FLASH = erase_flash
  ESPTOOL_READ_MAC = read_mac
  ESPTOOL_RESET = $(UPLOAD_RESET)
else
  DUMP_SIZE ?= ALL
  ESPTOOL_READ_FLASH = read-flash
  ESPTOOL_WRITE_FLASH = write-flash
  ESPTOOL_ERASE_FLASH = erase-flash
  ESPTOOL_READ_MAC = read-mac
  # esptool v5 uses hyphenated reset-mode values.
  ESPTOOL_RESET = $(subst _,-,$(UPLOAD_RESET))
endif

# Read flash memory: address, size, file
# The stub flasher of esptool 5.3.1 can fail when reading via the built in USB of the
# ESP32 chips. The read is then repeated with a later esptool when one is installed
# in the Python environment and otherwise without the stub, which is much slower.
ESPTOOL_ALT ?= $(PYTHON) -m esptool
read_flash = $(ESPTOOL_COM) $(ESPTOOL_READ_FLASH) $(1) $(2) $(3)$(if $(IS_ESP32), || \
  { if $(ESPTOOL_ALT) version >/dev/null 2>&1; then \
      echo "== Read failed. Trying again with $(ESPTOOL_ALT)"; \
      $(ESPTOOL_ALT) --baud=$(UPLOAD_SPEED) --port $(UPLOAD_PORT) --chip $(MCU) $(ESPTOOL_READ_FLASH) $(1) $(2) $(3); \
    else \
      echo "== Read failed. Trying again without the stub flasher which is slower"; \
      $(ESPTOOL_COM) --no-stub $(ESPTOOL_READ_FLASH) $(1) $(2) $(3); \
    fi; })

# Format dump address/size for display. Numeric values are shown in hexadecimal;
# ALL remains unchanged.
dump_hex = $(shell $(PYTHON) $(__TOOLS_DIR)/size_conv.py hex '$(1)')

dump_flash:
	$(CHECK_PORT)
	@echo Dumping flash memory from $(call dump_hex,$(DUMP_ADDR)), size $(call dump_hex,$(DUMP_SIZE)), to: $(FLASH_FILE)
	mkdir -p $(dir $(FLASH_FILE))
	$(call read_flash,$(DUMP_ADDR),$(DUMP_SIZE),$(FLASH_FILE))

dump_fs: prebuild
	$(CHECK_PORT)
	@if [ -z "$(FS_START)" ] || [ -z "$(FS_SIZE)" ]; then \
	  echo "== Error: No filesystem partition is available"; \
	  exit 1; \
	fi
	@echo Dumping filesystem from $(call dump_hex,$(FS_START)), size $(call dump_hex,$(FS_SIZE)), to: $(FS_DUMP_DIR)
	rm -rf $(FS_DUMP_DIR)
	mkdir -p $(FS_DUMP_DIR) $(dir $(FS_DUMP_IMAGE))
	$(call read_flash,$(FS_START),$(FS_SIZE),$(FS_DUMP_IMAGE))
	@echo
	@echo == Files ==
	$(EXTRACT_FS_COM)

restore_flash:
	$(CHECK_PORT)
	@echo Restoring flash memory to $(call dump_hex,$(DUMP_ADDR)) from file: $(FLASH_FILE)
	$(ESPTOOL_COM) $(ESPTOOL_RESET) $(ESPTOOL_WRITE_FLASH) $(DUMP_ADDR) $(FLASH_FILE)

erase_flash:
	$(CHECK_PORT)
	$(ESPTOOL_COM) $(ESPTOOL_ERASE_FLASH)

# Build a library instead of an executable
LIB_OUT_FILE ?= $(BUILD_DIR)/$(MAIN_NAME).a
.PHONY: lib
lib: $(LIB_OUT_FILE)
$(LIB_OUT_FILE): $(filter-out $(BUILD_DIR)/$(MAIN_NAME).cpp$(OBJ_EXT),$(USER_OBJ))
	@echo Building library $(LIB_OUT_FILE)
	rm -f $(LIB_OUT_FILE)
	$(LIB_COM) $(LIB_OUT_FILE) $(call obj_list,$@,$^)

# Miscellaneous operations
clean:
	@echo Removing all build files
	rm -rf "$(BUILD_DIR)" $(FILES_TO_CLEAN)

list_boards:
	$(BOARD_OP) $(BOARD) list_names

list_lib: $(SRC_LIST)
	@: $(info ===== Include directories =====) $(foreach f,$(USER_INC_DIRS),$(info $(f))) \
	   $(info ===== Source files =====) $(foreach f,$(USER_SRC),$(info $(f)))

list_flash_defs:
ifeq ($(IS_ESP32),)
	$(BOARD_OP) $(BOARD) list_flash
else
	@echo "FLASH_DEF is only used for ESP8266; use PARTITION_SCHEME for ESP32"
endif

list_lwip:
	$(BOARD_OP) $(BOARD) list_lwip

# Update the Git version of the ESP Arduino repository
set_git_version:
ifeq ($(REQ_GIT_VERSION),)
	@echo == Error: Version tag must be specified with REQ_GIT_VERSION
	exit 1
endif
	@echo == Setting $(ESP_ROOT) to $(REQ_GIT_VERSION) ...
	git -C $(ESP_ROOT) checkout -fq --recurse-submodules $(REQ_GIT_VERSION)
	git -C $(ESP_ROOT) clean -fdxq -f
	git -C $(ESP_ROOT) submodule update --init
	git -C $(ESP_ROOT) submodule foreach -q --recursive git clean -xfd
	cd $(ESP_ROOT)/tools; ./get.py $(if $(IS_ESP32),,-q)

# Generate a Visual Studio Code configuration and launch VS Code
BIN_DIR = /usr/local/bin
_MAKE_COM = make -f $(__THIS_FILE) ESP_ROOT=$(ESP_ROOT)
ifeq ($(CHIP),esp32)
  _MAKE_COM += CHIP=esp32
	_SCRIPT = espmake32
else
  _SCRIPT = espmake
endif
# The variables of the command line are also used when building from the editor.
# On Windows make can only be started via the command of the install script.
VSCODE_MAKE_COM ?= $(if $(MKESP_COMMAND),$(MKESP_COMMAND),$(_MAKE_COM))
VSCODE_MAKE_PAR ?= $(strip $(filter-out ESP_ROOT=% CHIP=% VS_CODE_DIR=% VSCODE_%,$(CMD_LINE)))
vscode: $(ARDUINO_MK)
	$(PYTHON) $(__TOOLS_DIR)/vscode.py -n $(MAIN_NAME) -m "$(VSCODE_MAKE_COM) $(VSCODE_MAKE_PAR)" -w "$(VS_CODE_DIR)" -i "$(VSCODE_INC_EXTRA)" -p "$(VSCODE_PROJ_NAME)" \
	  $(if $(OPENOCD_FILE),-g "$(GDB_FILE)" -e "$(MAIN_ELF)" -r "$(GDB_PORT)") $(CPP_COM)

# Debugging with gdb and OpenOCD via JTAG, for ESP32 only. The commands are defined by the core.
# Build and flash with DEBUG_BUILD=1 to get code which is suitable for debugging.
MAIN_ELF = $(BUILD_DIR)/$(MAIN_NAME).elf
GDB_PORT ?= 3333
# With several boards connected, the one of the upload port is selected when it has JTAG via USB
OPENOCD_SERIAL ?= $(shell $(PYTHON) $(__TOOLS_DIR)/find_port.py --serial $(UPLOAD_PORT))
# The program is restarted and halted by OpenOCD when gdb connects. A reset from gdb after
# the connection changes the threads, and that is not handled by the debugger of VS Code.
# The handler of the OpenOCD scripts must be kept, it masks interrupts when stepping among other things
OPENOCD_ATTACH ?= -c "foreach t [target names] { \$$t configure -event gdb-attach [concat [\$$t cget -event gdb-attach] {; reset halt}] }"
# The CPU cores are shown as the threads. With the tasks of FreeRTOS as threads (OPENOCD_RTOS=FreeRTOS),
# the first stop after the start of OpenOCD is reported for the wrong thread.
OPENOCD_RTOS ?= hwthread
OPENOCD_COM ?= $(OPENOCD_FILE) -s $(OPENOCD_SCRIPTS) $(if $(OPENOCD_RTOS),-c "set ESP_RTOS $(OPENOCD_RTOS)") -f $(OPENOCD_CFG) $(if $(OPENOCD_SERIAL),-c "adapter serial $(OPENOCD_SERIAL)") $(OPENOCD_ATTACH)
GDB_INIT ?= -ex "target remote :$(GDB_PORT)" $(if $(findstring xtensa,$(GDB_FILE)),-ex "set remote hardware-watchpoint-limit 2") \
  -ex "maintenance flush register-cache" -ex "thb setup"
GDB_COM ?= $(GDB_FILE) $(GDB_INIT) $(MAIN_ELF)
check_debug = $(if $(OPENOCD_FILE),,$(error Debugging is not available for this chip or version of the core))

openocd: $(ARDUINO_MK)
	$(call check_debug)
	$(OPENOCD_COM)

# What the debugging in Visual Studio Code starts for each session: build, flash when
# required and then OpenOCD, which here ends when gdb disconnects.
OPENOCD_DETACH ?= -c "foreach t [target names] { \$$t configure -event gdb-detach { catch { resume }; shutdown } }"
debug_server: build_flash
	$(call check_debug)
	$(OPENOCD_COM) $(OPENOCD_DETACH)

gdb: all
	$(call check_debug)
	$(GDB_COM)

# Create a shortcut command for running this file
.PHONY: install
install:
	@echo Creating command \"$(_SCRIPT)\" in $(BIN_DIR)
	sudo sh -c 'echo $(_MAKE_COM) "\"\$$@\"" >$(BIN_DIR)/$(_SCRIPT)'
	sudo chmod +x $(BIN_DIR)/$(_SCRIPT)

# Return the tools directory path (intended for locating vscode.py from other makefiles)
tools_dir:
	@echo $(__TOOLS_DIR)

# Toolchain binaries are located beside the C compiler resolved from the
# platform properties. This works for both git checkouts and package installs.
TOOL_PREFIX = $(patsubst %gcc,%,$(CC_FILE))

# Show RAM usage per variable
ram_usage: $(MAIN_EXE)
	"$(TOOL_PREFIX)gcc-nm" -Clrtd --size-sort $(BUILD_DIR)/$(MAIN_NAME).elf | grep -i ' [b] '

# Show RAM and flash usage per object file used in the build
OBJ_INFO_FORM ?= 0
OBJ_INFO_SORT ?= 1
obj_info: $(MAIN_EXE)
	$(PYTHON) $(__TOOLS_DIR)/obj_info.py "$(TOOL_PREFIX)size" "$(OBJ_INFO_FORM)" "$(OBJ_INFO_SORT)" $(BUILD_DIR)/*.o $(CORE_OBJ)

# Analyze a crash log
crash: $(MAIN_EXE)
	$(PYTHON) $(__TOOLS_DIR)/crash_tool.py "$(TOOL_PREFIX)addr2line" $(BUILD_DIR)/$(MAIN_NAME).elf

# Run the compiler preprocessor to get the fully expanded source for a file
preproc:
ifeq ($(SRC_FILE),)
	$(error SRC_FILE must be defined)
endif
	$(CPP_COM) -E $(SRC_FILE)

# Main default rule: build the executable
.PHONY: all
all: $(BUILD_DIR) $(ARDUINO_MK) prebuild $(MAIN_EXE)

# Prebuild is currently mandatory only for ESP32
USE_PREBUILD ?= $(if $(IS_ESP32),1,)
prebuild:
ifneq ($(USE_PREBUILD),)
	$(PREBUILD)
endif

help: $(ARDUINO_MK)
	@echo
	@echo "Generic makefile for building Arduino esp8266 and esp32 projects"
	@echo "Version: $(MKESP_VERSION)"
	@echo "This file can either be used directly or included from another makefile"
	@echo ""
	@echo "The following targets are available:"
	@echo "  all                  (default) Build the project application"
	@echo "  clean                Remove all intermediate build files"
	@echo "  lib                  Build a library with all involved object files"
	@echo "  flash                Build and flash the project application"
	@echo "  build_flash          Build, and flash only when the build has changed"
	@echo "  flash_fs             Build and flash the file system (when applicable)"
	@echo "  ota                  Build and flash via OTA"
	@echo "                         Params: OTA_ADDR, OTA_HPORT, OTA_PORT and OTA_PWD"
	@echo "  ota_fs               Build and flash the file system via OTA"
	@echo "  http                 Build and flash via HTTP (curl)"
	@echo "                         Params: HTTP_ADDR, HTTP_URI, HTTP_PWD and HTTP_USR"
	@echo "  dump_flash           Dump flash memory to a binary file"
	@echo "                         Params: FLASH_FILE, DUMP_ADDR and DUMP_SIZE"
	@echo "                         Defaults: DUMP_ADDR=$(DUMP_ADDR), DUMP_SIZE=$(DUMP_SIZE)"
	@echo "  restore_flash        Restore flash memory from a binary dump file"
	@echo "                         Params: FLASH_FILE and DUMP_ADDR"
	@echo "  dump_fs              Dump and extract the filesystem from flash"
	@echo "                         Params: FS_DUMP_DIR"
	@echo "  erase_flash          Erase the whole flash (use with care!)"
	@echo "  list_lib             Show a list of used source files and include directories"
	@echo "  set_git_version      Set the ESP Arduino Git repository to the tag version"
	@echo "                         specified with REQ_GIT_VERSION"
	@echo "  install              Create the commands \"espmake\" and \"espmake32\""
	@echo "  vscode               Create config file for Visual Studio Code and launch"
	@echo "  openocd              Start OpenOCD for debugging via JTAG (ESP32)"
	@echo "  gdb                  Start gdb and connect to OpenOCD (ESP32)"
	@echo "                         Build and flash with DEBUG_BUILD=1 for debugging"
	@echo "  ram_usage            Show global variables RAM usage"
	@echo "  obj_info             Show memory usage per object file"
	@echo "  monitor              Start serial monitor on the upload port"
	@echo "  run                  Build flash and start serial monitor"
	@echo "  crash                Analyze stack trace from a crash"
	@echo "  preproc              Run compiler preprocessor on source file"
	@echo "                         specified via SRC_FILE"
	@echo "  list_boards          Show list of boards from the Arduino core"
	@echo "  info                 Show the location and version of the selected ESP Arduino core"
	@echo "Configurable parameters:"
	@echo "  SKETCH               Main source file"
	@echo "                         If not specified the first sketch in current"
	@echo "                         directory will be used."
	@echo "  LIBS                 Use this variable to declare additional directories"
	@echo "                         and/or files which should be included in the build"
	@echo "  CHIP                 Set to esp8266 or esp32. Default: '$(CHIP)'"
	@echo "  BOARD                Name of the target board. Default: '$(BOARD)'"
	@echo "                         Use 'list_boards' to get list of available ones"
ifeq ($(IS_ESP32),)
	@echo "  FLASH_DEF            ESP8266 flash layout. Default: '$(FLASH_DEF)'"
	@echo "                         Use 'list_flash_defs' to show available layouts"
else
	@echo "  PARTITION_SCHEME     ESP32 partition scheme"
	@echo "                         Empty means use the board/core default"
endif
	@echo "  BUILD_DIR            Directory for intermediate build files."
	@echo "                         Default '$(BUILD_DIR)'"
	@echo "  BUILD_EXTRA_FLAGS    Additional parameters for the compilation commands"
ifeq ($(IS_ESP32),1)
	@echo "  USB_CDC              Enable USB CDC serial output on boot (0 or 1)"
	@echo "                         Default: board/core configuration"
endif
	@echo "  COMP_WARNINGS        Compilation warning options. Default: $(COMP_WARNINGS)"
	@echo "  FS_TYPE              Filesystem type. Default: $(FS_TYPE)"
	@echo "  FS_DIR               Filesystem root directory"
	@echo "  FS_DUMP_DIR          Directory used by dump_fs"
	@echo "                         Default: $(FS_DUMP_DIR)"
	@echo "  UPLOAD_PORT          Serial flashing port name. Default: '$(UPLOAD_PORT)'"
	@echo "  PROBE_PORT           Set to 0 to disable the search for a port with the"
	@echo "                         right chip type when several ports are found"
	@echo "  UPLOAD_SPEED         Serial flashing baud rate. Default: '$(UPLOAD_SPEED)'"
	@echo "  MONITOR_SPEED        Baud rate for the monitor. Default: '$(MONITOR_SPEED)'"
	@echo "  FLASH_FILE           Binary file for dump and restore flash operations"
	@echo "                         Default: '$(FLASH_FILE)'"
	@echo "  DUMP_ADDR            Start address for dump and restore"
	@echo "                         Default: $(DUMP_ADDR)"
	@echo "  DUMP_SIZE            Dump size in bytes, hex, k/M suffix, or ALL"
	@echo "                         Default: $(DUMP_SIZE)"
	@echo "  LWIP_VARIANT         Use specified variant of the lwip library when applicable"
	@echo "                         Use 'list_lwip' to get list of available ones"
	@echo "                         Default: $(LWIP_VARIANT) ($(LWIP_INFO))"
	@echo "  VERBOSE              Set to 1 to get full printout of the build"
	@echo "  BUILD_THREADS        Number of parallel build threads"
	@echo "                         Default: Maximum possible, based on number of CPUs"
	@echo "  USE_CCACHE           Set to 0 to disable ccache when it is available"
ifeq ($(IS_ESP32),)
	@echo "  NO_USER_OBJ_LIB      Set to 1 to link ESP8266 user objects directly"
endif
	@echo

# Show installation information
info:
	echo == Build info
	echo "  makeEspArduino: $(MKESP_VERSION)"
	echo "  CHIP:        $(CHIP)"
	echo "  MCU:         $(MCU)"
	echo "  ESP_ROOT:    $(ESP_ROOT)"
	echo "  Version:     $(ESP_ARDUINO_VERSION)"
	echo "  Threads:     $(BUILD_THREADS)"
	echo "  Upload port: $(UPLOAD_PORT)"

# Include all available dependencies from the previous compilation
-include $(wildcard $(BUILD_DIR)/*$(DEP_EXT)) $(CORE_OBJ:$(OBJ_EXT)=$(DEP_EXT))

DEFAULT_GOAL ?= all
.DEFAULT_GOAL := $(DEFAULT_GOAL)

