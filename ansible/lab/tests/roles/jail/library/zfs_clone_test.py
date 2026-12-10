# Copyright 2026 Samvel Khalatyan. All rights reserved.
#
# Use of this source code is governed by a BSD-style
# license that can be found in the LICENSE file.

from __future__ import annotations

import importlib.util
import os
import pathlib
import sys
import types
from typing import Sequence
from unittest import mock

import pytest

# Import before the fixture patches sys.modules so that the module under test
# and the tests share the same exception classes.
from ansible_collections.lab.zfs.plugins.module_utils import zfs

_MODULE_PATH = (
    pathlib.Path(__file__).parents[4] / "roles/jail/library/zfs_clone.py"
)


@pytest.fixture
def zfs_clone():
    """Loads zfs_clone.py with a fake ansible.module_utils.basic.

    See zfs_create_test.py for why ansible.module_utils.basic is faked.
    """
    fake_basic = types.SimpleNamespace(AnsibleModule=object)
    with mock.patch.dict(
        sys.modules, {"ansible.module_utils.basic": fake_basic}
    ):
        spec = importlib.util.spec_from_file_location("zfs_clone", _MODULE_PATH)
        assert spec is not None
        assert spec.loader is not None
        mod = importlib.util.module_from_spec(spec)
        # dataclasses resolves string annotations through sys.modules.
        sys.modules[spec.name] = mod
        spec.loader.exec_module(mod)
        yield mod


def _not_exist(name: str) -> str:
    return f"cannot open '{name}': dataset does not exist"


class FakeZFS:
    """Fakes `zfs get`, `zfs list` and `zfs clone` over datasets.

    datasets maps a dataset name to its (origin, mountpoint). snapshots maps
    a dataset name to its snapshots. get_errors maps a dataset name to the
    stderr of a failed `zfs get`.
    """

    def __init__(
        self,
        datasets: dict[str, tuple[str, str]] | None = None,
        snapshots: dict[str, list[str]] | None = None,
        get_errors: dict[str, str] | None = None,
        check_mode: bool = False,
    ) -> None:
        self.datasets = datasets or {}
        self.snapshots = snapshots or {}
        self.get_errors = get_errors or {}
        self.cloned: list[tuple[str, str]] = []
        self.check_mode = check_mode

    def run_command(self, cmd: Sequence[str]) -> tuple[int, str, str]:
        if "get" in cmd:
            name = cmd[-1]
            if name in self.get_errors:
                return 1, "", self.get_errors[name]
            dset = self.datasets.get(name)
            if dset is None:
                return 1, "", _not_exist(name)
            return os.EX_OK, "\n".join(dset) + "\n", ""

        if "list" in cmd:
            name = cmd[-1]
            if name not in self.snapshots:
                return 1, "", _not_exist(name)
            snaps = self.snapshots[name]
            return os.EX_OK, "".join(s + "\n" for s in snaps), ""

        if "clone" in cmd:
            origin, name = cmd[-2], cmd[-1]
            if not any(origin in s for s in self.snapshots.values()):
                return 1, "", _not_exist(origin)
            if name in self.datasets:
                return 1, "", "dataset already exists"
            self.cloned.append((origin, name))
            self.datasets[name] = (origin, "/" + name)
            return os.EX_OK, "", ""

        return 1, "", "unexpected command"


def test_run_clone_new_dataset(zfs_clone):
    fake = FakeZFS(snapshots={"zroot/src": ["zroot/src@a", "zroot/src@b"]})
    params = dict(name="zroot/dst", origin="zroot/src@a", props={})

    got = zfs_clone.run(fake, params)

    assert fake.cloned == [("zroot/src@a", "zroot/dst")]
    assert got["origin"] == "zroot/src@a"
    assert got["changed"]


def test_run_clone_latest_snapshot(zfs_clone):
    fake = FakeZFS(snapshots={"zroot/src": ["zroot/src@a", "zroot/src@b"]})
    params = dict(name="zroot/dst", origin="zroot/src", props={})

    got = zfs_clone.run(fake, params)

    assert fake.cloned == [("zroot/src@b", "zroot/dst")]
    assert got["origin"] == "zroot/src@b"
    assert got["changed"]


@pytest.mark.parametrize(
    "origin, want_origin",
    [("zroot/src@a", "zroot/src@a"), ("zroot/src", "zroot/src@b")],
)
def test_run_check_mode_new_dataset(zfs_clone, origin, want_origin):
    fake = FakeZFS(
        datasets={"zroot/jail": ("-", "/jail")},
        snapshots={"zroot/src": ["zroot/src@a", "zroot/src@b"]},
        check_mode=True,
    )
    params = dict(name="zroot/jail/dst", origin=origin, props={})

    got = zfs_clone.run(fake, params)

    assert fake.cloned == []
    assert "zroot/jail/dst" not in fake.datasets
    assert got["name"] == "zroot/jail/dst"
    assert got["origin"] == want_origin
    assert got["mountpoint"] == "/jail/dst"
    assert got["changed"]


def test_run_check_mode_missing_parent(zfs_clone):
    fake = FakeZFS(snapshots={"zroot/src": ["zroot/src@a"]}, check_mode=True)
    params = dict(name="zroot/dst", origin="zroot/src@a", props={})

    got = zfs_clone.run(fake, params)

    assert got["mountpoint"] == "/zroot/dst"
    assert got["changed"]


def test_run_check_mode_existing_dataset(zfs_clone):
    fake = FakeZFS(
        datasets={"zroot/dst": ("zroot/src@a", "/dst")}, check_mode=True
    )
    params = dict(name="zroot/dst", origin="zroot/src@a", props={})

    got = zfs_clone.run(fake, params)

    assert got["mountpoint"] == "/dst"
    assert not got["changed"]


@pytest.mark.parametrize("origin", ["zroot/src@a", "zroot/src"])
def test_run_existing_dataset_is_idempotent(zfs_clone, origin):
    fake = FakeZFS(
        datasets={"zroot/dst": ("zroot/src@a", "/dst")},
        snapshots={"zroot/src": ["zroot/src@a"]},
    )
    params = dict(name="zroot/dst", origin=origin, props={})

    got = zfs_clone.run(fake, params)

    assert fake.cloned == []
    assert got["name"] == "zroot/dst"
    assert got["origin"] == "zroot/src@a"
    assert got["mountpoint"] == "/dst"
    assert not got["changed"]


def test_run_existing_dataset_origin_mismatch(zfs_clone):
    fake = FakeZFS(datasets={"zroot/dst": ("zroot/src@a", "/dst")})
    params = dict(name="zroot/dst", origin="zroot/src@b", props={})

    with pytest.raises(zfs_clone.OriginMismatchError) as exc:
        zfs_clone.run(fake, params)

    assert exc.value.dset == "zroot/dst"
    assert exc.value.origin == "zroot/src@a"
    assert exc.value.want_origin == "zroot/src@b"
    assert fake.cloned == []


def test_run_origin_without_snapshots(zfs_clone):
    fake = FakeZFS(snapshots={"zroot/src": []})
    params = dict(name="zroot/dst", origin="zroot/src", props={})

    with pytest.raises(zfs_clone.SnapshotNotFoundError):
        zfs_clone.run(fake, params)

    assert fake.cloned == []


@pytest.mark.parametrize(
    "origin, want_dataset",
    [
        pytest.param("zroot/src", "zroot/src", id="origin dataset"),
        pytest.param("zroot/src@a", "zroot/src@a", id="origin snapshot"),
    ],
)
def test_run_origin_does_not_exist(zfs_clone, origin, want_dataset):
    fake = FakeZFS()
    params = dict(name="zroot/dst", origin=origin, props={})

    with pytest.raises(zfs.DatasetNotExistError) as exc:
        zfs_clone.run(fake, params)

    assert exc.value.dataset == want_dataset
    assert fake.cloned == []


def test_run_get_error_propagates(zfs_clone):
    fake = FakeZFS(
        snapshots={"zroot/src": ["zroot/src@a"]},
        get_errors={"zroot/dst": "permission denied"},
    )
    params = dict(name="zroot/dst", origin="zroot/src@a", props={})

    with pytest.raises(zfs.CommandError):
        zfs_clone.run(fake, params)

    assert fake.cloned == []
