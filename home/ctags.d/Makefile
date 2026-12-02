# Copyright 2026 Samvel Khalatyan. All rights reserved.
#
# Use of this source code is governed by a BSD-style
# license that can be found in the LICENSE file.

#
# Flavor: FreeBSD

CTAGS_D_PATH = ${HOME}/.ctags.d
SOURCES = ${find . -maxdepth 1 -type f -name \*.ctags:L:sh:S,./,,}
INSTALL_TARGETS = ${SOURCES:S,^,${CTAGS_D_PATH}/,}

install: ${INSTALL_TARGETS} .PHONY

SOURCE = ${.TARGET:T}

INSTALL_TARGET: .NOTMAIN .USE
	@echo ".. install ${SOURCE} to ${.TARGET}"; \
		mkdir -p ${.TARGET:H}; \
		install -m 0644 ${SOURCE} ${.TARGET}

.for target in ${INSTALL_TARGETS}
${target}: ${SOURCE} INSTALL_TARGET
.endfor
