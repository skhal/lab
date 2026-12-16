# Copyright 2026 Samvel Khalatyan. All rights reserved.
#
# Use of this source code is governed by a BSD-style
# license that can be found in the LICENSE file.

# keep-sorted start
setenv CLICOLOR 1
setenv EDITOR nvim
setenv PAGER less
# keep-sorted end

# Test that TERM exists before using it to prevent tcsh(1) from failing.
if (! $?COLORTERM && $?TERM) then
  if ("$TERM" == "xterm-256color") setenv COLORTERM truecolor
endif
