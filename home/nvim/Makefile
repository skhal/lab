# Copyright 2026 Samvel Khalatyan. All rights reserved.
#
# Use of this source code is governed by a BSD-style
# license that can be found in the LICENSE file.

# Flavor: FreeBSD

XDG_DATA_HOME ?= ${HOME}/.local/share
XDG_CONFIG_HOME ?= ${HOME}/.config

NVIM_PACK_PATH = ${XDG_DATA_HOME}/nvim/site/pack/core/opt
NVIM_PACK_LOCK = ${XDG_CONFIG_HOME}/nvim/nvim-pack-lock.json
NVIM_PACK_CONFIG = ${XDG_CONFIG_HOME}/nvim/lua/config/pack.lua

INSTALL_PATHS = after colors ftdetect lua

SOURCES = init.lua
INSTALL_TARGETS = ${SOURCES:S,^,${XDG_CONFIG_HOME}/nvim/,}

install: ${INSTALL_PATHS} ${NVIM_PACK_PATH} .PHONY

.ORDER: ${INSTALL_PATHS} ${NVIM_PACK_PATH}

${NVIM_PACK_LOCK}: ${.TARGET:T}
	@echo ".. install ${.TARGET}"; \
		install -l sa ${.TARGET:T} ${.TARGET:H}

${NVIM_PACK_PATH}: ${INSTALL_TARGETS} ${NVIM_PACK_LOCK} ${NVIM_PACK_CONFIG}
	@echo ".. install plugins to ${.TARGET}"; \
		nvim --headless +qa && \
			test -d ${.TARGET} && \
			touch ${.TARGET}

.for target in ${INSTALL_TARGETS}
${target}: ${.TARGET:T}
	@echo ".. install ${.TARGET:T} to ${.TARGET}"; \
		mkdir -p ${.TARGET:H}; \
		install -m 0644 ${.TARGET:T} ${.TARGET}
.endfor

.for target in ${INSTALL_PATHS}
${target}: .PHONY
	@${MAKE} -C ${.CURDIR}/${.TARGET} install
.endfor
