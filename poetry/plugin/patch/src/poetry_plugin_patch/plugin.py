# Copyright 2026 Samvel Khalatyan. All rights reserved.
#
# Use of this source code is governed by a BSD-style
# license that can be found in the LICENSE file.

"""A Poetry application plugin for `poetry patch` command.

Poetry loads plugins at startup and adds plugin commands to the CLI.
"""

from poetry.console.commands import command as poetry_command

from poetry import plugins
from poetry_plugin_patch import command


class PatchApplicationPlugin(plugins.ApplicationPlugin):
    """The plugin adds `poetry patch` command."""

    @property
    def commands(self) -> list[type[poetry_command.Command]]:
        """A list of new commands: PatchCommand."""
        return [command.PatchCommand]
