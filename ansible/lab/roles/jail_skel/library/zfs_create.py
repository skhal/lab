# Copyright 2026 Samvel Khalatyan. All rights reserved.
#
# Use of this source code is governed by a BSD-style
# license that can be found in the LICENSE file.

"""Creates ZFS datasets and returns mountpoints."""

from __future__ import annotations

import os
import traceback
from typing import Any, cast

from ansible.module_utils.basic import AnsibleModule
from ansible.module_utils.lab.zfs import ZFS, DatasetNotExistError
from ansible_collections.lab.general.plugins.module_utils.error import (
    LabError,
    error_chain,
)
from ansible_collections.lab.general.plugins.module_utils.runner import Runner


def get_mountpoint_in_check_mode(zfs: ZFS, dset: str) -> str:
    """Builds a mountpoint based on the first available parent dataset.

    It does not fail if the dataset does not exist. Instead, it finds the
    mountpoint of the first available parent dataset to use as a base. Then
    it appends the child datasets to that base.

    For example:

        % zfs get -H -o value mountpoint zroot/foo
        /example/foo

        % zfs list zroot/foo/bar/baz
        cannot open 'zroot/yo': dataset does not exist

        >>> get_mountpoint_in_check_mode(zfs, "zroot/foo/bar/baz")
        "/example/foo/bar/baz"

    Returns:
        The mountpoint of the dataset, built from the first existing parent
        dataset when the dataset does not exist.

    Raises:
        DatasetNotExistError: neither the dataset nor any parent exists.
        CommandError: other zfs-get(8) command errors.
    """
    paths = []
    while True:
        try:
            res = zfs.get(dset, ZFS.Property.MOUNTPOINT)
        except DatasetNotExistError:
            parent, base = os.path.split(dset)
            if parent == "":
                raise

            paths.append(base)
            dset = parent
            continue

        (mountpoint,) = res
        paths.reverse()
        return os.path.join(mountpoint, *paths)


def run(runner: Runner, params: dict[str, Any]) -> dict:
    """Runs the module."""
    props = ZFS.parse_create_properties(params["props"])
    parent_props = ZFS.parse_create_properties(params["parent_props"])

    name = params["name"]

    zfs = ZFS(runner)

    try:
        res = zfs.get(name, ZFS.Property.MOUNTPOINT)
    except DatasetNotExistError:
        zfs.create(name, props, parent_props)

        if runner.check_mode:
            res = [get_mountpoint_in_check_mode(zfs, name)]
        else:
            res = zfs.get(name, ZFS.Property.MOUNTPOINT)

    mountpoint, *_ = res

    return dict(
        name=name, mountpoint=mountpoint, changed=zfs.changed, diff=zfs.diff
    )


def main() -> None:
    """Module entry point."""
    spec_on_off_noauto = dict(type=str, choices=["on", "off", "noauto"])
    spec_on_off = dict(type=str, choices=["on", "off"])

    module = AnsibleModule(
        argument_spec=dict(
            name=dict(type="str", required=True),
            props=dict(
                type="dict",
                default={},
                options=dict(
                    canmount=spec_on_off_noauto,
                    readonly=spec_on_off,
                ),
            ),
            parent_props=dict(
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
        res = run(cast(Runner, module), module.params)
        module.exit_json(**res)
    except LabError as err:
        module.fail_json(msg=error_chain(err))
    except Exception:
        module.fail_json(msg=traceback.format_exc())


if __name__ == "__main__":
    main()
