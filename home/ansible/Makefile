# Copyright 2026 Samvel Khalatyan. All rights reserved.
#
# Use of this source code is governed by a BSD-style
# license that can be found in the LICENSE file.
#
# Flavor: FreeBSD

GIT_WORKTREE = ${git rev-parse --show-toplevel:L:sh:M*}

PROJECTS = ansible/lab ansible/mac
INSTALL_PROJECTS = ${PROJECTS:S,^,${GIT_WORKTREE}/,:S,$,/.collections,}

COLLECTIONS = ${git -C ${GIT_WORKTREE} ls-files \*/galaxy.yml:L:sh:H}
INSTALL_COLLECTIONS = ${COLLECTIONS:S,^,${GIT_WORKTREE}/,:S,$,/.collections,}

ANSIBLE_LOG_PATH = ${HOME}/.ansible/log
ANSIBLE_VAULT_PATH = ${HOME}/.ansible/vault
ANSIBLE_PATHS = ${ANSIBLE_LOG_PATH} ${ANSIBLE_VAULT_PATH}

install: ${ANSIBLE_PATHS} ${INSTALL_PROJECTS} ${INSTALL_COLLECTIONS} .PHONY

CREATE_PATH: .NOTMAIN .USE
	@if ! test -d ${.TARGET}; then \
		echo ".. create ${.TARGET}"; \
		mkdir -p ${.TARGET}; \
	 fi

${ANSIBLE_LOG_PATH}: CREATE_PATH

${ANSIBLE_VAULT_PATH}:: CREATE_PATH

${ANSIBLE_VAULT_PATH}::
	@if test $$(stat -f '%Sp' ${.TARGET}) != "drwx------"; then \
		echo ".. fix permissions for ${.TARGET}"; \
		chmod 0700 ${.TARGET}; \
	 fi
	# unmatched glob stays literal in sh(1): test for file existence to skip it.
	@for f in ${.TARGET}/*; do \
		if ! test -e "$${f}"; then \
			continue; \
		fi; \
		if test $$(stat -f '%Sp' "$$f") != "-r--------"; then \
			echo ".. fix permissions for $$f"; \
			chmod 0400 "$$f"; \
		fi; \
	 done

# ansible-galaxy leaves the folder as is when it has nothing to install.
# Touch it after the install, or make finds it older than its source and
# runs ansible-galaxy on every run.
REQUIREMENTS = ${.TARGET:H:S,$,/requirements.yml,}

INSTALL_REQUIREMENTS: .NOTMAIN .USE
	@echo ".. install ${REQUIREMENTS} to ${.TARGET}"
	@${HOME}/.local/bin/poetry  -C ${.TARGET:H} run \
		ansible-galaxy collection install -r ${REQUIREMENTS} -p ${.TARGET}
	@touch ${.TARGET}

# The collections install only the third-party collections. ansible.cfg finds
# the sibling lab.* collections in the working copy.
.for path in ${INSTALL_PROJECTS} ${INSTALL_COLLECTIONS}
${path}: ${REQUIREMENTS} INSTALL_REQUIREMENTS
.endfor
