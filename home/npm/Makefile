# Copyright 2026 Samvel Khalatyan. All rights reserved.
#
# Use of this source code is governed by a BSD-style
# license that can be found in the LICENSE file.
#
# Flavor: FreeBSD

NPM_PATH=${HOME}/npm
BIN_PATH=${NPM_PATH}/node_modules/.bin

PACKAGE_LIST = packages.txt
PACKAGES = ${grep -v '^\#' ${PACKAGE_LIST}:L:sh:M?*}

M_target = C|@.*$$||:S,^,${BIN_PATH}/,
M_no_target = C|^.*@|@|

# Collect the packages whose binary is missing and install them with one npm
# run. Parallel npm runs with the same prefix race on node_modules.
MISSING =
.for package in ${PACKAGES}
.if !exists(${package:${M_target}})
MISSING += ${package:${M_no_target}}
.endif
.endfor

install: .PHONY
.if !empty(MISSING)
	@echo ".. install ${MISSING:M*}"; \
		mkdir -p ${NPM_PATH}; \
		npm install --no-fund --silent --prefix ${NPM_PATH} ${MISSING}
.endif
