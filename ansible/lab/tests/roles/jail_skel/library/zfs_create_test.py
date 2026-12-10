# Copyright 2026 Samvel Khalatyan. All rights reserved.
#
# Use of this source code is governed by a BSD-style
# license that can be found in the LICENSE file.

from __future__ import annotations

import dataclasses
import importlib.util
import os
import pathlib
import sys
import types
from typing import Any, Sequence
from unittest import mock

import pytest

# Import before the fixture patches sys.modules so that the module under test
# and the tests share the same exception classes.
from ansible_collections.lab.zfs.plugins.module_utils import zfs

_MODULE_PATH = (
    pathlib.Path(__file__).parents[4] / "roles/jail_skel/library/zfs_create.py"
)


@pytest.fixture
def zfs_create():
    """Loads zfs_create.py with a fake ansible.module_utils.basic.

    Under importlib import mode the local ansible/ folder shadows the installed
    ansible package, so ansible.module_utils.basic is unavailable. The module
    under test only needs the AnsibleModule name at import time. sys.modules is
    restored when the test ends.
    """
    fake_basic = types.SimpleNamespace(AnsibleModule=object)
    with mock.patch.dict(
        sys.modules, {"ansible.module_utils.basic": fake_basic}
    ):
        spec = importlib.util.spec_from_file_location(
            "zfs_create", _MODULE_PATH
        )
        assert spec is not None
        assert spec.loader is not None
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        yield mod


@dataclasses.dataclass(frozen=True)
class FakeRunner:
    """Fakes `zfs get` and `zfs create` over a set of existing datasets.

    mountpoints maps a dataset name to its mountpoint. get_errors maps a
    dataset name to the stderr of a failed `zfs get`. created records the
    datasets passed to `zfs create`. A created dataset gets a mountpoint under
    its parent's mountpoint.
    """

    check_mode: bool
    mountpoints: dict[str, str]
    get_errors: dict[str, str] = dataclasses.field(default_factory=dict)
    created: list[str] = dataclasses.field(default_factory=list)

    def run_command(self, cmd: Sequence[str]) -> tuple[int, str, str]:
        if "get" in cmd:
            name = cmd[-1]
            if name in self.get_errors:
                return 1, "", self.get_errors[name]
            mountpoint = self.mountpoints.get(name)
            if mountpoint is None:
                return 1, "", f"cannot open '{name}': dataset does not exist"
            return os.EX_OK, mountpoint + "\n", ""
        if "create" in cmd:
            name = cmd[-1]
            self.created.append(name)
            parent, base = os.path.split(name)
            if parent in self.mountpoints:
                self.mountpoints[name] = os.path.join(
                    self.mountpoints[parent], base
                )
        return os.EX_OK, "", ""


@dataclasses.dataclass(frozen=True)
class FakeAnsibleModule(FakeRunner):
    """Fakes AnsibleModule for main().

    params holds the module parameters. exited and failed record the keyword
    arguments of exit_json and fail_json calls.
    """

    params: dict[str, Any] = dataclasses.field(default_factory=dict)
    exited: list[dict[str, Any]] = dataclasses.field(default_factory=list)
    failed: list[dict[str, Any]] = dataclasses.field(default_factory=list)

    def exit_json(self, **kwargs: Any) -> None:
        self.exited.append(kwargs)

    def fail_json(self, **kwargs: Any) -> None:
        self.failed.append(kwargs)


@pytest.mark.parametrize(
    "mountpoints, dset, want_mountpoint",
    [
        pytest.param(
            {"zroot/foo": "/example/foo"},
            "zroot/foo",
            "/example/foo",
            id="existing",
        ),
        pytest.param(
            {"zroot/foo": "/example/foo"},
            "zroot/foo/bar/baz",
            "/example/foo/bar/baz",
            id="missing_children",
        ),
    ],
)
def test_get_mountpoint_in_check_mode(
    zfs_create, mountpoints, dset, want_mountpoint
):
    module = FakeRunner(mountpoints=mountpoints, check_mode=True)
    zfs_cli = zfs.ZFS(module)

    got = zfs_create.get_mountpoint_in_check_mode(zfs_cli, dset)

    assert got == want_mountpoint


def test_get_mountpoint_in_check_mode_no_parent(zfs_create):
    module = FakeRunner(mountpoints={}, check_mode=True)
    zfs_cli = zfs.ZFS(module)

    with pytest.raises(zfs.DatasetNotExistError) as exc:
        zfs_create.get_mountpoint_in_check_mode(zfs_cli, "zroot/foo")

    assert exc.value.dataset == "zroot"


def test_run_check_mode_new_dataset(zfs_create):
    module = FakeRunner(
        mountpoints={"zroot/foo": "/example/foo"}, check_mode=True
    )
    params = dict(name="zroot/foo/bar", props={}, parent_props={})

    got = zfs_create.run(module, params)

    assert module.created == []
    assert got["mountpoint"] == "/example/foo/bar"
    assert got["changed"]


def test_run_existing_dataset(zfs_create):
    module = FakeRunner(
        mountpoints={"zroot/foo": "/example/foo"}, check_mode=False
    )
    params = dict(name="zroot/foo", props={}, parent_props={})

    got = zfs_create.run(module, params)

    assert module.created == []
    assert got["name"] == "zroot/foo"
    assert got["mountpoint"] == "/example/foo"
    assert not got["changed"]
    assert got["diff"] == []


def test_run_get_error_propagates(zfs_create):
    module = FakeRunner(
        mountpoints={},
        get_errors={"zroot/foo": "permission denied"},
        check_mode=False,
    )
    params = dict(name="zroot/foo", props={}, parent_props={})

    with pytest.raises(zfs.CommandError):
        zfs_create.run(module, params)

    assert module.created == []


def test_run_new_dataset(zfs_create):
    module = FakeRunner(
        mountpoints={"zroot/foo": "/example/foo"}, check_mode=False
    )
    params = dict(name="zroot/foo/bar", props={}, parent_props={})

    got = zfs_create.run(module, params)

    assert module.created == ["zroot/foo/bar"]
    assert got["mountpoint"] == "/example/foo/bar"
    assert got["changed"]


def test_main_creates_dataset(zfs_create, monkeypatch):
    module = FakeAnsibleModule(
        mountpoints={"zroot/foo": "/example/foo"},
        check_mode=False,
        params=dict(
            name="zroot/foo/bar",
            props={"canmount": None, "readonly": "on"},
            parent_props={},
        ),
    )
    monkeypatch.setattr(
        zfs_create.basic, "AnsibleModule", lambda **_: module, raising=False
    )

    zfs_create.main()

    assert module.created == ["zroot/foo/bar"]
    assert module.failed == []
    (got,) = module.exited
    assert got["name"] == "zroot/foo/bar"
    assert got["mountpoint"] == "/example/foo/bar"
    assert got["changed"]


def test_main_lab_error(zfs_create, monkeypatch):
    module = FakeAnsibleModule(
        mountpoints={},
        get_errors={"zroot/foo": "permission denied"},
        check_mode=False,
        params=dict(name="zroot/foo", props={}, parent_props={}),
    )
    monkeypatch.setattr(
        zfs_create.basic, "AnsibleModule", lambda **_: module, raising=False
    )

    zfs_create.main()

    assert module.exited == []
    (got,) = module.failed
    assert "permission denied" in got["msg"]


def test_main_unexpected_error(zfs_create, monkeypatch):
    module = FakeAnsibleModule(
        mountpoints={},
        check_mode=False,
        params=dict(name="zroot/foo", props={}, parent_props={}),
    )
    monkeypatch.setattr(
        zfs_create.basic, "AnsibleModule", lambda **_: module, raising=False
    )

    def run(*_):
        raise RuntimeError("test error")

    monkeypatch.setattr(zfs_create, "run", run)

    zfs_create.main()

    assert module.exited == []
    (got,) = module.failed
    assert "RuntimeError: test error" in got["msg"]
