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


class FakeCommand:
    """Records pw(8) commands and answers each with the same result."""

    def __init__(
        self,
        rc: int = os.EX_OK,
        stdout: str = "",
        stderr: str = "",
        check_mode: bool = False,
    ) -> None:
        self.rc = rc
        self.stdout = stdout
        self.stderr = stderr
        self.check_mode = check_mode
        self.commands: list[list[str]] = []

    def run_command(self, cmd: Sequence[str]) -> tuple[int, str, str]:
        self.commands.append(list(cmd))
        return self.rc, self.stdout, self.stderr


def _user(um):
    return um.User(
        name="foo",
        id=1001,
        gid=1001,
        gecos="Foo",
        home="/home/foo",
        shell="/bin/sh",
    )


def _group(um):
    return um.Group(name="wheel", id=0, users=frozenset(["foo"]))


_USER_ARGS = [
    "-c", "Foo",
    "-m",
    "-g", "1001",
    "-d", "/home/foo",
    "-n", "foo",
    "-s", "/bin/sh",
    "-u", "1001",
]  # fmt: skip


@pytest.mark.parametrize(
    "rootdir, want_prefix",
    [
        pytest.param(None, ["/usr/sbin/pw"], id="no rootdir"),
        pytest.param("/jail", ["/usr/sbin/pw", "-R", "/jail"], id="rootdir"),
    ],
)
@pytest.mark.parametrize(
    "call, want_args",
    [
        pytest.param(
            lambda um, pw: pw.useradd(_user(um)),
            ["useradd", *_USER_ARGS],
            id="useradd",
        ),
        pytest.param(
            lambda um, pw: pw.usermod(_user(um)),
            ["usermod", *_USER_ARGS],
            id="usermod",
        ),
        pytest.param(
            lambda um, pw: pw.groupadd(_group(um)),
            ["groupadd", "-g", "0", "-n", "wheel"],
            id="groupadd",
        ),
        pytest.param(
            lambda um, pw: pw.groupmod(_group(um)),
            ["groupmod", "-g", "0", "-n", "wheel", "-m", "foo"],
            id="groupmod",
        ),
        pytest.param(
            lambda um, pw: pw.groupmod(
                um.Group(name="wheel", id=0, users=frozenset())
            ),
            ["groupmod", "-g", "0", "-n", "wheel"],
            id="groupmod no members",
        ),
    ],
)
def test_pw_write(user_migrate, rootdir, want_prefix, call, want_args):
    fake = FakeCommand()
    pw = user_migrate.PW(fake, rootdir=rootdir)

    call(user_migrate, pw)

    assert fake.commands == [want_prefix + want_args]
    assert pw.changed


@pytest.mark.parametrize(
    "call, want",
    [
        pytest.param(
            lambda um, pw: pw.useradd(_user(um)),
            {
                "before_header": "user: foo",
                "before": {"state": "absent"},
                "after_header": "user: foo",
                "after": {"state": "present"},
            },
            id="useradd",
        ),
        pytest.param(
            lambda um, pw: pw.usermod(_user(um)),
            {
                "before_header": "user: foo",
                "before": {"state": "present"},
                "after_header": "user: foo",
                "after": {"state": "updated"},
            },
            id="usermod",
        ),
        pytest.param(
            lambda um, pw: pw.groupadd(_group(um)),
            {
                "before_header": "group: wheel",
                "before": {"state": "absent"},
                "after_header": "group: wheel",
                "after": {"state": "present"},
            },
            id="groupadd",
        ),
        pytest.param(
            lambda um, pw: pw.groupmod(_group(um)),
            {
                "before_header": "group: wheel",
                "before": {"state": "present"},
                "after_header": "group: wheel",
                "after": {"state": "updated"},
            },
            id="groupmod",
        ),
    ],
)
@pytest.mark.parametrize(
    "check_mode",
    [
        pytest.param(False, id="apply"),
        pytest.param(True, id="check mode"),
    ],
)
def test_pw_write_diff(user_migrate, call, want, check_mode):
    fake = FakeCommand(check_mode=check_mode)
    pw = user_migrate.PW(fake)

    call(user_migrate, pw)

    assert pw.diff == [want]
    assert pw.changed
    assert bool(fake.commands) != check_mode


@pytest.mark.parametrize(
    "call, error, want_msg",
    [
        pytest.param(
            lambda um, pw: pw.useradd(_user(um)),
            "UserAddError",
            "failed to add user foo\nboom",
            id="useradd",
        ),
        pytest.param(
            lambda um, pw: pw.usermod(_user(um)),
            "UserModError",
            "failed to modify user foo\nboom",
            id="usermod",
        ),
        pytest.param(
            lambda um, pw: pw.groupadd(_group(um)),
            "GroupAddError",
            "failed to add group wheel\nboom",
            id="groupadd",
        ),
        pytest.param(
            lambda um, pw: pw.groupmod(_group(um)),
            "GroupModError",
            "failed to modify group wheel\nboom",
            id="groupmod",
        ),
        pytest.param(
            lambda um, pw: pw.usershow_all(),
            "UserShowError",
            "failed to show user\nboom",
            id="usershow",
        ),
        pytest.param(
            lambda um, pw: pw.groupshow_all(),
            "GroupShowError",
            "failed to show group\nboom",
            id="groupshow",
        ),
    ],
)
def test_pw_error(user_migrate, call, error, want_msg):
    fake = FakeCommand(rc=1, stderr="boom\n")
    pw = user_migrate.PW(fake)

    with pytest.raises(getattr(user_migrate, error)) as ex:
        call(user_migrate, pw)

    assert str(ex.value) == want_msg
    assert not pw.changed
    assert not pw.diff


@pytest.mark.parametrize(
    "rootdir, want_prefix",
    [
        pytest.param(None, ["/usr/sbin/pw"], id="no rootdir"),
        pytest.param("/jail", ["/usr/sbin/pw", "-R", "/jail"], id="rootdir"),
    ],
)
@pytest.mark.parametrize(
    "call, stdout, want_args, want",
    [
        pytest.param(
            lambda pw: pw.usershow_all(),
            "foo:*:1001:1001::0:0:Foo:/home/foo:/bin/sh\n",
            ["usershow", "-a"],
            lambda um: [_user(um)],
            id="usershow",
        ),
        pytest.param(
            lambda pw: pw.groupshow_all(),
            "wheel:*:0:foo\n",
            ["groupshow", "-a"],
            lambda um: [_group(um)],
            id="groupshow",
        ),
        pytest.param(
            lambda pw: pw.usershow_all(),
            "",
            ["usershow", "-a"],
            lambda um: [],
            id="usershow empty",
        ),
    ],
)
def test_pw_show_all(
    user_migrate, rootdir, want_prefix, call, stdout, want_args, want
):
    fake = FakeCommand(stdout=stdout)
    pw = user_migrate.PW(fake, rootdir=rootdir)

    got = call(pw)

    assert got == want(user_migrate)
    assert fake.commands == [want_prefix + want_args]
    assert not pw.changed


def test_pw_groupmod_adds_members(user_migrate):
    commands: list[Sequence[str]] = []

    def run_command(cmd: Sequence[str]) -> tuple[int, str, str]:
        commands.append(cmd)
        return os.EX_OK, "", ""

    module = FakeRunner(run_command=run_command, check_mode=False)
    pw = user_migrate.PW(module)
    group = user_migrate.Group(name="wheel", id=0, users=frozenset(["foo"]))

    pw.groupmod(group)

    cmd = commands[0]
    assert "-M" not in cmd
    assert cmd[cmd.index("-m") + 1] == "foo"


def test_user_from_passwd(user_migrate):
    want = user_migrate.User(
        name="root",
        id=1,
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
    want = user_migrate.Group(name="group", id=1, users=users)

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


_SRC_PASSWD = """\
root:*:0:0::0:0:Charlie &:/root:/bin/sh
foo:*:1001:1001::0:0:Foo:/home/foo:/bin/sh
bar:*:1002:1002::0:0:Bar:/home/bar:/bin/sh
"""

_SRC_GROUP = """\
wheel:*:0:root,foo
foo:*:1001:
bar:*:1002:
staff:*:20:bar
"""


class FakePW:
    """Answers pw(8) list commands from a database per rootdir.

    It records the write commands as (rootdir, command, name, members), where
    members are the sorted users of groupmod -m, or empty for other commands.
    """

    def __init__(
        self, dbs: dict[str | None, tuple[str, str]], check_mode: bool = False
    ) -> None:
        self.dbs = dbs
        self.check_mode = check_mode
        self.writes: list[tuple[str | None, str, str, tuple[str, ...]]] = []

    def run_command(self, cmd: Sequence[str]) -> tuple[int, str, str]:
        rootdir, args = None, list(cmd[1:])
        if args[0] == "-R":
            rootdir, args = args[1], args[2:]

        if args == ["usershow", "-a"]:
            return os.EX_OK, self.dbs[rootdir][0], ""
        if args == ["groupshow", "-a"]:
            return os.EX_OK, self.dbs[rootdir][1], ""

        members: tuple[str, ...] = ()
        if args[0] == "groupmod":
            members = tuple(sorted(args[args.index("-m") + 1].split(",")))
        self.writes.append(
            (rootdir, args[0], args[args.index("-n") + 1], members)
        )
        return os.EX_OK, "", ""


def test_migrate_no_users(user_migrate):
    fake = FakePW({})
    um = user_migrate.UserMigrator(fake)

    um.migrate([], "/jail")

    assert not fake.writes
    assert not um.changed


@pytest.mark.parametrize(
    "src, users, want",
    [
        pytest.param(("", ""), ["foo"], ["foo"], id="empty source"),
        pytest.param(
            (_SRC_PASSWD, _SRC_GROUP),
            ["foo", "baz", "qux"],
            ["baz", "qux"],
            id="missing users",
        ),
    ],
)
def test_migrate_user_not_found(user_migrate, src, users, want):
    fake = FakePW({None: src})
    um = user_migrate.UserMigrator(fake)

    with pytest.raises(user_migrate.UserNotFoundError) as ex:
        um.migrate(users, "/jail")

    assert ex.value.users == want
    assert not fake.writes
    assert not um.changed


@pytest.mark.parametrize(
    "users, want",
    [
        pytest.param(
            ["foo"],
            [
                ("groupadd", "wheel", ()),
                ("groupadd", "foo", ()),
                ("useradd", "foo", ()),
                ("groupmod", "wheel", ("foo",)),
            ],
            id="skip non-requested members",
        ),
        pytest.param(
            ["root", "foo"],
            [
                ("groupadd", "wheel", ()),
                ("groupadd", "foo", ()),
                ("useradd", "root", ()),
                ("useradd", "foo", ()),
                ("groupmod", "wheel", ("foo", "root")),
            ],
            id="share group",
        ),
        pytest.param(
            ["foo", "bar"],
            [
                ("groupadd", "wheel", ()),
                ("groupadd", "foo", ()),
                ("groupadd", "bar", ()),
                ("groupadd", "staff", ()),
                ("useradd", "foo", ()),
                ("useradd", "bar", ()),
                ("groupmod", "wheel", ("foo",)),
                ("groupmod", "staff", ("bar",)),
            ],
            id="many groups",
        ),
    ],
)
def test_migrate_add(user_migrate, tmp_path, users, want):
    dest = str(tmp_path / "jail")
    fake = FakePW({None: (_SRC_PASSWD, _SRC_GROUP)})
    um = user_migrate.UserMigrator(fake)

    um.migrate(users, dest)

    assert fake.writes == [(dest, *w) for w in want]
    assert um.changed


@pytest.mark.parametrize(
    "users, dst, want",
    [
        pytest.param(
            ["foo"],
            (
                "foo:*:1001:1001::0:0:Foo:/home/foo:/bin/csh\n",
                "wheel:*:0:root,foo\nfoo:*:1001:\n",
            ),
            [("usermod", "foo", ())],
            id="user",
        ),
        pytest.param(
            ["foo"],
            (
                "foo:*:1001:1001::0:0:Foo:/home/foo:/bin/sh\n",
                "wheel:*:0:root\nfoo:*:1001:\n",
            ),
            [("groupmod", "wheel", ("foo",))],
            id="join existing group",
        ),
        pytest.param(
            ["bar"],
            (
                "bar:*:1002:1002::0:0:Bar:/home/bar:/bin/sh\n",
                "bar:*:1002:\n",
            ),
            [("groupadd", "staff", ()), ("groupmod", "staff", ("bar",))],
            id="join new group",
        ),
    ],
)
def test_migrate_modify(user_migrate, tmp_path, users, dst, want):
    dest = str(tmp_path)
    fake = FakePW({None: (_SRC_PASSWD, _SRC_GROUP), dest: dst})
    um = user_migrate.UserMigrator(fake)

    um.migrate(users, dest)

    assert fake.writes == [(dest, *w) for w in want]
    assert um.changed


@pytest.mark.parametrize(
    "dst_group",
    [
        pytest.param(_SRC_GROUP, id="same"),
        pytest.param(
            _SRC_GROUP.replace("wheel:*:0:root,foo", "wheel:*:0:root,foo,baz"),
            id="more members",
        ),
    ],
)
def test_migrate_up_to_date(user_migrate, tmp_path, dst_group):
    dest = str(tmp_path)
    fake = FakePW(
        {None: (_SRC_PASSWD, _SRC_GROUP), dest: (_SRC_PASSWD, dst_group)}
    )
    um = user_migrate.UserMigrator(fake)

    um.migrate(["root", "foo"], dest)

    assert not fake.writes
    assert not um.changed
    assert not um.diff


@pytest.mark.parametrize(
    "dst, error",
    [
        pytest.param(
            ("", "wheel:*:5:\n"),
            "InvalidGroupError",
            id="group name with another gid",
        ),
        pytest.param(
            ("", "admin:*:0:\n"),
            "InvalidGroupError",
            id="group gid with another name",
        ),
        pytest.param(
            ("foo:*:2001:1001::0:0:Foo:/home/foo:/bin/sh\n", ""),
            "InvalidUserError",
            id="user name with another uid",
        ),
        pytest.param(
            ("baz:*:1001:1001::0:0:Baz:/home/baz:/bin/sh\n", ""),
            "InvalidUserError",
            id="user uid with another name",
        ),
        pytest.param(
            ("foo:*:1001:20::0:0:Foo:/home/foo:/bin/sh\n", ""),
            "InvalidUserError",
            id="user with another primary gid",
        ),
    ],
)
def test_migrate_conflict(user_migrate, tmp_path, dst, error):
    dest = str(tmp_path)
    fake = FakePW({None: (_SRC_PASSWD, _SRC_GROUP), dest: dst})
    um = user_migrate.UserMigrator(fake)

    with pytest.raises(getattr(user_migrate, error)):
        um.migrate(["foo"], dest)

    assert not fake.writes
    assert not um.changed


def test_migrate_check_mode(user_migrate, tmp_path):
    dest = str(tmp_path / "jail")
    fake = FakePW({None: (_SRC_PASSWD, _SRC_GROUP)}, check_mode=True)
    um = user_migrate.UserMigrator(fake)

    um.migrate(["foo"], dest)

    assert not fake.writes
    assert [(d["after_header"], d["after"]["state"]) for d in um.diff] == [
        ("group: wheel", "present"),
        ("group: foo", "present"),
        ("user: foo", "present"),
        ("group: wheel", "updated"),
    ]
    assert um.changed
