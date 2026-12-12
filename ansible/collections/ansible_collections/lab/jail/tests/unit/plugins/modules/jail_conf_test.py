# Copyright 2026 Samvel Khalatyan. All rights reserved.
#
# Use of this source code is governed by a BSD-style
# license that can be found in the LICENSE file.

from __future__ import annotations

import dataclasses
import os
import tempfile
import typing

import pytest
from ansible.module_utils import basic
from ansible_collections.lab.general.plugins.module_utils import error
from ansible_collections.lab.jail.plugins.modules import jail_conf

_TEST_CONFIG = "/etc/jail.conf.d/test.conf"

_TEST_ENABLE_PARAMS = [
    pytest.param(
        """\
example {
  # flags
}
""",
        """\
example {
  # flags
  test.flag;
}
""",
        id="enable missing flag",
    ),
    pytest.param(
        """\
example {
  # flags
  # test.flag
}
""",
        """\
example {
  # flags
  test.flag;
  # test.flag
}
""",
        id="enable commented flag",
    ),
    pytest.param(
        """\
example {
  # flags
  test.flag;
}
""",
        """\
example {
  # flags
  test.flag;
}
""",
        id="noop already enabled",
    ),
    pytest.param(
        """\
example {
  # flags
test.flag;
}
""",
        """\
example {
  # flags
test.flag;
}
""",
        id="noop already enabled without indent",
    ),
    pytest.param(
        """\
example {
  # flags
  test.flag = true;
}
""",
        """\
example {
  # flags
  test.flag;
}
""",
        id="normalize value",
    ),
    pytest.param(
        """\
example {
  # flags
  test.flag = True;
}
""",
        """\
example {
  # flags
  test.flag;
}
""",
        id="normalize value in mixed case",
    ),
    pytest.param(
        """\
example {
  # flags
  test.flag = "true";
}
""",
        """\
example {
  # flags
  test.flag;
}
""",
        id="normalize value in double quotes",
    ),
    pytest.param(
        """\
example {
  # flags
  test.flag = 'true';
}
""",
        """\
example {
  # flags
  test.flag;
}
""",
        id="normalize value in single quotes",
    ),
    pytest.param(
        """\
example {
  # flags
  test.flag = "true';
}
""",
        """\
example {
  # flags
  test.flag;
}
""",
        id="normalize value in mismatched quotes",
    ),
    pytest.param(
        """\
example {
  # flags
  test.flag;
  test.flag;
}
""",
        """\
example {
  # flags
  test.flag;
}
""",
        id="normalize duplicates",
    ),
    pytest.param(
        """\
example {
  # flags
  test.noflag;
  test.flag;
}
""",
        """\
example {
  # flags
  test.flag;
}
""",
        id="normalize when last state is enabled",
    ),
    pytest.param(
        """\
example {
  # flags
  test.noflag = false;
}
""",
        """\
example {
  # flags
  test.flag;
}
""",
        id="normalize double negation",
    ),
    pytest.param(
        """\
example {
  # flags
  test.flag;
  test.noflag;
}
""",
        """\
example {
  # flags
  test.flag;
}
""",
        id="flip when last state is disabled",
    ),
    pytest.param(
        """\
example {
  # flags
  test.noflag;
}
""",
        """\
example {
  # flags
  test.flag;
}
""",
        id="flip negated flag",
    ),
    pytest.param(
        """\
example {
  # flags
  test.flag = false;
}
""",
        """\
example {
  # flags
  test.flag;
}
""",
        id="flip disabled by value",
    ),
    pytest.param(
        """\
example {
  # flags
  test.flag = "false";
}
""",
        """\
example {
  # flags
  test.flag;
}
""",
        id="flip disabled by value in double quotes",
    ),
    pytest.param(
        """\
example {
  # flags
  test.flag = 'false';
}
""",
        """\
example {
  # flags
  test.flag;
}
""",
        id="flip disabled by value in single quotes",
    ),
    pytest.param(
        """\
example {
  # flags
  notest.flag;
}
""",
        """\
example {
  # flags
  test.flag;
  notest.flag;
}
""",
        id="negate only the last name component",
    ),
    pytest.param(
        """\
example {
  # flags
  Test.flag;
}
""",
        """\
example {
  # flags
  test.flag;
  Test.flag;
}
""",
        id="flag is case sensitive",
    ),
    pytest.param(
        """\
example {
  # flags
  test.flagother;
}
""",
        """\
example {
  # flags
  test.flag;
  test.flagother;
}
""",
        id="match exact flag name",
    ),
    pytest.param(
        """\
example {
  # flags
  test.flag.other;
}
""",
        """\
example {
  # flags
  test.flag;
  test.flag.other;
}
""",
        id="do not match flag prefix",
    ),
    pytest.param(
        """\
example {
  test.flag.other;
}
""",
        """\
example {
  test.flag.other;
  test.flag;
}
""",
        id="insert before closing brace when no marker",
    ),
]


@pytest.mark.parametrize(
    "conf,want",
    _TEST_ENABLE_PARAMS,
)
def test_enable(conf: str, want: str):
    lines = conf.splitlines(keepends=True)

    got = jail_conf.update_conf(lines, {jail_conf.Flag._TEST: True})

    assert got == want.splitlines(keepends=True)


_TEST_DISABLE_PARAMS = [
    pytest.param(
        """\
example {
  # flags
}
""",
        """\
example {
  # flags
  test.noflag;
}
""",
        id="disable missing flag",
    ),
    pytest.param(
        """\
example {
  # flags
  test.noflag;
}
""",
        """\
example {
  # flags
  test.noflag;
}
""",
        id="noop already disabled",
    ),
    pytest.param(
        """\
example {
  # flags
  test.flag = false;
}
""",
        """\
example {
  # flags
  test.noflag;
}
""",
        id="normalize value",
    ),
    pytest.param(
        """\
example {
  # flags
  test.flag = "false";
}
""",
        """\
example {
  # flags
  test.noflag;
}
""",
        id="normalize value in double quotes",
    ),
    pytest.param(
        """\
example {
  # flags
  test.noflag = true;
}
""",
        """\
example {
  # flags
  test.noflag;
}
""",
        id="normalize negated flag with value",
    ),
    pytest.param(
        """\
example {
  # flags
  test.flag;
}
""",
        """\
example {
  # flags
  test.noflag;
}
""",
        id="flip enabled flag",
    ),
    pytest.param(
        """\
example {
  # flags
  test.flag = true;
}
""",
        """\
example {
  # flags
  test.noflag;
}
""",
        id="flip enabled by value",
    ),
    pytest.param(
        """\
example {
  # flags
  test.flag = "true";
}
""",
        """\
example {
  # flags
  test.noflag;
}
""",
        id="flip enabled by value in double quotes",
    ),
]


@pytest.mark.parametrize(
    "conf,want",
    _TEST_DISABLE_PARAMS,
)
def test_disable(conf: str, want: str):
    lines = conf.splitlines(keepends=True)

    got = jail_conf.update_conf(lines, {jail_conf.Flag._TEST: False})

    assert got == want.splitlines(keepends=True)


@dataclasses.dataclass(frozen=True)
class FakeModule:
    """Fakes AnsibleModule with the attributes run() uses.

    The fake jail(8) validation succeeds. commands records every command that
    runs.
    """

    params: dict
    check_mode: bool = False
    tmpdir: str = dataclasses.field(default_factory=tempfile.gettempdir)
    commands: list[list[str]] = dataclasses.field(default_factory=list)

    def run_command(self, cmd: list[str]) -> tuple[int, str, str]:
        self.commands.append(cmd)
        return (os.EX_OK, "", "")

    def atomic_move(self, src: str, dest: str, **_: object) -> None:
        os.replace(src, dest)


def new_module(**flags: bool | None) -> basic.AnsibleModule:
    """Return a module for the "test" jail, with flags None when empty."""
    module = FakeModule(params={"name": "test", "flags": flags or None})
    return typing.cast(basic.AnsibleModule, module)


_CONF = """\
example {
  # flags
}
"""


def test_run_changed(fs):
    fs.create_file(_TEST_CONFIG, contents=_CONF)
    module = new_module(allow_mount=True, allow_chflags=None)

    res = jail_conf.run(module)

    assert res["changed"]
    with open(_TEST_CONFIG) as f:
        got = f.read()
    assert (
        got
        == """\
example {
  # flags
  allow.mount;
}
"""
    )


def test_run_noop(fs):
    conf = """\
example {
  # flags
  allow.mount;
}
"""
    fs.create_file(_TEST_CONFIG, contents=conf)
    module = new_module(allow_mount=True)

    res = jail_conf.run(module)

    assert res == {}
    with open(_TEST_CONFIG) as f:
        got = f.read()
    assert got == conf


@pytest.mark.parametrize(
    "flags",
    [
        pytest.param({}, id="flags omitted"),
        pytest.param({"allow_mount": None}, id="flags unset"),
    ],
)
def test_run_no_flags(fs, flags):
    fs.create_file(_TEST_CONFIG, contents=_CONF)
    module = new_module(**flags)

    res = jail_conf.run(module)

    assert res == {}
    with open(_TEST_CONFIG) as f:
        got = f.read()
    assert got == _CONF


def test_run_missing_conf(fs):
    module = new_module(allow_mount=True)

    with pytest.raises(FileNotFoundError):
        jail_conf.run(module)


def test_run_no_insert_position(fs):
    fs.create_file(_TEST_CONFIG, contents="example;\n")
    module = new_module(allow_mount=True)

    with pytest.raises(error.LabError):
        jail_conf.run(module)


@pytest.mark.parametrize(
    "flag",
    [
        pytest.param(jail_conf.Flag.ALLOW_CHFLAGS),
        pytest.param(jail_conf.Flag.ALLOW_MLOCK),
        pytest.param(jail_conf.Flag.ALLOW_MOUNT),
        pytest.param(jail_conf.Flag.ALLOW_MOUNT_DEVFS),
        pytest.param(jail_conf.Flag.ALLOW_MOUNT_LINPROCFS),
        pytest.param(jail_conf.Flag.ALLOW_MOUNT_NULLFS),
        pytest.param(jail_conf.Flag.ALLOW_MOUNT_PROCFS),
        pytest.param(jail_conf.Flag.ALLOW_MOUNT_TMPFS),
        pytest.param(jail_conf.Flag.ALLOW_MOUNT_ZFS),
    ],
)
def test_enable_flag(flag: jail_conf.Flag):
    conf = """\
example {
  # flags
}
"""
    want = f"""\
example {{
  # flags
  {flag};
}}
"""
    lines = conf.splitlines(keepends=True)

    got = jail_conf.update_conf(lines, {flag: True})

    assert got == want.splitlines(keepends=True)


@pytest.mark.parametrize(
    "flag,name",
    [
        pytest.param(jail_conf.Flag.ALLOW_CHFLAGS, "allow.nochflags"),
        pytest.param(jail_conf.Flag.ALLOW_MLOCK, "allow.nomlock"),
        pytest.param(jail_conf.Flag.ALLOW_MOUNT, "allow.nomount"),
        pytest.param(jail_conf.Flag.ALLOW_MOUNT_DEVFS, "allow.mount.nodevfs"),
        pytest.param(
            jail_conf.Flag.ALLOW_MOUNT_LINPROCFS, "allow.mount.nolinprocfs"
        ),
        pytest.param(jail_conf.Flag.ALLOW_MOUNT_NULLFS, "allow.mount.nonullfs"),
        pytest.param(jail_conf.Flag.ALLOW_MOUNT_PROCFS, "allow.mount.noprocfs"),
        pytest.param(jail_conf.Flag.ALLOW_MOUNT_TMPFS, "allow.mount.notmpfs"),
        pytest.param(jail_conf.Flag.ALLOW_MOUNT_ZFS, "allow.mount.nozfs"),
    ],
)
def test_disable_flag(flag: jail_conf.Flag, name: str):
    conf = """\
example {
  # flags
}
"""
    want = f"""\
example {{
  # flags
  {name};
}}
"""
    lines = conf.splitlines(keepends=True)

    got = jail_conf.update_conf(lines, {flag: False})

    assert got == want.splitlines(keepends=True)
