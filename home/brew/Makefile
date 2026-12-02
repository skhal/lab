# Copyright 2026 Samvel Khalatyan. All rights reserved.
#
# Use of this source code is governed by a BSD-style
# license that can be found in the LICENSE file.
#
# Flavor: FreeBSD

BREWFILE = ${.CURDIR}/Brewfile

# brew bundle check compares the whole Brewfile in one brew run. Install only
# missing packages and leave installed ones as they are.
install: .PHONY
	@if ! brew bundle check --file=${BREWFILE} --no-upgrade >/dev/null; then \
		echo ".. install ${BREWFILE:T}"; \
		brew bundle install --file=${BREWFILE} --no-upgrade; \
	 fi
