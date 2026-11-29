# Copyright 2026 Samvel Khalatyan. All rights reserved.
#
# Use of this source code is governed by a BSD-style
# license that can be found in the LICENSE file.

"""Runner is the subset of AnsibleModule that the Lab module_utils use."""

from collections.abc import Sequence
from typing import Protocol


class Runner(Protocol):
    """Runner runs commands on the managed host.

    AnsibleModule satisfies it up to the run_command return type: cast it once
    at the module boundary.
    """

    @property
    def check_mode(self) -> bool:
        """Reports whether the module runs in check mode."""
        ...

    def run_command(self, args: Sequence[str], /) -> tuple[int, str, str]:
        """Runs a command and returns its exit code, stdout and stderr."""
        ...
