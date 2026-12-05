# Copyright 2026 Samvel Khalatyan. All rights reserved.
#
# Use of this source code is governed by a BSD-style
# license that can be found in the LICENSE file.

# Flavor: FreeBSD

XDG_CONFIG_HOME ?= ${HOME}/.config
NVIM_CONFIG_PATH = ${XDG_CONFIG_HOME}/nvim
TARGET_PATH = ${NVIM_CONFIG_PATH}/lua/${.CURDIR:T}

SOURCES = ${find . -maxdepth 1 -type f -name \*.lua:L:sh:S,./,,}
INSTALL_TARGETS = ${SOURCES:S,^,${TARGET_PATH}/,}

INSTALL_PATHS = location_list

install: ${INSTALL_PATHS} ${INSTALL_TARGETS} .PHONY

.for target in ${INSTALL_PATHS}
${target}: .PHONY
	@${MAKE} -C ${.CURDIR}/${.TARGET} install
.endfor

.for target in ${INSTALL_TARGETS}
${target}: ${.TARGET:T}
	@echo ".. install ${.TARGET:T} to ${.TARGET}"; \
		mkdir -p ${.TARGET:H}; \
		install -m 0644 ${.TARGET:T} ${.TARGET}
.endfor
