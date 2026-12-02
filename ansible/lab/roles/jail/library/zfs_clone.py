# Copyright 2026 Samvel Khalatyan. All rights reserved.
#
# Use of this source code is governed by a BSD-style
# license that can be found in the LICENSE file.

"""Clones a ZFS snapshot into a dataset with optional properties."""

from __future__ import annotations

import dataclasses
import traceback
from typing import Any, cast

from ansible.module_utils import basic
from ansible.module_utils.lab import zfs
from ansible_collections.lab.general.plugins.module_utils import error, runner


class SnapshotNotFoundError(error.LabError):
    """The snapshot is not found."""

    def __init__(self, name: str) -> None:
        """Initializes the SnapshtoNotFoundError.

        Args:
            name: the snapshot name.
        """
        super().__init__(f"snapshot '{name}' not found")
        self.snapshot = name


class OriginMismatchError(error.LabError):
    """Dataset origin does not match the expectation."""

    def __init__(self, dset: str, origin: str, want_origin: str) -> None:
        """Initializes the OriginMismatchError.

        Args:
            dset: the dataset name.
            origin: the dataset's origin.
            want_origin: the expected origin.
        """
        super().__init__(
            f"dataset '{dset}' origin '{origin}' does not match "
            f"requested origin '{want_origin}'"
        )
        self.dset = dset
        self.origin = origin
        self.want_origin = want_origin


@dataclasses.dataclass(frozen=True)
class Dataset:
    """Describes a ZFS dataset with selected properties."""

    name: str
    origin: str
    mountpoint: str

    @staticmethod
    def nil() -> Dataset:
        """Constructs an zero value for the dataset."""
        return Dataset("", "", "")


class Cloner:
    """Clones a snapshot."""

    def __init__(self, cmd_runner: runner.Runner) -> None:
        """Initializes the cloner.

        Args:
            cmd_runner: runs the commands and reports whether Ansible runs in
                the check mode.
        """
        self._runner = cmd_runner
        self._changed = False
        self._diff: list[dict[str, Any]] = []

    @property
    def changed(self) -> bool:
        """Returns whether the state has changed."""
        return self._changed

    @property
    def diff(self) -> list[dict[str, Any]]:
        """Returns a state diff with a list of created datasets."""
        return self._diff

    def clone(
        self, origin: str, name: str, props: dict[zfs.ZFS.Property, str]
    ) -> Dataset:
        """Clones a snapshot into a dataset with optional properties.

        Args:
            origin: the snapshot to clone.
            name: the target dataset.
            props: a list of optional properties to set on the target dataset.

        Raises:
            OriginMismatchError: the dataset exists with a different origin.
            SnapshotNotFoundError: the origin dataset has no snapshots.
            DatasetNotExistError: the origin dataset or snapshot does not exist.
            CommandError: other zfs(8) command errors.

        Returns:
            A cloned dataset.
        """
        dset = self._maybe_get_dset_origin(name)

        if "@" not in origin:
            if dset:
                return dset
            origin = self._get_latest_snapshot(origin)

        if dset:
            if dset.origin != origin:
                raise OriginMismatchError(name, dset.origin, origin)
            return dset

        self._clone(origin, name, props)

        if self._runner.check_mode:
            # the clone is skipped in check mode: predict the dataset instead
            # of querying a dataset that does not exist.
            return self._predict_dset(name, origin)

        return self._get_dset_origin(name)

    def _predict_dset(self, name: str, origin: str) -> Dataset:
        """Predicts a clone: it inherits the mountpoint from its parent."""
        parent, _, base = name.rpartition("/")
        mountpoint = f"/{name}"
        if parent:
            parent_dset = self._maybe_get_dset_origin(parent)
            if parent_dset is not None:
                mountpoint = f"{parent_dset.mountpoint.rstrip('/')}/{base}"
        return Dataset(name=name, origin=origin, mountpoint=mountpoint)

    def _maybe_get_dset_origin(self, name: str) -> Dataset | None:
        try:
            dset = self._get_dset_origin(name)
        except zfs.DatasetNotExistError:
            return None
        return dset

    def _get_dset_origin(self, name: str) -> Dataset:
        zfs_cli = zfs.ZFS(self._runner)
        origin, mountpoint = zfs_cli.get(
            name, zfs_cli.Property.ORIGIN, zfs_cli.Property.MOUNTPOINT
        )
        return Dataset(name=name, origin=origin, mountpoint=mountpoint)

    def _get_latest_snapshot(self, dset: str) -> str:
        zfs_cli = zfs.ZFS(self._runner)

        snapshots = zfs_cli.list(dset, zfs.ZFS.FSType.SNAPSHOT)
        if not snapshots:
            raise SnapshotNotFoundError("latest")

        return snapshots[-1]

    def _clone(
        self, origin: str, dset: str, props: dict[zfs.ZFS.Property, str]
    ) -> None:
        zfs_cli = zfs.ZFS(self._runner)
        zfs_cli.clone(origin, dset, props)

        self._changed |= zfs_cli.changed
        self._diff.extend(zfs_cli.diff)


def run(
    cmd_runner: runner.Runner,
    params: dict[str, Any],
) -> dict:
    """Runs the module.

    Args:
        cmd_runner: runs the commands and reports whether the check mode is
            active.
        params: module params.

    Returns:
        A module summary with the cloned dataset properties (name, origin,
        mountpoint, etc.), changed status and diff.
    """
    dset = params["name"]
    origin = params["origin"]
    props = zfs.ZFS.parse_create_properties(params["props"])

    cloner = Cloner(cmd_runner)
    dset = cloner.clone(origin, dset, props)

    return dict(
        name=dset.name,
        origin=dset.origin,
        mountpoint=dset.mountpoint,
        changed=cloner.changed,
        diff=cloner.diff,
    )


def main() -> None:
    """Module's entry point."""
    spec_on_off_noauto = dict(type=str, choices=["on", "off", "noauto"])
    spec_on_off = dict(type=str, choices=["on", "off"])

    module = basic.AnsibleModule(
        argument_spec=dict(
            name=dict(type="str", required=True),
            origin=dict(type="str", required=True),
            props=dict(
                type="dict",
                default={},
                options=dict(
                    canmount=spec_on_off_noauto,
                    readonly=spec_on_off,
                ),
            ),
        ),
        supports_check_mode=True,
    )

    try:
        res = run(cast(runner.Runner, module), module.params)
        module.exit_json(**res)
    except error.LabError as err:
        module.fail_json(msg=error.error_chain(err))
    except Exception:
        module.fail_json(msg=traceback.format_exc())


if __name__ == "__main__":
    main()
