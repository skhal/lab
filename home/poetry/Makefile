# Copyright 2026 Samvel Khalatyan. All rights reserved.
#
# Use of this source code is governed by a BSD-style
# license that can be found in the LICENSE file.
#
# Flavor: FreeBSD

LOCAL_PATH = ${HOME}/.local
LOCAL_BIN_PATH= ${LOCAL_PATH}/bin
LOCAL_SHARE_PATH = ${LOCAL_PATH}/share

GIT_WORKTREE = ${git rev-parse --show-toplevel:L:sh:M*}
PYPROJECTS = ${git -C ${GIT_WORKTREE} ls-files pyproject.toml \*/pyproject.toml:L:sh:S,^,${GIT_WORKTREE}/,}

VENV_PATH = ${LOCAL_SHARE_PATH}/poetry
POETRY = ${LOCAL_BIN_PATH}/poetry

PYTHON = python3.15

install: ${POETRY} ${PYPROJECTS:H} .PHONY

# Create the virtual environment and the folder of the poetry link only when
# poetry is missing, like the other leaf Makefiles.
${POETRY}:
	@if ! test -L ${.TARGET}; then \
		echo ".. install poetry" && \
			{ test -d ${VENV_PATH} || ${PYTHON} -m venv ${VENV_PATH}; } && \
			${VENV_PATH}/bin/pip install poetry && \
			mkdir -p ${.TARGET:H} && \
			ln -sf ${VENV_PATH}/bin/poetry ${.TARGET}; \
	 fi

.for pyproject in ${PYPROJECTS:H}
${pyproject}: ${POETRY} .PHONY
	@set -e; \
		if ! ${POETRY} -C ${.TARGET} env info -p >/dev/null 2>&1; then \
			echo ".. init poetry env in ${.TARGET}"; \
			${POETRY} -C ${.TARGET} sync || { \
					${POETRY} -C ${.TARGET} env remove --all; \
					exit 1; \
				}; \
			if grep -q '^\[\[tool.poetry-plugin-patch.spec\]\]' ${.TARGET}/pyproject.toml; then \
				echo ".. patch poetry env ${.TARGET}"; \
				${POETRY} -C ${.TARGET} patch; \
			fi; \
		fi
.endfor
