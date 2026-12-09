# Copyright 2026 Samvel Khalatyan. All rights reserved.
#
# Use of this source code is governed by a BSD-style
# license that can be found in the LICENSE file.

"""Wraps selected zfs(8) commands such as zfs-list(8), zfs-get(8), zfs-clone(8).

It implements some of the ZFS commands with selected flags. For example:

- ZFS.get() gives access to some of the ZFS properties
- ZFS.clone() clones a snapshot
"""

import builtins
import enum
import os
from typing import Any

from ansible_collections.lab.general.plugins.module_utils import error, runner


class PropertyNotAllowedError(error.LabError):
    """The ZFS property is not allowed."""

    def __init__(self, name: str) -> None:
        """Initialize PropertyNotAllowedError.

        Args:
            name: the property name.
        """
        super().__init__(f"property '{name}' is not allowed")
        self.property = name


class DatasetNotExistError(error.LabError):
    """The dataset does not exist."""

    def __init__(self, name: str) -> None:
        """Initialize DatasetNotExistError.

        Args:
            name: the dataset name.
        """
        super().__init__(f"can't open '{name}': dataset does not exist")
        self.dataset = name


class CommandError(error.LabError):
    """Generic error of a failed zfs(8) command."""

    def __init__(self, cmd: str, stderr: str) -> None:
        """Initialize CommandError.

        Args:
            cmd: failed zfs(8) command.
            stderr: command's standard error stream.
        """
        super().__init__(f"zfs {cmd} error:\n{stderr}")
        self.cmd = cmd


class ZFS:
    """Implements selected zfs(8) commands."""

    class Property(enum.StrEnum):
        """Selected dataset properties."""

        # keep-sorted start
        CAN_MOUNT = "canmount"
        MOUNTPOINT = enum.auto()
        NAME = enum.auto()
        ORIGIN = enum.auto()
        READ_ONLY = "readonly"
        # keep-sorted end

    class Command(enum.StrEnum):
        """Selected ZFS commands."""

        # keep-sorted start
        CLONE = enum.auto()
        CREATE = enum.auto()
        GET = enum.auto()
        LIST = enum.auto()
        # keep-sorted end

    class GetFlag(enum.StrEnum):
        """Selected flags from zfs-get(8) command."""

        # keep-sorted start
        COLUMN = "-o"
        NO_HEADER = "-H"
        PARSABLE_VALUE = "-p"
        # keep-sorted end

    class CreateFlag(enum.StrEnum):
        """Selected flags for zfs-create(8) command."""

        OPTION = "-o"

    class CloneFlag(enum.StrEnum):
        """Selected zfs-clone(8) flags."""

        OPTION = "-o"

    class ListFlag(enum.StrEnum):
        """Selected zfs-list(8) flags."""

        # keep-sorted start
        NO_HEADER = "-H"
        PROPERTY = "-o"
        TYPE = "-t"
        # keep-sorted end

    class ListProperty(enum.StrEnum):
        """Selected properties for zfs-list(8) -o flag."""

        NAME = enum.auto()

    class FSType(enum.StrEnum):
        """Selected fstypes for zfs-list(8) -t flag."""

        SNAPSHOT = enum.auto()

    _CMD = "/sbin/zfs"
    _ALLOWED_CREATE_PROPS = (Property.CAN_MOUNT, Property.READ_ONLY)

    def __init__(self, cmd_runner: runner.Runner) -> None:
        """Initialize ZFS.

        Args:
            cmd_runner: runs the commands and reports whether check-mode is
                activated.
        """
        self._runner = cmd_runner
        self._changed = False
        self._diff: builtins.list[dict[str, Any]] = []

    @property
    def changed(self) -> bool:
        """Reports whether the ZFS state has changed."""
        return self._changed

    @property
    def diff(self) -> builtins.list[dict[str, Any]]:
        """Returns a list of ZFS changes when the state changes."""
        return self._diff

    def get(self, dset: str, *props: Property) -> builtins.list[str]:
        """Get a list of dataset properties.

        Args:
            dset: the dataset name.
            props: a list of properties to retrieve.

        Raises:
            DatasetNotExistError: requested dataset does not exist.
            CommandError: other command errors.

        Returns:
            A list of property values, sorted in the requested order.
        """
        cmd = [
            ZFS._CMD,
            ZFS.Command.GET,
            ZFS.GetFlag.NO_HEADER,
            ZFS.GetFlag.PARSABLE_VALUE,
            ZFS.GetFlag.COLUMN,
            "value",
            ",".join(props),
            dset,
        ]

        rc, stdout, stderr = self._runner.run_command(cmd)
        if rc != os.EX_OK:
            if "dataset does not exist" in stderr:
                raise DatasetNotExistError(dset)
            raise CommandError(ZFS.Command.GET, stderr.strip())

        return stdout.splitlines()

    def clone(
        self, snapshot: str, dset: str, props: dict[Property, str]
    ) -> None:
        """Clones a snapshot into a dataset with optional properties.

        Args:
            snapshot: the snapshot to clone.
            dset: the target dataset.
            props: an optional map of properties to apply to the target dataset.

        Raises:
            DatasetNotExistError: the snapshot does not exist.
            CommandError: failed zfs-clone(8) standard error.
        """
        self._clone(snapshot, dset, props)
        self._changed = True
        self._diff.append(
            {
                "before_header": dset,
                "before": dict(state="absent"),
                "after_header": dset,
                "after": dict(state="present", origin=snapshot),
            }
        )

    def _clone(
        self, snapshot: str, dset: str, props: dict[Property, str]
    ) -> None:
        if self._runner.check_mode:
            return

        cmd = [ZFS._CMD, ZFS.Command.CLONE]
        for prop, val in props.items():
            cmd.extend((ZFS.CloneFlag.OPTION, f"{prop}={val}"))
        cmd.extend((snapshot, dset))

        rc, _, stderr = self._runner.run_command(cmd)
        if rc != os.EX_OK:
            if "dataset does not exist" in stderr:
                raise DatasetNotExistError(snapshot)
            raise CommandError(ZFS.Command.CLONE, stderr.strip())

    def create(
        self,
        dset: str,
        props: dict[Property, str] | None = None,
        parent_props: dict[Property, str] | None = None,
    ) -> None:
        """Create a ZFS dataset and missing parents.

        The dataset may get optional properties. Parent datasets get a separate
        map of properties, e.g. parents are read-only and the leaf dataset is
        writable.

        Args:
            dset: the dataset name to create.
            props: dataset properties.
            parent_props: parent dataset properties.

        Raises:
            CommandError: failed command output.
        """
        if parent_props is None:
            parent_props = {}
        if props is None:
            props = {}
        self._maybe_create_parent(dset, parent_props)
        self._create(dset, props)
        self._changed = True
        self._diff.append(
            {
                "before_header": dset,
                "before": dict(state="absent"),
                "after_header": dset,
                # convert props to a dict[str,str] for JSON
                "after": dict(
                    state="present", props={str(p): v for p, v in props.items()}
                ),
            }
        )

    def _maybe_create_parent(
        self, dset: str, props: dict[Property, str]
    ) -> None:
        head, _ = os.path.split(dset)
        if "/" not in head:
            return

        try:
            self.get(head, ZFS.Property.NAME)
        except DatasetNotExistError:
            self.create(head, props, props)

    def _create(self, dset: str, props: dict[Property, str]) -> None:
        if self._runner.check_mode:
            return

        cmd = [ZFS._CMD, ZFS.Command.CREATE]
        for prop, val in props.items():
            cmd.extend((ZFS.CreateFlag.OPTION, f"{prop}={val}"))
        cmd.append(dset)

        rc, _, stderr = self._runner.run_command(cmd)
        if rc != os.EX_OK:
            raise CommandError(ZFS.Command.CREATE, stderr.strip())

    def list(self, dset: str, type: FSType) -> builtins.list[str]:
        """List snapshots for a dataset.

        Args:
            dset: the target dataset.
            type: the file system type to list.

        Raises:
            DatasetNotExistError: requested dataset does not exist.
            CommandError: failed command output.

        Returns:
            A list of snapshots sorted in zfs-list(8) order.
        """
        cmd = [
            ZFS._CMD,
            ZFS.Command.LIST,
            # keep-sorted start group_start_regex=^\s+ZFS\.ListFlag\.
            ZFS.ListFlag.NO_HEADER,
            ZFS.ListFlag.PROPERTY,
            ZFS.ListProperty.NAME,
            ZFS.ListFlag.TYPE,
            type,
            # keep-sorted end
            dset,
        ]

        rc, stdout, stderr = self._runner.run_command(cmd)
        if rc != os.EX_OK:
            if "dataset does not exist" in stderr:
                raise DatasetNotExistError(dset)
            raise CommandError(ZFS.Command.LIST, stderr.strip())

        return stdout.splitlines()

    @staticmethod
    def parse_create_properties(
        props: dict,
    ) -> dict[Property, str]:
        """Build a map of allowed zfs-create(8) properties.

        It restricts what properties can be set with zfs-create(8).

        Raises:
            PropertyNotAllowedError: if the property is not allowed.

        Returns:
            A map of the allowed properties and their values.
        """
        prop_by_name = dict({str(p): p for p in ZFS._ALLOWED_CREATE_PROPS})

        parsed_props = {}
        for name, val in props.items():
            if val is None:
                continue
            prop = prop_by_name.get(name)
            if prop is None:
                raise PropertyNotAllowedError(name)
            parsed_props[prop] = val

        return parsed_props
