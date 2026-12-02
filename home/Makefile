# Copyright 2026 Samvel Khalatyan. All rights reserved.
#
# Use of this source code is governed by a BSD-style
# license that can be found in the LICENSE file.
#
# Flavor: FreeBSD

.if ${.MAKE.OS} == "Darwin"
PACKAGES = brew

# Following paths use binaries that the OS package manager installs: go,
# npm, git for nvim plugins, python for poetry, and cargo.
go npm nvim poetry rust: ${PACKAGES} .NOTMAIN
.endif

ansible: poetry .NOTMAIN

INSTALL_PATHS = tcshrc.d nvim ${PACKAGES} ansible ctags.d go npm poetry rust
SOURCES = tcshrc tmux.conf gitconfig
INSTALL_TARGETS = ${SOURCES:S,^,${HOME}/.,}

GIT_DIR = ${git rev-parse --git-dir:L:sh:M*}
GIT_PRE_COMMIT = "${GIT_DIR}/hooks/pre-commit"

install: ${INSTALL_TARGETS} ${INSTALL_PATHS} ${GIT_PRE_COMMIT} .PHONY

# Target is `${HOME}/.foo`, the source is `foo`.
SOURCE = ${.TARGET:T:S/^.//}

# Instructions to install a target.
INSTALL_TARGET: .NOTMAIN .USE
	@echo ".. install ${SOURCE} to ${.TARGET}" \
		&& install -m 0644 ${SOURCE} ${.TARGET}

# Generate rules to install targets from sources using the INSTALL_TARGET
# commands.
.for target in ${INSTALL_TARGETS}
${target}: ${SOURCE} INSTALL_TARGET
.endfor

${GIT_PRE_COMMIT}: .NOTMAIN .PHONY
	@if ! grep -i 'file generated.*pre-commit' -qs ${.TARGET}; then \
		echo ".. install pre-commit"; \
		pre-commit install; \
	 fi

.for target in ${INSTALL_PATHS}
${target}: .PHONY
	@${MAKE} -C ${.CURDIR}/${.TARGET} install
.endfor
