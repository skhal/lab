# Copyright 2026 Samvel Khalatyan. All rights reserved.
#
# Use of this source code is governed by a BSD-style
# license that can be found in the LICENSE file.
#
# Flavor: FreeBSD

.if ${.MAKE.OS} != "Darwin"
.error "ssh configuration is only supported on MacOS"
.endif

install: ${HOME}/.ssh/config

${HOME}/.ssh: .NOTMAIN
	@if ! test -d ${.TARGET}; then \
		echo ".. create ${.TARGET}"; \
		mkdir -m 700 -p ${.TARGET}; \
	 fi

${HOME}/.ssh/config: ${.TARGET:H} ${.TARGET:T}_${.MAKE.OS:tl}
	@echo ".. install ${.TARGET:T} to ${.TARGET}"; \
		cp ${.TARGET:T}_${.MAKE.OS:tl} ${.TARGET}
