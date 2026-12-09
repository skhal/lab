# Copyright 2026 Samvel Khalatyan. All rights reserved.
#
# Use of this source code is governed by a BSD-style
# license that can be found in the LICENSE file.

from __future__ import annotations

import dataclasses
from collections.abc import Sequence

from ansible_collections.lab.general.plugins.module_utils import runner


@dataclasses.dataclass(frozen=True)
class FakeRunner:
    check_mode: bool

    def run_command(self, args: Sequence[str], /) -> tuple[int, str, str]:
        return 0, " ".join(args), ""


def test_runner_protocol():
    r: runner.Runner = FakeRunner(check_mode=True)

    got = r.run_command(["echo", "hello"])

    assert r.check_mode
    assert got == (0, "echo hello", "")
