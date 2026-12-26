#====================================================================================
# Windows_NT.mk
#
# Specific settings for Windows, with a native make and Git for Windows
#
# This file is part of makeESPArduino
# License: LGPL 2.1
# General and full license information is available at:
#    https://github.com/plerup/makeEspArduino
#
# Copyright (c) 2021-2026 Peter Lerup. All rights reserved.
#
#====================================================================================

USER_HOME := $(subst \,/,$(USERPROFILE))
LOCAL_APP_DATA := $(subst \,/,$(LOCALAPPDATA))
CONFIG_ROOT ?= $(LOCAL_APP_DATA)
ARDUINO_ROOT ?= $(LOCAL_APP_DATA)/Arduino15
OS_NAME = windows
# Make and the shell have different opinions of where /tmp is
TMP_DIR ?= $(if $(INSTALL_ROOT),$(INSTALL_ROOT)/tmp,$(subst \,/,$(LOCAL_APP_DATA))/Temp)
# The command python3 is normally only a link to the Microsoft Store
PYTHON ?= python
BUILD_THREADS ?= $(NUMBER_OF_PROCESSORS)
