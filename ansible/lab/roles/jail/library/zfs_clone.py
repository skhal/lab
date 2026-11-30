# Copyright 2026 Samvel Khalatyan. All rights reserved.
#
# Use of this source code is governed by a BSD-style
# license that can be found in the LICENSE file.

"""Clones a ZFS snapshot into a dataset with optional properties."""

from __future__ import annotations

import traceback
from dataclasses import dataclass
from typing import Any, cast

from ansible.module_utils.basic import AnsibleModule
from ansible.module_utils.lab.zfs import ZFS
from ansible_collections.lab.general.plugins.module_utils.errors import Error
from ansible_collections.lab.general.plugins.module_utils.runner import Runner


class SnapshotNotFoundError(Error):
    """Means the snapshot is not found.

    Args:
        name: the snapshot name.
    """

    def __init__(self, name: str) -> None:  # noqa: D107
        super().__init__(f"snapshot '{name}' not found")


@dataclass(frozen=True)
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

    def __init__(self, runner: Runner) -> None:
        """Initializes the cloner.

        Args:
            runner: runs the commands and reports whether Ansible runs in the
                check mode.
        """
        self._runner = runner
        self._changed = False
        self._diff = []

    @property
    def changed(self):
        """Returns whether the state has changed."""
        return self._changed

    @property
    def diff(self):
        """Returns a state diff with a list of created datasets."""
        return self._diff

    def clone(
        self, origin: str, name: str, props: dict[ZFS.Property, str]
    ) -> tuple[Dataset | None, Error | None]:
        """Clones a snapshot into a dataset with optional properties.

        Args:
            origin: the snapshot to clone.
            name: the target dataset.
            props: a list of optional properties to set on the target dataset.

        Returns:
            A cloned dataset or an error upon a failure.
        """
        dset = self._maybe_get_dset_origin(name)

        if "@" not in origin:
            if dset:
                return dset, None

            snapshot, err = self._get_latest_snapshot(origin)
            if err is not None:
                return None, err

            origin = snapshot

        if dset:
            if dset.origin != origin:
                return None, Error(
                    f"dataset '{name}' origin '{dset.origin}' does not match "
                    f"requested origin '{origin}'"
                )
            return dset, None

        if (err := self._clone(origin, name, props)) is not None:
            return Dataset.nil(), err

        if self._runner.check_mode:
            # the clone is skipped in check mode: predict the dataset instead
            # of querying a dataset that does not exist.
            return self._predict_dset(name, origin), None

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
        dset, err = self._get_dset_origin(name)
        if err is not None:
            return None

        return dset

    def _get_dset_origin(self, name: str) -> tuple[Dataset, Error | None]:
        zfs = ZFS(self._runner)

        props, err = zfs.get(name, zfs.Property.ORIGIN, zfs.Property.MOUNTPOINT)
        if err is not None:
            return Dataset.nil(), err

        origin, mountpoint = props

        return Dataset(name=name, origin=origin, mountpoint=mountpoint), None

    def _get_latest_snapshot(self, dset: str) -> tuple[str, Error | None]:
        zfs = ZFS(self._runner)

        snapshots, err = zfs.list(dset, ZFS.FSType.SNAPSHOT)
        if err is not None:
            return "", err

        if not snapshots:
            return "", SnapshotNotFoundError("latest")

        return snapshots[-1], None

    def _clone(
        self, origin: str, dset: str, props: dict[ZFS.Property, str]
    ) -> Error | None:
        zfs = ZFS(self._runner)

        if (err := zfs.clone(origin, dset, props)) is not None:
            return err

        self._changed |= zfs._changed
        self._diff.extend(zfs.diff)


def run(
    runner: Runner,
    params: dict[str, Any],
) -> tuple[dict, Error | None]:
    """Runs the module.

    Args:
        runner: runs the commands and reports whether the check mode is active.
        params: module params.

    Returns:
        A module summary with the cloned dataset properties (name, origin,
        mountpoint, etc.), changed status and diff or an error upon a failure.
    """
    dset = params["name"]
    origin = params["origin"]
    props, err = ZFS.parse_create_properties(params["props"])
    if err is not None:
        return {}, err

    cloner = Cloner(runner)

    dset, err = cloner.clone(origin, dset, props)
    if err is not None:
        return {}, err

    assert dset is not None

    return (
        dict(
            name=dset.name,
            origin=dset.origin,
            mountpoint=dset.mountpoint,
            changed=cloner.changed,
            diff=cloner.diff,
        ),
        None,
    )


def main() -> None:
    """Module's entry point."""
    spec_on_off_noauto = dict(type=str, choices=["on", "off", "noauto"])
    spec_on_off = dict(type=str, choices=["on", "off"])

    module = AnsibleModule(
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
        res, err = run(cast(Runner, module), module.params)
        if err is not None:
            module.fail_json(msg=str(err))

        module.exit_json(**res)
    except Exception:
        module.fail_json(msg=traceback.format_exc())


if "__main__" == __name__:
    main()
