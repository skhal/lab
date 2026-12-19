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

INSTALL_PROJECT: .NOTMAIN .USE
	@echo ".. install ${REQUIREMENTS} to ${.TARGET}"
	@${HOME}/.local/bin/poetry  -C ${.TARGET:H} run \
		ansible-galaxy collection install -r ${REQUIREMENTS} -p ${.TARGET}
	@touch ${.TARGET}

.for project in ${INSTALL_PROJECTS}
${project}: ${REQUIREMENTS} INSTALL_PROJECT
.endfor

GALAXY = ${.TARGET:H:S,$,/galaxy.yml,}

# Install the dependencies from galaxy.yml. Put only the target on the path,
# or ansible-galaxy finds the collection in the repository and skips them.
# Pass the sibling lab.* dependencies as folders, or ansible-galaxy looks
# them up on Galaxy.
INSTALL_COLLECTION: .NOTMAIN .USE
	@echo ".. install ${GALAXY} dependencies to ${.TARGET}"
	@ANSIBLE_COLLECTIONS_PATH=${.TARGET} ${HOME}/.local/bin/poetry \
		-C ${.TARGET:H} run \
		ansible-galaxy collection install ${.TARGET:H} \
		${SIBLINGS.${.TARGET}} -p ${.TARGET}
	@touch ${.TARGET}

# SIBLINGS.<target> lists the folders of the sibling lab.* collections from
# galaxy.yml, with indirect dependencies, such as lab.general from lab.jail.
# Their galaxy.yml files are sources to install their dependencies.
.for collection in ${INSTALL_COLLECTIONS}
SIBLINGS.${collection} != sh ${.PARSEDIR}/lab-siblings ${collection:H}
${collection}: ${GALAXY} ${SIBLINGS.${collection}:@s@$s/galaxy.yml@} \
	INSTALL_COLLECTION
.endfor
