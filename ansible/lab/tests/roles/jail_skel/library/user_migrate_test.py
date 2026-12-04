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
from typing import Callable, Sequence
from unittest import mock

import pytest

_MODULE_PATH = (
    pathlib.Path(__file__).parents[4]
    / "roles/jail_skel/library/user_migrate.py"
)


@pytest.fixture
def user_migrate():
    """Loads user_migrate.py with a fake ansible.module_utils.basic.

    See zfs_create_test.py for why the fake is needed.
    """
    fake_basic = types.SimpleNamespace(AnsibleModule=object)
    with mock.patch.dict(
        sys.modules, {"ansible.module_utils.basic": fake_basic}
    ):
        spec = importlib.util.spec_from_file_location(
            "user_migrate", _MODULE_PATH
        )
        assert spec is not None
        assert spec.loader is not None
        mod = importlib.util.module_from_spec(spec)
        # dataclasses look the module up by name while it executes.
        sys.modules["user_migrate"] = mod
        spec.loader.exec_module(mod)
        yield mod


@pytest.mark.parametrize(
    "users, want",
    [
        pytest.param(["foo"], "users 'foo' not found", id="one"),
        pytest.param(["foo", "bar"], "users 'foo,bar' not found", id="many"),
    ],
)
def test_user_not_found_error(user_migrate, users, want):
    err = user_migrate.UserNotFoundError(*users)

    assert str(err) == want
    assert err.users == users


@dataclasses.dataclass(frozen=True)
class FakeRunner:
    run_command: Callable[[Sequence[str]], tuple[int, str, str]]
    check_mode: bool


def test_pw_rootdir_defaults_to_none(user_migrate):
    commands: list[Sequence[str]] = []

    def run_command(cmd: Sequence[str]) -> tuple[int, str, str]:
        commands.append(cmd)
        return os.EX_OK, "", ""

    module = FakeRunner(run_command=run_command, check_mode=False)
    pw = user_migrate.PW(module)
    user = user_migrate.User(
        name="foo", uid=1001, gid=1001, gecos="", home="/home/foo", shell="sh"
    )

    pw.useradd(user, set())

    assert user_migrate.PW.Flag.ROOTDIR not in commands[0]


@pytest.mark.parametrize(
    "groups, want_msg",
    [
        pytest.param(set(), "failed to add user foo\nboom", id="no groups"),
        pytest.param(
            {20, 10},
            "failed to add user foo with supplemental groups 10,20\nboom",
            id="groups",
        ),
    ],
)
def test_pw_useradd_error_reports_groups(user_migrate, groups, want_msg):
    def run_command(cmd: Sequence[str]) -> tuple[int, str, str]:
        return 1, "", "boom"

    module = FakeRunner(run_command=run_command, check_mode=False)
    pw = user_migrate.PW(module)
    user = user_migrate.User(
        name="foo", uid=1001, gid=1001, gecos="", home="/home/foo", shell="sh"
    )

    with pytest.raises(user_migrate.UserAddError) as exc:
        pw.useradd(user, groups)

    assert str(exc.value) == want_msg
    assert exc.value.user == user
    assert exc.value.supplemental_groups == sorted(groups)
    assert not pw.changed


def test_user_from_passwd(user_migrate):
    want = user_migrate.User(
        name="root",
        uid=1,
        gid=2,
        gecos="Charlie &",
        home="/root",
        shell="/bin/sh",
    )

    got = user_migrate.User.from_passwd(
        "root:*:1:2::0:0:Charlie &:/root:/bin/sh"
    )

    assert got == want


@pytest.mark.parametrize(
    "record",
    [
        pytest.param(
            "root:*:1:2::0:0:Charlie &:/root",
            id="missing shell",
        ),
        pytest.param(
            "root:*:a:2::0:0:Charlie &:/root:/bin/sh",
            id="uid is not int",
        ),
        pytest.param(
            "root:*:1:a::0:0:Charlie &:/root:/bin/sh",
            id="gid is not int",
        ),
    ],
)
def test_user_from_passwd_error(user_migrate, record):
    with pytest.raises(user_migrate.PasswdRecordError) as ex:
        user_migrate.User.from_passwd(record)

    assert ex.value.record == record


@pytest.mark.parametrize(
    "record, users",
    [
        pytest.param("group:*:1:", frozenset(), id="no users"),
        pytest.param("group:*:1:a,b", frozenset(["a", "b"]), id="users"),
    ],
)
def test_group_from_group(user_migrate, record, users):
    want = user_migrate.Group(name="group", gid=1, users=users)

    got = user_migrate.Group.from_group(record)

    assert got == want


@pytest.mark.parametrize(
    "record",
    [
        pytest.param(
            "group:*:1",
            id="missing users",
        ),
        pytest.param(
            "group:*:z:a,b",
            id="gid is not int",
        ),
    ],
)
def test_group_from_group_error(user_migrate, record):
    with pytest.raises(user_migrate.GroupRecordError) as ex:
        user_migrate.Group.from_group(record)

    assert ex.value.record == record
