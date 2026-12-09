# Copyright 2026 Samvel Khalatyan. All rights reserved.
#
# Use of this source code is governed by a BSD-style
# license that can be found in the LICENSE file.

from poetry_plugin_patch import command, plugin


def test_commands() -> None:
    p = plugin.PatchApplicationPlugin()

    got = p.commands

    assert got == [command.PatchCommand]
