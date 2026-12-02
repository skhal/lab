# Copyright 2026 Samvel Khalatyan. All rights reserved.
#
# Use of this source code is governed by a BSD-style
# license that can be found in the LICENSE file.

#
# Flavor: FreeBSD

CARGO_BIN_PATH = ${HOME}/.cargo/bin
# Cache compiled crates with sccache(1) if it is installed. Cargo ignores an
# empty RUSTC_WRAPPER.
RUSTC_WRAPPER != command -v sccache || true

PACKAGE_LIST = packages.txt
PACKAGES = ${grep -v '^\#' ${PACKAGE_LIST} | tr ' ' ',':L:sh:M*}

M_target = C|,.*$$||:C|@.*$$||:S,^,${CARGO_BIN_PATH}/,
M_no_target = C|^.*@||
M_unpack = ${M_no_target}:C|,| |g
INSTALL_TARGETS = ${PACKAGES:${M_target}}

install: ${INSTALL_TARGETS} .PHONY

.for package in ${PACKAGES}
target=${package:${M_target}}
${target}: ${PACKAGE_LIST}
	@if ! test -e ${.TARGET}; then \
		echo ".. install ${.TARGET:T} to ${.TARGET}"; \
		mkdir -p ${.TARGET:H}; \
		RUSTC_WRAPPER=${RUSTC_WRAPPER} cargo install --locked ${package:${M_unpack}}; \
	 fi
.endfor
