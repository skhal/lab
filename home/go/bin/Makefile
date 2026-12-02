# Copyright 2026 Samvel Khalatyan. All rights reserved.
#
# Use of this source code is governed by a BSD-style
# license that can be found in the LICENSE file.
#
# Flavor: FreeBSD

GO_BIN_PATH = ${HOME}/go/bin

# Find the real go: skip the go wrapper that this Makefile installs into
# GO_BIN_PATH, in case GO_BIN_PATH comes first in PATH.
GO_CMD = ${/usr/bin/which -a go || true:L:sh:N${GO_BIN_PATH}/go:[1]}
.if !exists(${GO_CMD})
# Standard go installation is not available.
GO_CMD = ${ls -1 /usr/local/go*/bin/go || true:L:sh:M*:[1]}
.if !exists(${GO_CMD})
.error "can't find go"
.endif
.endif

GO_INSTALL_OPTS = -ldflags "-s -w -linkmode external -extldflags -static"
.if ${.MAKE.OS} == Darwin
GO_INSTALL_OPTS =
.endif

PACKAGES_FILE = packages.txt
# Package line in packages.txt:
#		package [flags]
#
# make(1) treats white-space for field separator, i.e. space, tab, eol, etc. Use
# comma to separate fields in the line to keep package and flags together:
#   package,flag,[flag...]
PACKAGES = ${grep -v '^\#' ${PACKAGES_FILE} | tr ' ' ',':L:sh:M*}

SOURCES = ${find . -maxdepth 1 -type f -perm +111:L:sh:S,./,,}

M_package = C|,.*$$||
M_flags = C|^[^,]*||:C|,||
M_unpack = C|,| |g
# Target is the last component of the package, `name`. A package may have an optional
# version suffix:
#   host/path/name@version
#
M_go_bin_path = S|^|${GO_BIN_PATH}/|
M_target = ${M_package}:T:C|@.*$$||:${M_go_bin_path}
INSTALL_TARGETS = ${SOURCES:${M_go_bin_path}} ${PACKAGES:${M_target}}

install: ${INSTALL_TARGETS} .PHONY

.for source in ${SOURCES}
target=${source:${M_go_bin_path}}
${target}: ${GO_BIN_PATH} ${.TARGET:T}
	@echo ".. install ${.TARGET:T}"; \
		cp ${.TARGET:T} ${.TARGET}
.endfor

${GO_BIN_PATH}: .NOTMAIN
	@if ! test -d ${.TARGET}; then \
		echo ".. create ${.TARGET}"; \
		mkdir -p ${.TARGET}; \
	 fi

.for package in ${PACKAGES}
target=${package:${M_target}}
${target}: ${GO_BIN_PATH} ${PACKAGES_FILE}
	@if ! test -e ${.TARGET}; then \
		echo ".. install ${.TARGET:T}"; \
		${GO_CMD} install ${GO_INSTALL_OPTS} ${package:${M_flags}:${M_unpack}} ${package:${M_package}}; \
	 fi
.endfor
