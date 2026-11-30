# Copyright 2026 Samvel Khalatyan. All rights reserved.
#
# Use of this source code is governed by a BSD-style
# license that can be found in the LICENSE file.

"""Wraps selected zfs(8) commands such as zfs-list(8), zfs-get(8), zfs-clone.

It implements some of the ZFS commands with selected flags. For example:

- ZFS.get() gives access to some of the ZFS properties
- ZFS.clone() clones a snapshot
"""

import os
from enum import StrEnum, auto

from ansible_collections.lab.general.plugins.module_utils.errors import Error
from ansible_collections.lab.general.plugins.module_utils.runner import Runner


class InvalidPropertyError(Error):
    """The ZFS property is unknown or not allowed.

    Args:
        name: the property name.
    """

    def __init__(self, name: str) -> None:  # noqa: D107
        super().__init__(f"invalid property '{name}'")


class DatasetNotExistError(Error):
    """The dataset does not exit.

    Args:
        name: the dataset name.
    """

    def __init__(self, name: str) -> None:  # noqa: D107
        super().__init__(f"can't open '{name}': dataset does not exist")


class ZFS:
    """Implements selected zfs(8) commands.

    Args:
        runner: runs the commands and reports whether check-mode is activated.
    """

    class Property(StrEnum):
        """Selected dataset properties."""

        # keep-sorted start
        CAN_MOUNT = "canmount"
        MOUNTPOINT = auto()
        NAME = auto()
        ORIGIN = auto()
        READ_ONLY = "readonly"
        # keep-sorted end

    class Command(StrEnum):
        """Selected ZFS commands."""

        # keep-sorted start
        CLONE = auto()
        CREATE = auto()
        GET = auto()
        LIST = auto()
        # keep-sorted end

    class GetFlag(StrEnum):
        """Selected flags from zfs-get(8) command."""

        # keep-sorted start
        COLUMN = "-o"
        NO_HEADER = "-H"
        PARSABLE_VALUE = "-p"
        # keep-sorted end

    class CreateFlag(StrEnum):
        """Selected flags for zfs-create(8) command."""

        OPTION = "-o"

    class CloneFlag(StrEnum):
        """Selected zfs-clone(8) flags."""

        OPTION = "-o"

    class ListFlag(StrEnum):
        """Selected zfs-list(8) flags."""

        # keep-sorted start
        NO_HEADER = "-H"
        PROPERTY = "-o"
        TYPE = "-t"
        # keep-sorted end

    class ListProperty(StrEnum):
        """Selected properties for zfs-list(8) -o flag."""

        NAME = auto()

    class FSType(StrEnum):
        """Selected fstypes for zfs-list(8) -t flag."""

        SNAPSHOT = auto()

    _CMD = "/sbin/zfs"
    _ALLOWED_CREATE_PROPS = [Property.CAN_MOUNT, Property.READ_ONLY]

    def __init__(self, runner: Runner) -> None:  # noqa: D107
        self._runner = runner
        self._changed = False
        self._diff = []

    @property
    def changed(self):
        """Reports whether the ZFS state has changed."""
        return self._changed

    @property
    def diff(self):
        """Returns a list of ZFS changes when the state changes."""
        return self._diff

    def get(
        self, dset: str, *props: Property
    ) -> tuple[list[str], Error | None]:
        """Get a list of dataset properties.

        Args:
            dset: the dataset name to get properties for.
            props: a list of properties to retrieve.

        Returns:
            A list of property values, sorted in the requested order, or an
            error upon a failure.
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

        rc, stdout, _ = self._runner.run_command(cmd)
        if rc != os.EX_OK:
            return [], DatasetNotExistError(dset)

        return stdout.splitlines(), None

    def clone(
        self, snapshot: str, dset: str, props: dict[Property, str]
    ) -> Error | None:
        """Clones a snapshot into a dataset with optional properties.

        Args:
            snapshot: the snapshot to clone.
            dset: the target datasaet.
            props: an optional map of properties to apply to the target dataset.

        Returns:
            An error upon a failure.
        """
        if not self._runner.check_mode:
            if (err := self._clone(snapshot, dset, props)) is not None:
                return err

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
    ) -> Error | None:
        cmd = [ZFS._CMD, ZFS.Command.CLONE]
        for prop, val in props.items():
            cmd.extend((ZFS.CloneFlag.OPTION, f"{prop}={val}"))
        cmd.extend((snapshot, dset))

        rc, _, stderr = self._runner.run_command(cmd)
        if rc != os.EX_OK:
            if "dataset does not exist" in stderr:
                return DatasetNotExistError(snapshot)
            return Error(stderr.strip())

        return None

    def create(
        self,
        dset: str,
        props: dict[Property, str] | None = None,
        parent_props: dict[Property, str] | None = None,
    ) -> Error | None:
        """Creates a ZFS dataset and missing parents.

        The dataset may get optional properties. Parent datasets get a separate
        map of properties, e.g. parents are read-onle and the leaf dataset is
        writable.

        Args:
            dset: the dataset name to create.
            props: dataset properties.
            parent_props: parent dataset properties.

        Returns:
            An error upon a failure.
        """
        if parent_props is None:
            parent_props = {}
        if props is None:
            props = {}
        err = self._maybe_create_parent(dset, parent_props)
        if err is not None:
            return err

        if not self._runner.check_mode:
            if (err := self._create(dset, props)) is not None:
                return err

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
    ) -> Error | None:
        head, _ = os.path.split(dset)
        if "/" not in head:
            return

        _, err = self.get(head, ZFS.Property.NAME)
        if err is not None:
            return self.create(head, props, props)

        return None

    def _create(self, dset: str, props: dict[Property, str]) -> Error | None:
        cmd = [ZFS._CMD, ZFS.Command.CREATE]
        for prop, val in props.items():
            cmd.extend((ZFS.CreateFlag.OPTION, f"{prop}={val}"))
        cmd.append(dset)

        rc, _, stderr = self._runner.run_command(cmd)
        if rc != os.EX_OK:
            return Error(stderr)

    def list(self, dset: str, type: FSType) -> tuple[list[str], Error | None]:
        """Lists snapshots for a dataset.

        Args:
            dset: the target dataset.
            type: the file system type to list.

        Returns:
            A list of snapshots srted in zfs-list(8) order or an error in case
            of a failure.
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
            return [], Error(stderr.strip())

        return stdout.splitlines(), None

    @staticmethod
    def parse_create_properties(
        props: dict,
    ) -> tuple[dict[Property, str], Error | None]:
        """Converts ZFS properties from strings to strong types."""
        propByName = dict({str(p): p for p in ZFS._ALLOWED_CREATE_PROPS})
        parsed_props = {}
        for name, val in props.items():
            prop = propByName.get(name)
            if prop is None:
                return {}, InvalidPropertyError(name)
            parsed_props[prop] = val
        return parsed_props, None
