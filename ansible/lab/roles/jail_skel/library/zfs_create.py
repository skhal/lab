# Copyright 2026 Samvel Khalatyan. All rights reserved.
#
# Use of this source code is governed by a BSD-style
# license that can be found in the LICENSE file.

"""Creates ZFS datasets and returns mountpoints."""

from __future__ import annotations

import os
import traceback
from typing import Any, cast

from ansible.module_utils import basic
from ansible_collections.lab.general.plugins.module_utils import error, runner
from ansible_collections.lab.zfs.plugins.module_utils import zfs


def get_mountpoint_in_check_mode(zfs_cli: zfs.ZFS, dset: str) -> str:
    """Build a mountpoint based on the first available parent dataset.

    It does not fail if the dataset does not exist. Instead, it finds the
    mountpoint of the first available parent dataset to use as a base. Then
    it appends the child datasets to that base.

    For example:

        % zfs get -H -o value mountpoint zroot/foo
        /example/foo

        % zfs list zroot/foo/bar/baz
        cannot open 'zroot/foo/bar/baz': dataset does not exist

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
            res = zfs_cli.get(dset, zfs.ZFS.Property.MOUNTPOINT)
        except zfs.DatasetNotExistError:
            parent, base = os.path.split(dset)
            if parent == "":
                raise

            paths.append(base)
            dset = parent
            continue

        (mountpoint,) = res
        paths.reverse()
        return os.path.join(mountpoint, *paths)


def run(cmd_runner: runner.Runner, params: dict[str, Any]) -> dict:
    """Run the module."""
    props = zfs.ZFS.parse_create_properties(params["props"])
    parent_props = zfs.ZFS.parse_create_properties(params["parent_props"])

    name = params["name"]

    zfs_cli = zfs.ZFS(cmd_runner)

    try:
        res = zfs_cli.get(name, zfs.ZFS.Property.MOUNTPOINT)
    except zfs.DatasetNotExistError:
        zfs_cli.create(name, props, parent_props)

        if cmd_runner.check_mode:
            res = [get_mountpoint_in_check_mode(zfs_cli, name)]
        else:
            res = zfs_cli.get(name, zfs.ZFS.Property.MOUNTPOINT)

    mountpoint, *_ = res

    return dict(
        name=name,
        mountpoint=mountpoint,
        changed=zfs_cli.changed,
        diff=zfs_cli.diff,
    )


def main() -> None:
    """Run the module."""
    spec_on_off_noauto = dict(type=str, choices=["on", "off", "noauto"])
    spec_on_off = dict(type=str, choices=["on", "off"])

    module = basic.AnsibleModule(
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
        res = run(cast(runner.Runner, module), module.params)
        module.exit_json(**res)
    except error.LabError as err:
        module.fail_json(msg=error.error_chain(err))
    except Exception:
        module.fail_json(msg=traceback.format_exc())


if __name__ == "__main__":
    main()
