# Copyright 2026 Samvel Khalatyan. All rights reserved.
#
# Use of this source code is governed by a BSD-style
# license that can be found in the LICENSE file.

from __future__ import annotations

import dataclasses
import os
import pathlib
import tempfile
import typing

import pytest
from ansible.module_utils import basic
from ansible_collections.lab.general.plugins.module_utils import error
from ansible_collections.lab.jail.plugins.modules import jail_conf
from pyfakefs import fake_filesystem

_TEST_CONFIG = "/etc/jail.conf.d/example.conf"


@pytest.fixture
def fake_hier(
    request: pytest.FixtureRequest, fs: fake_filesystem.FakeFilesystem
):
    hier: dict[str, list[str]] = request.param
    for f in hier.get("files") or []:
        fs.create_file(f)

    for d in hier.get("dirs") or []:
        fs.create_dir(d)


@dataclasses.dataclass(frozen=True)
class Want:
    data: str
    updates: jail_conf.Update = dataclasses.field(default=jail_conf.Update.NONE)


_TEST_FLAG_ENABLE_PARAMS = [
    pytest.param(
        """\
example {
  # flags
}
""",
        Want(
            data="""\
example {
  # flags
  test.flag;
}
""",
            updates=jail_conf.Update.FLAGS,
        ),
        id="enable missing flag",
    ),
    pytest.param(
        """\
example {
  # flags
  # test.flag
}
""",
        Want(
            data="""\
example {
  # flags
  test.flag;
  # test.flag
}
""",
            updates=jail_conf.Update.FLAGS,
        ),
        id="enable commented flag",
    ),
    pytest.param(
        """\
example {
  # flags
  test.flag;
}
""",
        Want(
            data="""\
example {
  # flags
  test.flag;
}
"""
        ),
        id="noop already enabled",
    ),
    pytest.param(
        """\
example {
  # flags
test.flag;
}
""",
        Want(
            data="""\
example {
  # flags
test.flag;
}
"""
        ),
        id="noop already enabled without indent",
    ),
    pytest.param(
        """\
example {
  # flags
  test.flag = true;
}
""",
        Want(
            data="""\
example {
  # flags
  test.flag;
}
""",
            updates=jail_conf.Update.FLAGS,
        ),
        id="normalize value",
    ),
    pytest.param(
        """\
example {
  # flags
  test.flag = True;
}
""",
        Want(
            data="""\
example {
  # flags
  test.flag;
}
""",
            updates=jail_conf.Update.FLAGS,
        ),
        id="normalize value in mixed case",
    ),
    pytest.param(
        """\
example {
  # flags
  test.flag = "true";
}
""",
        Want(
            data="""\
example {
  # flags
  test.flag;
}
""",
            updates=jail_conf.Update.FLAGS,
        ),
        id="normalize value in double quotes",
    ),
    pytest.param(
        """\
example {
  # flags
  test.flag = 'true';
}
""",
        Want(
            data="""\
example {
  # flags
  test.flag;
}
""",
            updates=jail_conf.Update.FLAGS,
        ),
        id="normalize value in single quotes",
    ),
    pytest.param(
        """\
example {
  # flags
  test.flag = "true';
}
""",
        Want(
            data="""\
example {
  # flags
  test.flag;
}
""",
            updates=jail_conf.Update.FLAGS,
        ),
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
        Want(
            data="""\
example {
  # flags
  test.flag;
}
""",
            updates=jail_conf.Update.FLAGS,
        ),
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
        Want(
            data="""\
example {
  # flags
  test.flag;
}
""",
            updates=jail_conf.Update.FLAGS,
        ),
        id="normalize when last state is enabled",
    ),
    pytest.param(
        """\
example {
  # flags
  test.noflag = false;
}
""",
        Want(
            data="""\
example {
  # flags
  test.flag;
}
""",
            updates=jail_conf.Update.FLAGS,
        ),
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
        Want(
            data="""\
example {
  # flags
  test.flag;
}
""",
            updates=jail_conf.Update.FLAGS,
        ),
        id="flip when last state is disabled",
    ),
    pytest.param(
        """\
example {
  # flags
  test.noflag;
}
""",
        Want(
            data="""\
example {
  # flags
  test.flag;
}
""",
            updates=jail_conf.Update.FLAGS,
        ),
        id="flip negated flag",
    ),
    pytest.param(
        """\
example {
  # flags
  test.flag = false;
}
""",
        Want(
            data="""\
example {
  # flags
  test.flag;
}
""",
            updates=jail_conf.Update.FLAGS,
        ),
        id="flip disabled by value",
    ),
    pytest.param(
        """\
example {
  # flags
  test.flag = "false";
}
""",
        Want(
            data="""\
example {
  # flags
  test.flag;
}
""",
            updates=jail_conf.Update.FLAGS,
        ),
        id="flip disabled by value in double quotes",
    ),
    pytest.param(
        """\
example {
  # flags
  test.flag = 'false';
}
""",
        Want(
            data="""\
example {
  # flags
  test.flag;
}
""",
            updates=jail_conf.Update.FLAGS,
        ),
        id="flip disabled by value in single quotes",
    ),
    pytest.param(
        """\
example {
  # flags
  notest.flag;
}
""",
        Want(
            data="""\
example {
  # flags
  test.flag;
  notest.flag;
}
""",
            updates=jail_conf.Update.FLAGS,
        ),
        id="negate only the last name component",
    ),
    pytest.param(
        """\
example {
  # flags
  Test.flag;
}
""",
        Want(
            data="""\
example {
  # flags
  test.flag;
  Test.flag;
}
""",
            updates=jail_conf.Update.FLAGS,
        ),
        id="flag is case sensitive",
    ),
    pytest.param(
        """\
example {
  # flags
  test.flagother;
}
""",
        Want(
            data="""\
example {
  # flags
  test.flag;
  test.flagother;
}
""",
            updates=jail_conf.Update.FLAGS,
        ),
        id="match exact flag name",
    ),
    pytest.param(
        """\
example {
  # flags
  test.flag.other;
}
""",
        Want(
            data="""\
example {
  # flags
  test.flag;
  test.flag.other;
}
""",
            updates=jail_conf.Update.FLAGS,
        ),
        id="do not match flag prefix",
    ),
    pytest.param(
        """\
example {
  test.flag.other;
}
""",
        Want(
            data="""\
example {
  test.flag.other;
  test.flag;
}
""",
            updates=jail_conf.Update.FLAGS,
        ),
        id="insert before closing brace when no marker",
    ),
]


@pytest.mark.parametrize(
    "conf,want",
    _TEST_FLAG_ENABLE_PARAMS,
)
def test_flag_enable(conf: str, want: Want):
    lines = conf.splitlines(keepends=True)

    got, updates = jail_conf.update_conf(
        lines,
        flags={jail_conf.Flag._TEST: True},
        depend=[],
        mount=[],
        params={},
    )

    assert got == want.data.splitlines(keepends=True)
    assert updates == want.updates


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
def test_flag_enable_each(flag: jail_conf.Flag):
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

    got, updates = jail_conf.update_conf(
        lines, flags={flag: True}, depend=[], mount=[], params={}
    )

    assert got == want.splitlines(keepends=True)
    assert updates == jail_conf.Update.FLAGS


_TEST_FLAG_DISABLE_PARAMS = [
    pytest.param(
        """\
example {
  # flags
}
""",
        Want(
            data="""\
example {
  # flags
  test.noflag;
}
""",
            updates=jail_conf.Update.FLAGS,
        ),
        id="disable missing flag",
    ),
    pytest.param(
        """\
example {
  # flags
  test.noflag;
}
""",
        Want(
            data="""\
example {
  # flags
  test.noflag;
}
"""
        ),
        id="noop already disabled",
    ),
    pytest.param(
        """\
example {
  # flags
  test.flag = false;
}
""",
        Want(
            data="""\
example {
  # flags
  test.noflag;
}
""",
            updates=jail_conf.Update.FLAGS,
        ),
        id="normalize value",
    ),
    pytest.param(
        """\
example {
  # flags
  test.flag = "false";
}
""",
        Want(
            data="""\
example {
  # flags
  test.noflag;
}
""",
            updates=jail_conf.Update.FLAGS,
        ),
        id="normalize value in double quotes",
    ),
    pytest.param(
        """\
example {
  # flags
  test.noflag = true;
}
""",
        Want(
            data="""\
example {
  # flags
  test.noflag;
}
""",
            updates=jail_conf.Update.FLAGS,
        ),
        id="normalize negated flag with value",
    ),
    pytest.param(
        """\
example {
  # flags
  test.flag;
}
""",
        Want(
            data="""\
example {
  # flags
  test.noflag;
}
""",
            updates=jail_conf.Update.FLAGS,
        ),
        id="flip enabled flag",
    ),
    pytest.param(
        """\
example {
  # flags
  test.flag = true;
}
""",
        Want(
            data="""\
example {
  # flags
  test.noflag;
}
""",
            updates=jail_conf.Update.FLAGS,
        ),
        id="flip enabled by value",
    ),
    pytest.param(
        """\
example {
  # flags
  test.flag = "true";
}
""",
        Want(
            data="""\
example {
  # flags
  test.noflag;
}
""",
            updates=jail_conf.Update.FLAGS,
        ),
        id="flip enabled by value in double quotes",
    ),
]


@pytest.mark.parametrize(
    "conf,want",
    _TEST_FLAG_DISABLE_PARAMS,
)
def test_flag_disable(conf: str, want: Want):
    lines = conf.splitlines(keepends=True)

    got, updates = jail_conf.update_conf(
        lines,
        flags={jail_conf.Flag._TEST: False},
        depend=[],
        mount=[],
        params={},
    )

    assert got == want.data.splitlines(keepends=True)
    assert updates == want.updates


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
def test_flag_disable_each(flag: jail_conf.Flag, name: str):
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

    got, updates = jail_conf.update_conf(
        lines, flags={flag: False}, depend=[], mount=[], params={}
    )

    assert got == want.splitlines(keepends=True)
    assert updates == jail_conf.Update.FLAGS


_TEST_DEPEND_PARAMS = [
    pytest.param(
        """\
example {
  # flags
}
""",
        [],
        Want(
            data="""\
example {
  # flags
}
"""
        ),
        id="noop without depend",
    ),
    pytest.param(
        """\
example {
  # flags
}
""",
        ["a"],
        Want(
            data="""\
example {
  # flags
  depend = "a";
}
""",
            updates=jail_conf.Update.DEPS,
        ),
        id="add missing depend",
    ),
    pytest.param(
        """\
example {
  # flags
}
""",
        ["c", "b"],
        Want(
            data="""\
example {
  # flags
  depend = "c";
  depend += "b";
}
""",
            updates=jail_conf.Update.DEPS,
        ),
        id="keep requested order",
    ),
    pytest.param(
        """\
example {
  depend = "a";
}
""",
        ["a"],
        Want(
            data="""\
example {
  depend = "a";
}
"""
        ),
        id="noop already present",
    ),
    pytest.param(
        """\
example {
  depend = "a";
  depend += "b";
}
""",
        ["b", "a"],
        Want(
            data="""\
example {
  depend = "a";
  depend += "b";
}
"""
        ),
        id="noop already present with append",
    ),
    pytest.param(
        """\
example {
  depend = "a,b";
}
""",
        ["b"],
        Want(
            data="""\
example {
  depend = "a,b";
}
"""
        ),
        id="noop keeps list form",
    ),
    pytest.param(
        """\
example {
  depend = "a";
}
""",
        ["c", "b"],
        Want(
            data="""\
example {
  depend = "a";
  depend += "c";
  depend += "b";
}
""",
            updates=jail_conf.Update.DEPS,
        ),
        id="append after existing",
    ),
    pytest.param(
        """\
example {
  depend = "a";
  depend += "b";
}
""",
        ["c"],
        Want(
            data="""\
example {
  depend = "a";
  depend += "b";
  depend += "c";
}
""",
            updates=jail_conf.Update.DEPS,
        ),
        id="append after existing with append",
    ),
    pytest.param(
        """\
example {
  depend = "a,b";
}
""",
        ["c"],
        Want(
            data="""\
example {
  depend = "a";
  depend += "b";
  depend += "c";
}
""",
            updates=jail_conf.Update.DEPS,
        ),
        id="split list",
    ),
    pytest.param(
        """\
example {
  depend = " a , b ";
}
""",
        ["c"],
        Want(
            data="""\
example {
  depend = "a";
  depend += "b";
  depend += "c";
}
""",
            updates=jail_conf.Update.DEPS,
        ),
        id="split list with spaces",
    ),
    pytest.param(
        """\
example {
  depend = "a,,b";
}
""",
        ["c"],
        Want(
            data="""\
example {
  depend = "a";
  depend += "b";
  depend += "c";
}
""",
            updates=jail_conf.Update.DEPS,
        ),
        id="split list with empty item",
    ),
    pytest.param(
        """\
example {
  depend = "";
}
""",
        ["a"],
        Want(
            data="""\
example {
  depend = "a";
}
""",
            updates=jail_conf.Update.DEPS,
        ),
        id="replace empty depend",
    ),
    pytest.param(
        """\
example {
  depend = 'a';
}
""",
        ["b"],
        Want(
            data="""\
example {
  depend = "a";
  depend += "b";
}
""",
            updates=jail_conf.Update.DEPS,
        ),
        id="single quotes",
    ),
    pytest.param(
        """\
example {
  depend = a, b;
}
""",
        ["c"],
        Want(
            data="""\
example {
  depend = "a";
  depend += "b";
  depend += "c";
}
""",
            updates=jail_conf.Update.DEPS,
        ),
        id="unquoted list",
    ),
    pytest.param(
        """\
example {
  depend = a;
  depend += b ;
}
""",
        ["b"],
        Want(
            data="""\
example {
  depend = a;
  depend += b ;
}
"""
        ),
        id="noop unquoted append with spaces",
    ),
    pytest.param(
        """\
example {
  depend = "a";
  depend += "b";
  depend = "c";
}
""",
        ["d"],
        Want(
            data="""\
example {
  depend = "c";
  depend += "d";
}
""",
            updates=jail_conf.Update.DEPS,
        ),
        id="last assignment wins",
    ),
    pytest.param(
        """\
example {
  depend = "a";
  depend += "a";
}
""",
        ["b"],
        Want(
            data="""\
example {
  depend = "a";
  depend += "b";
}
""",
            updates=jail_conf.Update.DEPS,
        ),
        id="drop duplicates in file",
    ),
    pytest.param(
        """\
example {
  depend = "a";
  # flags
  host.hostname = "example";
}
""",
        ["b"],
        Want(
            data="""\
example {
  # flags
  host.hostname = "example";
  depend = "a";
  depend += "b";
}
""",
            updates=jail_conf.Update.DEPS,
        ),
        id="move depend before closing brace",
    ),
    pytest.param(
        """\
example {
  # depend = "a";
  depends = "a";
}
""",
        ["a"],
        Want(
            data="""\
example {
  # depend = "a";
  depends = "a";
  depend = "a";
}
""",
            updates=jail_conf.Update.DEPS,
        ),
        id="ignore lookalikes",
    ),
    pytest.param(
        """\
example {
  depend = "a", "b";
}
""",
        ["c"],
        Want(
            data="""\
example {
  depend = "a", "b";
  depend = "c";
}
""",
            updates=jail_conf.Update.DEPS,
        ),
        id="skip unsupported list of quoted values",
    ),
]


@pytest.mark.parametrize(
    "conf,depend,want",
    _TEST_DEPEND_PARAMS,
)
def test_depend(conf: str, depend: list[str], want: Want):
    lines = conf.splitlines(keepends=True)

    got, updates = jail_conf.update_conf(
        lines, flags={}, depend=depend, mount=[], params={}
    )

    assert got == want.data.splitlines(keepends=True)
    assert updates == want.updates


def test_depend_no_insert_position():
    lines = ["example;\n"]

    with pytest.raises(error.LabError, match="closing brace"):
        jail_conf.update_conf(
            lines, flags={}, depend=["a"], mount=[], params={}
        )


def test_flag_and_depend():
    conf = """\
example {
  # flags
}
"""
    want = """\
example {
  # flags
  test.flag;
  depend = "a";
}
"""
    lines = conf.splitlines(keepends=True)

    got, updates = jail_conf.update_conf(
        lines,
        flags={jail_conf.Flag._TEST: True},
        depend=["a"],
        mount=[],
        params={},
    )

    assert got == want.splitlines(keepends=True)
    assert updates == jail_conf.Update.FLAGS | jail_conf.Update.DEPS


_TEST_UPDATE_CONF_MOUNT_PARAMS = [
    pytest.param(
        """\
example {
}
""",
        [("/a", "/jail/example/b", jail_conf.Mount.Option.READ_WRITE)],
        Want(
            data="""\
example {
  mount = "/a $path/b nullfs rw 0 0";
}
""",
            updates=jail_conf.Update.MOUNTS,
        ),
        id="add mount",
    ),
    pytest.param(
        """\
example {
}
""",
        [
            ("/a", "/jail/example/b", jail_conf.Mount.Option.READ_WRITE),
            ("/c", "/jail/example/d", jail_conf.Mount.Option.READ_WRITE),
        ],
        Want(
            data="""\
example {
  mount = "/a $path/b nullfs rw 0 0";
  mount += "/c $path/d nullfs rw 0 0";
}
""",
            updates=jail_conf.Update.MOUNTS,
        ),
        id="add multiple mounts",
    ),
    pytest.param(
        """\
example {
  mount = "/a /jail/example/b nullfs rw 0 0";
}
""",
        [("/a", "/jail/example/b", jail_conf.Mount.Option.READ_WRITE)],
        Want(
            data="""\
example {
  mount = "/a /jail/example/b nullfs rw 0 0";
}
""",
        ),
        id="skip existing mount",
    ),
    pytest.param(
        """\
example {
  mount = "/a /jail/example/b nullfs rw 0 0";
}
""",
        [("/a", "/jail/example/c", jail_conf.Mount.Option.READ_ONLY)],
        Want(
            data="""\
example {
  mount = "/a $path/b nullfs rw 0 0";
  mount += "/a $path/c nullfs ro 0 0";
}
""",
            updates=jail_conf.Update.MOUNTS,
        ),
        id="keep and normalize existing mounts on add",
    ),
    pytest.param(
        """\
example {
  mount = "/a /jail/example/b nullfs rw 0 0";
  mount += "/c $path/d nullfs ro 0 0";
}
""",
        [("/a", "/jail/example/e", jail_conf.Mount.Option.READ_ONLY)],
        Want(
            data="""\
example {
  mount = "/a $path/b nullfs rw 0 0";
  mount += "/c $path/d nullfs ro 0 0";
  mount += "/a $path/e nullfs ro 0 0";
}
""",
            updates=jail_conf.Update.MOUNTS,
        ),
        id="keep appended mounts on add",
    ),
]


@pytest.mark.parametrize(
    "conf,mounts,want",
    _TEST_UPDATE_CONF_MOUNT_PARAMS,
)
def test_update_conf_mount(
    conf: str,
    mounts: list[tuple[str, str, jail_conf.Mount.Option]],
    want: Want,
    fs: fake_filesystem.FakeFilesystem,
):
    fs.create_dir("/a")
    fs.create_dir("/c")
    fs.create_dir("/jail/example/b")
    fs.create_dir("/jail/example/d")
    lines = conf.splitlines(keepends=True)

    got, updates = jail_conf.update_conf(
        lines,
        flags={},
        depend=[],
        mount=[_mount(*m) for m in mounts],
        params={},
    )

    assert got == want.data.splitlines(keepends=True)
    assert updates == want.updates


@pytest.mark.parametrize(
    "mount_args,want",
    [
        pytest.param(
            ("/a", "/jail/example/b", jail_conf.Mount.Option.READ_ONLY),
            "config: destination /jail/example/b has a conflict\n"
            "have: /a /jail/example/b nullfs rw 0 0\n"
            "want: /a /jail/example/b nullfs ro 0 0",
            id="different opts",
        ),
        pytest.param(
            ("/c", "/jail/example/b", jail_conf.Mount.Option.READ_WRITE),
            "config: destination /jail/example/b has a conflict\n"
            "have: /a /jail/example/b nullfs rw 0 0\n"
            "want: /c /jail/example/b nullfs rw 0 0",
            id="different source",
        ),
    ],
)
def test_update_conf_mount_fails(
    mount_args: tuple[str, str, jail_conf.Mount.Option],
    want: str,
    fs: fake_filesystem.FakeFilesystem,
):
    fs.create_dir("/a")
    fs.create_dir("/jail/example/b")
    conf = """\
example {
  mount = "/a /jail/example/b nullfs rw 0 0";
}
"""

    with pytest.raises(error.LabError) as exc_info:
        jail_conf.update_conf(
            conf.splitlines(keepends=True),
            flags={},
            depend=[],
            mount=[_mount(*mount_args)],
            params={},
        )

    assert str(exc_info.value) == want


_STATFS = jail_conf.Param.ENFORCE_STATFS
_CHILDREN = jail_conf.Param.CHILDREN_MAX

_TEST_UPDATE_CONF_PARAM_PARAMS = [
    pytest.param(
        """\
example {
}
""",
        {_STATFS: "1"},
        Want(
            data="""\
example {
  enforce_statfs = "1";
}
""",
            updates=jail_conf.Update.PARAMS,
        ),
        id="add param",
    ),
    pytest.param(
        """\
example {
  enforce_statfs = "2";
}
""",
        {_STATFS: "1"},
        Want(
            data="""\
example {
  enforce_statfs = "1";
}
""",
            updates=jail_conf.Update.PARAMS,
        ),
        id="change value",
    ),
    pytest.param(
        """\
example {
  enforce_statfs = 2;
  path = "/jail/example";
}
""",
        {_STATFS: "1"},
        Want(
            data="""\
example {
  path = "/jail/example";
  enforce_statfs = "1";
}
""",
            updates=jail_conf.Update.PARAMS,
        ),
        id="move changed param before closing brace",
    ),
    pytest.param(
        """\
example {
  enforce_statfs = "0";
  enforce_statfs = '2';
}
""",
        {_STATFS: "1"},
        Want(
            data="""\
example {
  enforce_statfs = "1";
}
""",
            updates=jail_conf.Update.PARAMS,
        ),
        id="replace duplicates",
    ),
    pytest.param(
        """\
example {
  enforce_statfs = "1";
}
""",
        {_STATFS: "1"},
        Want(
            data="""\
example {
  enforce_statfs = "1";
}
""",
        ),
        id="same value double quoted",
    ),
    pytest.param(
        """\
example {
  enforce_statfs = '1';
}
""",
        {_STATFS: "1"},
        Want(
            data="""\
example {
  enforce_statfs = '1';
}
""",
        ),
        id="same value single quoted",
    ),
    pytest.param(
        """\
example {
  enforce_statfs = 1;
}
""",
        {_STATFS: "1"},
        Want(
            data="""\
example {
  enforce_statfs = 1;
}
""",
        ),
        id="same value unquoted",
    ),
    pytest.param(
        """\
example {
  enforce_statfs=1 ;
}
""",
        {_STATFS: "1"},
        Want(
            data="""\
example {
  enforce_statfs=1 ;
}
""",
        ),
        id="same value with whitespace",
    ),
    pytest.param(
        """\
example {
  enforce_statfs = "0";
  enforce_statfs = "1";
}
""",
        {_STATFS: "1"},
        Want(
            data="""\
example {
  enforce_statfs = "0";
  enforce_statfs = "1";
}
""",
        ),
        id="same value in last duplicate",
    ),
    pytest.param(
        """\
example {
  enforce_statfs = "1";
  children.max = "2";
}
""",
        {_CHILDREN: "2", _STATFS: "1"},
        Want(
            data="""\
example {
  enforce_statfs = "1";
  children.max = "2";
}
""",
        ),
        id="same values in different order",
    ),
    pytest.param(
        """\
example {
  children.max = "2";
}
""",
        {_STATFS: "1"},
        Want(
            data="""\
example {
  children.max = "2";
  enforce_statfs = "1";
}
""",
            updates=jail_conf.Update.PARAMS,
        ),
        id="keep unmanaged param",
    ),
]


@pytest.mark.parametrize(
    "conf,params,want",
    _TEST_UPDATE_CONF_PARAM_PARAMS,
)
def test_update_conf_param(
    conf: str, params: dict[jail_conf.Param, str], want: Want
):
    lines = conf.splitlines(keepends=True)

    got, updates = jail_conf.update_conf(
        lines, flags={}, depend=[], mount=[], params=params
    )

    assert got == want.data.splitlines(keepends=True)
    assert updates == want.updates


def test_update_conf_param_no_insert_position():
    lines = ["example;\n"]

    with pytest.raises(error.LabError, match="closing brace"):
        jail_conf.update_conf(
            lines, flags={}, depend=[], mount=[], params={_STATFS: "1"}
        )


def test_update_conf_depend_keeps_param():
    conf = """\
example {
  enforce_statfs = "1";
}
"""
    want = """\
example {
  enforce_statfs = "1";
  depend = "a";
}
"""
    lines = conf.splitlines(keepends=True)

    got, updates = jail_conf.update_conf(
        lines, flags={}, depend=["a"], mount=[], params={_STATFS: "1"}
    )

    assert got == want.splitlines(keepends=True)
    assert updates == jail_conf.Update.DEPS


_CmdResult = tuple[int, str, str] | list[tuple[int, str, str]]


def _call_name(cmd: list[str]) -> str:
    """Name the command by its program, and the sub-command for service(8)."""
    prog = os.path.basename(cmd[0])
    if prog == "service":
        return f"{prog} {cmd[2]}"
    return prog


@dataclasses.dataclass(frozen=True)
class FakeModule:
    """Fakes AnsibleModule with the attributes run() uses.

    Commands succeed unless their name is in fail, see _call_name(). jls(8)
    succeeds by default, i.e. the jail runs. cmd_result maps a command line to
    its result, or to a list of results to return in order, repeating the last
    one. calls records the name of every
    command that runs and every atomic move, in order. argv records the full
    command line of every command that runs, in order, without atomic moves.
    """

    params: dict
    check_mode: bool = False
    fail: frozenset[str] = frozenset()
    tmpdir: str = dataclasses.field(default_factory=tempfile.gettempdir)
    calls: list[str] = dataclasses.field(default_factory=list)
    argv: list[list[str]] = dataclasses.field(default_factory=list)
    cmd_result: dict[tuple[str, ...], _CmdResult] = dataclasses.field(
        default_factory=dict
    )

    @property
    def module(self) -> basic.AnsibleModule:
        """Return the fake as AnsibleModule."""
        return typing.cast(basic.AnsibleModule, self)

    def run_command(self, cmd: list[str]) -> tuple[int, str, str]:
        name = _call_name(cmd)
        self.calls.append(name)
        self.argv.append(list(cmd))
        if (res := self.cmd_result.get(tuple(cmd))) is not None:
            if isinstance(res, list):
                return res.pop(0) if len(res) > 1 else res[0]
            return res
        if name in self.fail:
            return (1, "", f"{name} failed")
        return (os.EX_OK, "", "")

    def atomic_move(self, src: str, dest: str, **_: object) -> None:
        self.calls.append("atomic_move")
        os.replace(src, dest)


def new_fake(
    *,
    name: str = "example",
    flags: dict[str, bool | None] | None = None,
    depend: list[str] | None = None,
    mount: list[dict] | None = None,
    params: dict[str, int | None] | None = None,
    check_mode: bool = False,
    fail: frozenset[str] = frozenset(),
    cmd_result: dict[tuple[str, ...], _CmdResult] | None = None,
) -> FakeModule:
    """Return a fake module for the jail, "example" by default, with flags None
    when empty, and depend None when empty.
    """
    return FakeModule(
        params={
            "name": name,
            "flags": flags,
            "depend": depend,
            "mount": mount,
            "param": params,
        },
        check_mode=check_mode,
        fail=fail,
        cmd_result=cmd_result or {},
    )


def new_module(**flags: bool | None) -> basic.AnsibleModule:
    """Return a module for the "test" jail, with flags None when empty."""
    return new_fake(flags=flags).module


_CONF = """\
example {
  # flags
}
"""


@pytest.fixture
def fake_conf(request: pytest.FixtureRequest, fs):
    data = getattr(request, "param", _CONF)
    fs.create_file(_TEST_CONFIG, contents=data)
    return data


@pytest.mark.usefixtures("fake_conf")
def test_run_changed():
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


@pytest.mark.parametrize(
    "fake_conf",
    [
        pytest.param(
            """\
example {
  # flags
  allow.mount;
}
"""
        ),
    ],
    indirect=True,
)
def test_run_noop(fake_conf: str):
    module = new_module(allow_mount=True)

    res = jail_conf.run(module)

    assert res == {}
    with open(_TEST_CONFIG) as f:
        got = f.read()
    assert got == fake_conf


@pytest.mark.usefixtures("fake_conf")
@pytest.mark.parametrize(
    "flags",
    [
        pytest.param({}, id="flags omitted"),
        pytest.param({"allow_mount": None}, id="flags unset"),
    ],
)
def test_run_no_flags(flags):
    module = new_module(**flags)

    res = jail_conf.run(module)

    assert res == {}
    with open(_TEST_CONFIG) as f:
        got = f.read()
    assert got == _CONF


@pytest.mark.usefixtures("fs")
def test_run_missing_conf():
    module = new_module(allow_mount=True)

    with pytest.raises(FileNotFoundError):
        jail_conf.run(module)


@pytest.mark.usefixtures("fake_conf")
@pytest.mark.parametrize(
    "fake_conf",
    [
        pytest.param("example;\n"),
    ],
    indirect=True,
)
def test_run_no_insert_position():
    module = new_module(allow_mount=True)

    with pytest.raises(error.LabError, match="closing brace"):
        jail_conf.run(module)


_CONF_ALLOW_MOUNT = """\
example {
  # flags
  allow.mount;
}
"""


def _read_conf() -> str:
    with open(_TEST_CONFIG) as f:
        return f.read()


@pytest.mark.usefixtures("fake_conf")
def test_run_restarts_running_jail():
    fake = new_fake(flags={"allow_mount": True})

    res = jail_conf.run(fake.module)

    assert res["changed"]
    assert fake.calls == [
        "jail",
        "jls",
        "service onestop",
        "atomic_move",
        "service onestart",
    ]
    assert _read_conf() == _CONF_ALLOW_MOUNT


@pytest.mark.usefixtures("fake_conf")
def test_run_does_not_start_stopped_jail():
    fake = new_fake(flags={"allow_mount": True}, fail=frozenset({"jls"}))

    res = jail_conf.run(fake.module)

    assert res["changed"]
    assert fake.calls == ["jail", "jls", "atomic_move"]
    assert _read_conf() == _CONF_ALLOW_MOUNT


@pytest.mark.usefixtures("fake_conf")
def test_run_check_mode_keeps_jail_running():
    fake = new_fake(flags={"allow_mount": True}, check_mode=True)

    res = jail_conf.run(fake.module)

    assert res["changed"]
    assert fake.calls == []
    assert _read_conf() == _CONF


@pytest.mark.usefixtures("fake_conf")
def test_run_validation_fails():
    fake = new_fake(flags={"allow_mount": True}, fail=frozenset({"jail"}))

    with pytest.raises(error.LabError, match="validation failed") as exc_info:
        jail_conf.run(fake.module)

    assert exc_info.value.result is None
    assert fake.calls == ["jail"]
    assert _read_conf() == _CONF


@pytest.mark.usefixtures("fake_conf")
def test_run_stop_fails():
    fake = new_fake(
        flags={"allow_mount": True}, fail=frozenset({"service onestop"})
    )

    with pytest.raises(error.LabError, match="failed to stop") as exc_info:
        jail_conf.run(fake.module)

    assert exc_info.value.result is None
    assert fake.calls == ["jail", "jls", "service onestop"]
    assert _read_conf() == _CONF


@pytest.mark.usefixtures("fake_conf")
def test_run_start_fails():
    fake = new_fake(
        flags={"allow_mount": True}, fail=frozenset({"service onestart"})
    )

    with pytest.raises(error.LabError, match="failed to start") as exc_info:
        jail_conf.run(fake.module)

    result = exc_info.value.result
    assert result is not None
    assert result["changed"]
    assert result["diff"]["after"] == _CONF_ALLOW_MOUNT
    assert fake.calls == [
        "jail",
        "jls",
        "service onestop",
        "atomic_move",
        "service onestart",
    ]
    assert _read_conf() == _CONF_ALLOW_MOUNT


@pytest.mark.usefixtures("fake_conf")
def test_run_depend_no_restart():
    fake = new_fake(depend=["a"])

    res = jail_conf.run(fake.module)

    assert res["changed"]
    assert fake.calls == [
        "jail",
        "atomic_move",
    ]
    assert (
        _read_conf()
        == """\
example {
  # flags
  depend = "a";
}
"""
    )


@pytest.mark.usefixtures("fake_conf")
def test_run_depend_multiple():
    fake = new_fake(depend=["a", "b"])

    res = jail_conf.run(fake.module)

    assert res["changed"]
    assert fake.calls == [
        "jail",
        "atomic_move",
    ]
    assert (
        _read_conf()
        == """\
example {
  # flags
  depend = "a";
  depend += "b";
}
"""
    )


@pytest.mark.parametrize(
    "fake_conf",
    [
        pytest.param("""\
example {
  # flags
  depend = "a,b";
}
""")
    ],
    indirect=True,
)
def test_run_depend_noop_on_existing(fake_conf: str):
    fake = new_fake(depend=["b"])

    res = jail_conf.run(fake.module)

    assert res == {}
    assert fake.calls == []
    assert _read_conf() == fake_conf


@pytest.mark.usefixtures("fake_conf")
@pytest.mark.parametrize(
    "fake_conf",
    [
        pytest.param("""\
example {
  # flags
  depend = "a,b";
}
""")
    ],
    indirect=True,
)
def test_run_depend_skips_existing():
    fake = new_fake(depend=["b", "c"])

    res = jail_conf.run(fake.module)

    assert res["changed"]
    assert fake.calls == [
        "jail",
        "atomic_move",
    ]
    assert (
        _read_conf()
        == """\
example {
  # flags
  depend = "a";
  depend += "b";
  depend += "c";
}
"""
    )


@pytest.mark.usefixtures("fake_conf")
def test_run_depend_self_dependency():
    fake = new_fake(depend=["example"])

    with pytest.raises(error.LabError, match="self-reference"):
        jail_conf.run(fake.module)


@pytest.mark.usefixtures("fake_conf")
def test_run_depend_duplicate():
    fake = new_fake(depend=["a", "b", "a"])

    with pytest.raises(error.LabError, match="duplicate entry a"):
        jail_conf.run(fake.module)

    assert fake.calls == []
    assert _read_conf() == _CONF


@pytest.mark.usefixtures("fake_conf")
@pytest.mark.parametrize(
    "depend",
    [
        pytest.param("", id="empty"),
        pytest.param("a.b", id="dot"),
        pytest.param("a,b", id="comma"),
        pytest.param('a"b', id="double quote"),
        pytest.param("a'b", id="single quote"),
        pytest.param("a b", id="space"),
        pytest.param("a;b", id="semicolon"),
        pytest.param("a/b", id="slash"),
    ],
)
def test_run_depend_invalid_name(depend: str):
    fake = new_fake(depend=[depend])

    with pytest.raises(error.LabError, match="depend: invalid jail name"):
        jail_conf.run(fake.module)

    assert fake.calls == []
    assert _read_conf() == _CONF


@pytest.mark.usefixtures("fake_conf")
@pytest.mark.parametrize(
    "depend",
    [
        pytest.param("a-b", id="hyphen"),
        pytest.param("a_b", id="underscore"),
        pytest.param("A1", id="alphanumeric"),
    ],
)
def test_run_depend_valid_name(depend: str):
    fake = new_fake(depend=[depend])

    res = jail_conf.run(fake.module)

    assert res["changed"]
    assert f'depend = "{depend}";' in _read_conf()


@pytest.mark.parametrize(
    "name",
    [
        pytest.param("", id="empty"),
        pytest.param("a.b", id="dot"),
        pytest.param("../example", id="path traversal"),
        pytest.param("a/b", id="slash"),
    ],
)
def test_run_invalid_name(fs, name: str):
    fake = new_fake(name=name, flags={"allow_mount": True})

    with pytest.raises(error.LabError, match="invalid jail name"):
        jail_conf.run(fake.module)

    assert fake.calls == []


@pytest.mark.usefixtures("fake_conf")
def test_run_depend_check_mode():
    fake = new_fake(depend=["a"], check_mode=True)

    res = jail_conf.run(fake.module)

    assert res["changed"]
    assert res["diff"]["before"] == _CONF
    assert (
        res["diff"]["after"]
        == """\
example {
  # flags
  depend = "a";
}
"""
    )
    assert fake.calls == []
    assert _read_conf() == _CONF


@pytest.mark.usefixtures("fake_conf")
def test_run_flags_and_depend_restarts_running_jail():
    fake = new_fake(flags={"allow_mount": True}, depend=["a"])

    res = jail_conf.run(fake.module)

    assert res["changed"]
    assert fake.calls == [
        "jail",
        "jls",
        "service onestop",
        "atomic_move",
        "service onestart",
    ]
    assert (
        _read_conf()
        == """\
example {
  # flags
  allow.mount;
  depend = "a";
}
"""
    )


_CONF_ENFORCE_STATFS = """\
example {
  # flags
  enforce_statfs = "1";
}
"""


@pytest.mark.usefixtures("fake_conf")
def test_run_param_restarts_running_jail():
    fake = new_fake(params={"children_max": None, "enforce_statfs": 1})

    res = jail_conf.run(fake.module)

    assert res["changed"]
    assert fake.calls == [
        "jail",
        "jls",
        "service onestop",
        "atomic_move",
        "service onestart",
    ]
    assert _read_conf() == _CONF_ENFORCE_STATFS


@pytest.mark.usefixtures("fake_conf")
def test_run_param_does_not_start_stopped_jail():
    fake = new_fake(params={"enforce_statfs": 1}, fail=frozenset({"jls"}))

    res = jail_conf.run(fake.module)

    assert res["changed"]
    assert fake.calls == ["jail", "jls", "atomic_move"]
    assert _read_conf() == _CONF_ENFORCE_STATFS


@pytest.mark.usefixtures("fake_conf")
def test_run_param_converts_name():
    fake = new_fake(params={"children_max": 2}, fail=frozenset({"jls"}))

    res = jail_conf.run(fake.module)

    assert res["changed"]
    assert (
        _read_conf()
        == """\
example {
  # flags
  children.max = "2";
}
"""
    )


@pytest.mark.usefixtures("fake_conf")
def test_run_param_unsupported():
    fake = new_fake(params={"children.max": 2})

    with pytest.raises(
        error.LabError, match=r"unsupported param children\.max"
    ):
        jail_conf.run(fake.module)

    assert fake.calls == []
    assert _read_conf() == _CONF


@pytest.mark.usefixtures("fake_conf")
def test_run_param_check_mode():
    fake = new_fake(params={"enforce_statfs": 1}, check_mode=True)

    res = jail_conf.run(fake.module)

    assert res["changed"]
    assert res["diff"] == _conf_diff(_CONF, _CONF_ENFORCE_STATFS)
    assert fake.calls == []
    assert _read_conf() == _CONF


@pytest.mark.parametrize(
    "fake_conf",
    [
        pytest.param(_CONF_ENFORCE_STATFS),
    ],
    indirect=True,
)
def test_run_param_noop(fake_conf: str):
    fake = new_fake(params={"enforce_statfs": 1})

    res = jail_conf.run(fake.module)

    assert res == {}
    assert fake.calls == []
    assert _read_conf() == fake_conf


@pytest.mark.usefixtures("fake_conf")
@pytest.mark.parametrize(
    "params",
    [
        pytest.param({}, id="param omitted"),
        pytest.param({"enforce_statfs": None}, id="param unset"),
    ],
)
def test_run_no_params(params: dict[str, int | None]):
    fake = new_fake(params=params)

    res = jail_conf.run(fake.module)

    assert res == {}
    assert fake.calls == []
    assert _read_conf() == _CONF


_JAIL_EXHIBIT = ("/usr/sbin/jail", "-e", "\x1f")
_JAIL_EXHIBIT_OUT = (0, "name=example\x1fpath=/jail/example", "")
_MOUNT_PRINT = ("/sbin/mount", "-t", "nullfs", "-p")
_MOUNT_B = ("/sbin/mount", "-t", "nullfs", "-o", "ro", "/a", "/jail/example/b")
_MOUNT_B_PARAM = dict(src="/a", dest="b", mode="ro")
_MOUNT_B_DIFF = dict(
    before=dict(state="absent"),
    after=dict(state="mounted"),
    before_header="/jail/example/b",
    after_header="/jail/example/b",
)

_CONF_MOUNT_B = """\
example {
  # flags
  mount = "/a $path/b nullfs ro 0 0";
}
"""


def _conf_diff(before: str, after: str) -> dict[str, str]:
    return dict(
        before=before,
        before_header=_TEST_CONFIG,
        after=after,
        after_header=_TEST_CONFIG,
    )


@pytest.fixture
def mount_dirs(fs: fake_filesystem.FakeFilesystem):
    fs.create_dir("/a")
    fs.create_dir("/jail/example/b")


@pytest.mark.usefixtures("fake_conf", "mount_dirs")
def test_run_mount_running_jail():
    fake = new_fake(
        mount=[_MOUNT_B_PARAM],
        cmd_result={
            _JAIL_EXHIBIT: _JAIL_EXHIBIT_OUT,
            _MOUNT_PRINT: (0, "", ""),
        },
    )

    res = jail_conf.run(fake.module)

    assert res == dict(
        changed=True,
        diff=[_conf_diff(_CONF, _CONF_MOUNT_B), _MOUNT_B_DIFF],
    )
    assert fake.calls == [
        "jail",  # get jail params
        "jls",
        "mount",  # list mountpoints
        "jail",  # validate config
        "atomic_move",
        "mount",  # list mountpoints
        "mount",  # mount b
    ]
    assert fake.argv[-1] == list(_MOUNT_B)
    assert _read_conf() == _CONF_MOUNT_B


@pytest.mark.usefixtures("fake_conf", "mount_dirs")
@pytest.mark.parametrize(
    "fake_conf",
    [pytest.param(_CONF_MOUNT_B, id="config has mount")],
    indirect=True,
)
def test_run_mount_config_has_mount():
    fake = new_fake(
        mount=[_MOUNT_B_PARAM],
        cmd_result={
            _JAIL_EXHIBIT: _JAIL_EXHIBIT_OUT,
            _MOUNT_PRINT: (0, "", ""),
        },
    )

    res = jail_conf.run(fake.module)

    assert res == dict(changed=True, diff=[_MOUNT_B_DIFF])
    assert fake.calls == [
        "jail",  # get jail params
        "jls",
        "mount",  # list mountpoints
        "mount",  # list mountpoints
        "mount",  # mount b
    ]
    assert fake.argv[-1] == list(_MOUNT_B)
    assert _read_conf() == _CONF_MOUNT_B


@pytest.mark.usefixtures("fake_conf", "mount_dirs")
@pytest.mark.parametrize(
    "fake_conf",
    [pytest.param(_CONF_MOUNT_B, id="config has mount")],
    indirect=True,
)
def test_run_mount_noop():
    fake = new_fake(
        mount=[_MOUNT_B_PARAM],
        cmd_result={
            _JAIL_EXHIBIT: _JAIL_EXHIBIT_OUT,
            _MOUNT_PRINT: (0, "/a /jail/example/b nullfs ro 0 0", ""),
        },
    )

    res = jail_conf.run(fake.module)

    assert res == {}
    assert "atomic_move" not in fake.calls
    assert list(_MOUNT_B) not in fake.argv
    assert _read_conf() == _CONF_MOUNT_B


@pytest.mark.usefixtures("fake_conf", "mount_dirs")
def test_run_mount_stopped_jail():
    fake = new_fake(
        mount=[_MOUNT_B_PARAM],
        fail=frozenset({"jls"}),
        cmd_result={_JAIL_EXHIBIT: _JAIL_EXHIBIT_OUT},
    )

    res = jail_conf.run(fake.module)

    assert res == dict(changed=True, diff=_conf_diff(_CONF, _CONF_MOUNT_B))
    assert fake.calls == [
        "jail",  # get jail params
        "jls",
        "jail",  # validate config
        "atomic_move",
    ]
    assert _read_conf() == _CONF_MOUNT_B


@pytest.mark.usefixtures("fake_conf", "mount_dirs")
def test_run_mount_and_flags_restarts_running_jail():
    fake = new_fake(
        flags={"allow_mount": True},
        mount=[_MOUNT_B_PARAM],
        cmd_result={
            _JAIL_EXHIBIT: _JAIL_EXHIBIT_OUT,
            _MOUNT_PRINT: [
                (0, "", ""),  # before restart
                (0, "/a /jail/example/b nullfs ro 0 0", ""),  # after restart
            ],
        },
    )
    conf = """\
example {
  # flags
  allow.mount;
  mount = "/a $path/b nullfs ro 0 0";
}
"""

    res = jail_conf.run(fake.module)

    assert res == dict(changed=True, diff=_conf_diff(_CONF, conf))
    assert fake.calls == [
        "jail",  # get jail params
        "jls",
        "mount",  # list mountpoints
        "jail",  # validate config
        "jls",
        "service onestop",
        "atomic_move",
        "service onestart",
        "mount",  # list mountpoints
        "jail",  # get jail params, reset by the config update
    ]
    assert _read_conf() == conf


@pytest.mark.usefixtures("fake_conf", "mount_dirs")
def test_run_mount_check_mode():
    fake = new_fake(
        mount=[_MOUNT_B_PARAM],
        check_mode=True,
        cmd_result={
            _JAIL_EXHIBIT: _JAIL_EXHIBIT_OUT,
            _MOUNT_PRINT: (0, "", ""),
        },
    )

    res = jail_conf.run(fake.module)

    assert res == dict(
        changed=True,
        diff=[_conf_diff(_CONF, _CONF_MOUNT_B), _MOUNT_B_DIFF],
    )
    assert fake.calls == [
        "jail",  # get jail params
        "jls",
        "mount",  # list mountpoints
        "mount",  # list mountpoints
    ]
    assert _read_conf() == _CONF


@pytest.mark.usefixtures("fake_conf", "mount_dirs")
def test_run_mount_live_conflict_keeps_config(
    fs: fake_filesystem.FakeFilesystem,
):
    fs.create_dir("/c")
    fake = new_fake(
        mount=[_MOUNT_B_PARAM],
        cmd_result={
            _JAIL_EXHIBIT: _JAIL_EXHIBIT_OUT,
            _MOUNT_PRINT: (0, "/c /jail/example/b nullfs ro 0 0", ""),
        },
    )

    with pytest.raises(error.LabError) as exc_info:
        jail_conf.run(fake.module)

    assert str(exc_info.value) == (
        "mount: destination /jail/example/b has a conflict\n"
        "live: /c /jail/example/b nullfs ro 0 0\n"
        "want: /a /jail/example/b nullfs ro 0 0"
    )
    assert "atomic_move" not in fake.calls
    assert _read_conf() == _CONF


@pytest.mark.usefixtures("fake_conf", "mount_dirs")
def test_run_mount_fails():
    fake = new_fake(
        mount=[_MOUNT_B_PARAM],
        cmd_result={
            _JAIL_EXHIBIT: _JAIL_EXHIBIT_OUT,
            _MOUNT_PRINT: (0, "", ""),
            _MOUNT_B: (1, "", "mount failed"),
        },
    )

    with pytest.raises(error.LabError) as exc_info:
        jail_conf.run(fake.module)

    assert str(exc_info.value) == (
        "failed to mount /a on /jail/example/b\nmount failed"
    )
    assert exc_info.value.result == dict(
        changed=True, diff=_conf_diff(_CONF, _CONF_MOUNT_B)
    )
    assert _read_conf() == _CONF_MOUNT_B


@pytest.mark.usefixtures("fake_conf", "mount_dirs")
def test_run_mount_duplicate_destination():
    fake = new_fake(
        mount=[_MOUNT_B_PARAM, _MOUNT_B_PARAM | dict(mode="rw")],
        cmd_result={_JAIL_EXHIBIT: _JAIL_EXHIBIT_OUT},
    )

    with pytest.raises(error.LabError) as exc_info:
        jail_conf.run(fake.module)

    assert str(exc_info.value) == (
        "param: destination /jail/example/b has a conflict\n"
        "first: /a /jail/example/b nullfs ro 0 0\n"
        "second: /a /jail/example/b nullfs rw 0 0"
    )
    assert fake.calls == ["jail"]  # get jail params
    assert _read_conf() == _CONF


@pytest.mark.usefixtures("fake_conf", "mount_dirs")
def test_run_mount_invalid():
    fake = new_fake(
        mount=[_MOUNT_B_PARAM | dict(src="/missing")],
        cmd_result={_JAIL_EXHIBIT: _JAIL_EXHIBIT_OUT},
    )

    with pytest.raises(error.LabError) as exc_info:
        jail_conf.run(fake.module)

    assert error.error_chain(exc_info.value) == (
        "invalid mount {'src': '/missing', 'dest': 'b', 'mode': 'ro'}\n"
        "source /missing does not exist or is not a folder"
    )
    assert fake.calls == ["jail"]  # get jail params
    assert _read_conf() == _CONF


@pytest.mark.parametrize(
    "jail_out,param,want",
    [
        pytest.param("name=example\x1fa.b", "a.b", True, id="enabled"),
        pytest.param("name=example\x1fa.nob", "a.b", False, id="negated"),
        pytest.param(
            """\
name=must-skip\x1fa.nob
name=example\x1fa.b
""",
            "a.b",
            True,
            id="multiple jails",
        ),
        pytest.param(
            """\
name=example-skip\x1fa.nob
name=example\x1fa.b
""",
            "a.b",
            True,
            id="another jail with same name prefix",
        ),
    ],
)
def test_jail_control_jail_params_boolean(
    jail_out: str, param: str, want: bool
):
    fake = new_fake(
        cmd_result={
            ("/usr/sbin/jail", "-e", "\x1f"): (
                0,
                jail_out,
                "",
            ),
        },
    )
    jctl = jail_conf.JailControl("example", fake.module)

    got = jctl.jail_params.get(param)

    assert got == want
    assert fake.calls == ["jail"]


@pytest.mark.parametrize(
    "jail_out,param,want",
    [
        pytest.param("name=example\x1fa=b", "a", "b", id="no quotes"),
        pytest.param('name=example\x1fa="b"', "a", "b", id="quoted"),
        pytest.param("name=example\x1fa=b,c", "a", "b,c", id="unquoted list"),
        pytest.param('name=example\x1fa="b,c"', "a", "b,c", id="quoted list"),
        pytest.param(
            """\
name=must-skip\x1fa=c
name=example\x1fa=b
""",
            "a",
            "b",
            id="multiple jails",
        ),
        pytest.param(
            """\
name=example-skip\x1fa=c
name=example\x1fa=b
""",
            "a",
            "b",
            id="another jail with same name prefix",
        ),
    ],
)
def test_jail_control_jail_params_singular(
    jail_out: str, param: str, want: str
):
    fake = new_fake(
        cmd_result={
            ("/usr/sbin/jail", "-e", "\x1f"): (
                0,
                jail_out,
                "",
            ),
        },
    )
    jctl = jail_conf.JailControl("example", fake.module)

    got = jctl.jail_params.get(param)

    assert got == want
    assert fake.calls == ["jail"]


@pytest.mark.parametrize(
    "jail_out,param,want",
    [
        pytest.param('name=example\x1fa="b","c"', "a", ["b", "c"], id="list"),
        pytest.param(
            'name=example\x1fa="b,c","d"',
            "a",
            ["b,c", "d"],
            id="a value with comma",
        ),
        pytest.param(
            """\
name=must-skip\x1fa="d","e"
name=example\x1fa="b","c"
""",
            "a",
            ["b", "c"],
            id="multiple jails",
        ),
        pytest.param(
            """\
name=example-skip\x1fa="d","e"
name=example\x1fa="b","c"
""",
            "a",
            ["b", "c"],
            id="another jail with same name prefix",
        ),
    ],
)
def test_jail_control_jail_params_multi_value(
    jail_out: str, param: str, want: list[str]
):
    fake = new_fake(
        cmd_result={
            ("/usr/sbin/jail", "-e", "\x1f"): (
                0,
                jail_out,
                "",
            ),
        },
    )
    jctl = jail_conf.JailControl("example", fake.module)

    got = jctl.jail_params.get(param)

    assert got == want
    assert fake.calls == ["jail"]


def test_jail_control_jail_path():
    fake = new_fake(
        cmd_result={
            ("/usr/sbin/jail", "-e", "\x1f"): (
                0,
                "name=example\x1fpath=/path/to/jail/example",
                "",
            ),
        },
    )
    jctl = jail_conf.JailControl("example", fake.module)

    got = jctl.jail_path

    assert got == pathlib.Path("/path/to/jail/example")
    assert fake.calls == ["jail"]


@pytest.mark.parametrize(
    "result,match",
    [
        pytest.param(
            (
                1,
                "",
                "test message",
            ),
            "test message",
            id="non-ok exit code",
        ),
        pytest.param(
            (
                0,
                "name=must-skip\x1fa=b",
                "",
            ),
            "does not exist",
            id="missing jail",
        ),
    ],
)
def test_jail_control_jail_params_fail(
    result: tuple[int, str, str], match: str
):
    fake = new_fake(
        cmd_result={
            ("/usr/sbin/jail", "-e", "\x1f"): result,
        },
    )
    jctl = jail_conf.JailControl("example", fake.module)

    with pytest.raises(error.LabError, match=match):
        _ = jctl.jail_params

    assert fake.calls == ["jail"]


def _mount(src: str, dest: str, opt: jail_conf.Mount.Option) -> jail_conf.Mount:
    """Return a nullfs mount with one option in the "example" jail."""
    return jail_conf.Mount(
        src=pathlib.Path(src),
        dest=pathlib.Path(dest),
        opts=frozenset((opt,)),
        jail_root=pathlib.Path("/jail/example"),
    )


def test_jail_control_missing_mounts_with_no_existing_mounts():
    fake = new_fake(
        cmd_result={
            # no existing mounts
            ("/sbin/mount", "-t", "nullfs", "-p"): (0, "", ""),
        },
    )
    jctl = jail_conf.JailControl("example", fake.module)

    mounts = jctl.missing_mounts(
        [_mount("/a", "/jail/example/b", jail_conf.Mount.Option.READ_ONLY)]
    )

    assert mounts == [
        _mount("/a", "/jail/example/b", jail_conf.Mount.Option.READ_ONLY)
    ]
    assert fake.argv == [
        ["/sbin/mount", "-t", "nullfs", "-p"],  # list mountpoints
    ]


def test_jail_control_missing_mounts_with_no_conflict(
    fs: fake_filesystem.FakeFilesystem,
):
    fs.create_dir("/a")
    fs.create_dir("/jail/example/b")
    fake = new_fake(
        cmd_result={
            ("/usr/sbin/jail", "-e", "\x1f"): (
                0,
                "name=example\x1fpath=/jail/example",
                "",
            ),
            ("/sbin/mount", "-t", "nullfs", "-p"): (
                0,
                "/a /jail/example/b nullfs ro,async 0 0",
                "",
            ),
        },
    )
    jctl = jail_conf.JailControl("example", fake.module)

    mounts = jctl.missing_mounts(
        [_mount("/a", "/jail/example/b", jail_conf.Mount.Option.READ_ONLY)]
    )

    assert mounts == []
    assert fake.argv == [
        ["/sbin/mount", "-t", "nullfs", "-p"],  # list mountpoints
        ["/usr/sbin/jail", "-e", "\x1f"],  # get jail params
    ]


@pytest.mark.parametrize(
    "live_mounts",
    [
        pytest.param("/c /jail/example/b nullfs rw 0 0", id="different source"),
        # Mount.FSType supports only nullfs, so an fstype mismatch cannot be
        # tested.
        pytest.param("/a /jail/example/b nullfs ro 0 0", id="different opts"),
    ],
)
def test_jail_control_missing_mounts_with_conflict(
    live_mounts: str, fs: fake_filesystem.FakeFilesystem
):
    fs.create_dir("/a")
    fs.create_dir("/c")
    fs.create_dir("/jail/example/b")
    fake = new_fake(
        cmd_result={
            ("/usr/sbin/jail", "-e", "\x1f"): (
                0,
                "name=example\x1fpath=/jail/example",
                "",
            ),
            ("/sbin/mount", "-t", "nullfs", "-p"): (
                0,
                live_mounts,
                "",
            ),
        },
    )
    jctl = jail_conf.JailControl("example", fake.module)

    with pytest.raises(error.LabError, match=r"destination.*has a conflict"):
        jctl.missing_mounts(
            [_mount("/a", "/jail/example/b", jail_conf.Mount.Option.READ_WRITE)]
        )

    assert fake.argv == [
        ["/sbin/mount", "-t", "nullfs", "-p"],  # list mountpoints
        ["/usr/sbin/jail", "-e", "\x1f"],  # get jail params
    ]


def test_jail_control_missing_mounts_with_conflict_and_missing(
    fs: fake_filesystem.FakeFilesystem,
):
    fs.create_dir("/c")
    fs.create_dir("/jail/example/d")
    fake = new_fake(
        cmd_result={
            ("/usr/sbin/jail", "-e", "\x1f"): (
                0,
                "name=example\x1fpath=/jail/example",
                "",
            ),
            ("/sbin/mount", "-t", "nullfs", "-p"): (
                0,
                "/c /jail/example/d nullfs ro 0 0",
                "",
            ),
        },
    )
    jctl = jail_conf.JailControl("example", fake.module)

    with pytest.raises(error.LabError, match=r"destination.*has a conflict"):
        jctl.missing_mounts(
            [
                _mount(
                    "/a", "/jail/example/b", jail_conf.Mount.Option.READ_ONLY
                ),
                _mount(
                    "/a", "/jail/example/d", jail_conf.Mount.Option.READ_ONLY
                ),
            ]
        )

    assert fake.argv == [
        ["/sbin/mount", "-t", "nullfs", "-p"],  # list mountpoints
        ["/usr/sbin/jail", "-e", "\x1f"],  # get jail params
    ]


def test_jail_control_missing_mounts_with_existing_and_missing_mounts(
    fs: fake_filesystem.FakeFilesystem,
):
    fs.create_dir("/a")
    fs.create_dir("/jail/example/b")
    fake = new_fake(
        cmd_result={
            ("/usr/sbin/jail", "-e", "\x1f"): (
                0,
                "name=example\x1fpath=/jail/example",
                "",
            ),
            ("/sbin/mount", "-t", "nullfs", "-p"): (
                0,
                "/a /jail/example/b nullfs ro 0 0",
                "",
            ),
        },
    )
    jctl = jail_conf.JailControl("example", fake.module)

    mounts = jctl.missing_mounts(
        [
            _mount("/a", "/jail/example/b", jail_conf.Mount.Option.READ_ONLY),
            _mount("/c", "/jail/example/d", jail_conf.Mount.Option.READ_WRITE),
        ]
    )

    assert mounts == [
        _mount("/c", "/jail/example/d", jail_conf.Mount.Option.READ_WRITE),
    ]
    assert fake.argv == [
        ["/sbin/mount", "-t", "nullfs", "-p"],  # list mountpoints
        ["/usr/sbin/jail", "-e", "\x1f"],  # get jail params
    ]


def test_jail_control_missing_mounts_with_stacked_mounts_top_matches(
    fs: fake_filesystem.FakeFilesystem,
):
    fs.create_dir("/a")
    fs.create_dir("/c")
    fs.create_dir("/jail/example/b")
    fake = new_fake(
        cmd_result={
            ("/usr/sbin/jail", "-e", "\x1f"): (
                0,
                "name=example\x1fpath=/jail/example",
                "",
            ),
            ("/sbin/mount", "-t", "nullfs", "-p"): (
                0,
                "/c /jail/example/b nullfs rw 0 0\n"
                "/a /jail/example/b nullfs ro 0 0",
                "",
            ),
        },
    )
    jctl = jail_conf.JailControl("example", fake.module)

    mounts = jctl.missing_mounts(
        [_mount("/a", "/jail/example/b", jail_conf.Mount.Option.READ_ONLY)]
    )

    assert mounts == []
    assert fake.argv == [
        ["/sbin/mount", "-t", "nullfs", "-p"],  # list mountpoints
        ["/usr/sbin/jail", "-e", "\x1f"],  # get jail params
    ]


def test_jail_control_missing_mounts_with_stacked_mounts_top_conflicts(
    fs: fake_filesystem.FakeFilesystem,
):
    fs.create_dir("/a")
    fs.create_dir("/c")
    fs.create_dir("/jail/example/b")
    fake = new_fake(
        cmd_result={
            ("/usr/sbin/jail", "-e", "\x1f"): (
                0,
                "name=example\x1fpath=/jail/example",
                "",
            ),
            ("/sbin/mount", "-t", "nullfs", "-p"): (
                0,
                "/a /jail/example/b nullfs ro 0 0\n"
                "/c /jail/example/b nullfs rw 0 0",
                "",
            ),
        },
    )
    jctl = jail_conf.JailControl("example", fake.module)

    with pytest.raises(error.LabError, match=r"destination.*has a conflict"):
        jctl.missing_mounts(
            [_mount("/a", "/jail/example/b", jail_conf.Mount.Option.READ_ONLY)]
        )

    assert fake.argv == [
        ["/sbin/mount", "-t", "nullfs", "-p"],  # list mountpoints
        ["/usr/sbin/jail", "-e", "\x1f"],  # get jail params
    ]


def test_jail_control_mount():
    fake = new_fake(
        cmd_result={
            (
                "/sbin/mount",
                "-t",
                "nullfs",
                "-o",
                "ro",
                "/a",
                "/jail/example/b",
            ): (
                0,
                "",
                "",
            ),
            (
                "/sbin/mount",
                "-t",
                "nullfs",
                "-o",
                "rw",
                "/c",
                "/jail/example/d",
            ): (
                0,
                "",
                "",
            ),
        },
    )
    jctl = jail_conf.JailControl("example", fake.module)

    jctl.mount(
        [
            _mount("/a", "/jail/example/b", jail_conf.Mount.Option.READ_ONLY),
            _mount("/c", "/jail/example/d", jail_conf.Mount.Option.READ_WRITE),
        ]
    )

    assert fake.argv == [
        ["/sbin/mount", "-t", "nullfs", "-o", "ro", "/a", "/jail/example/b"],
        ["/sbin/mount", "-t", "nullfs", "-o", "rw", "/c", "/jail/example/d"],
    ]


def test_jail_control_mount_fails():
    fake = new_fake(
        cmd_result={
            (
                "/sbin/mount",
                "-t",
                "nullfs",
                "-o",
                "ro",
                "/a",
                "/jail/example/b",
            ): (
                1,
                "",
                "mount failed",
            ),
        },
    )
    jctl = jail_conf.JailControl("example", fake.module)

    with pytest.raises(error.LabError, match="mount failed"):
        jctl.mount(
            [_mount("/a", "/jail/example/b", jail_conf.Mount.Option.READ_ONLY)]
        )


@pytest.mark.parametrize(
    "mode,want_mode",
    [
        pytest.param("ro", jail_conf.Mount.Option.READ_ONLY, id="read only"),
        pytest.param("rw", jail_conf.Mount.Option.READ_WRITE, id="read write"),
    ],
)
def test_mount_from_module_param(
    mode: str,
    want_mode: jail_conf.Mount.Option,
    fs: fake_filesystem.FakeFilesystem,
):
    param = dict(src="/a/b", dest="m", mode=mode)
    fs.create_dir("/a/b")
    fs.create_dir("/jail/test/m")
    jail_root = pathlib.Path("/jail/test")

    mount = jail_conf.Mount.from_module_param(param, jail_root)

    assert mount.src == pathlib.Path("/a/b")
    assert mount.dest == pathlib.Path("/jail/test/m")
    assert mount.fstype == jail_conf.Mount.FSType.NULLFS
    assert mount.opts == {want_mode}
    assert mount.dump == 0
    assert mount.passno == 0
    assert mount.jail_root == jail_root


@pytest.mark.usefixtures("fake_hier")
@pytest.mark.parametrize(
    "fake_hier,param_override,match",
    [
        pytest.param(
            dict(dirs=["/a", "/jail/test/m"]),
            dict(src="/b"),
            "source.*does not exist",
            id="source does not exist",
        ),
        pytest.param(
            dict(dirs=["/jail/test/m"], files=["/a"]),
            {},
            "source.*does not exist",
            id="source is a file",
        ),
        pytest.param(
            dict(dirs=["/a", "/jail/test/m"]),
            dict(dest="n"),
            "destination.*does not exist",
            id="destination does not exist",
        ),
        pytest.param(
            dict(dirs=["/a"], files=["/jail/test/m"]),
            {},
            "destination.*does not exist",
            id="destination is a file",
        ),
        pytest.param(
            dict(dirs=["/a", "/jail/test/m"]),
            dict(dest="/m"),
            "destination.*must be.*relative",
            id="destination is absolute",
        ),
        pytest.param(
            dict(dirs=["/a", "/jail/test/m"]),
            dict(src="a"),
            "source.*is not an absolute path",
            id="source is relative",
        ),
        pytest.param(
            dict(dirs=["/a", "/jail/test/m"]),
            dict(mode="option-unsupported"),
            "unsupported option",
            id="unsupported mode",
        ),
        pytest.param(
            dict(dirs=["/a", "/jail/m"]),
            dict(dest="../m"),
            r"destination.*\.\.",
            id="destination has ..",
        ),
    ],
    indirect=["fake_hier"],
)
def test_mount_from_module_param_fail(
    param_override: dict[str, str], match: str
):
    param = dict(src="/a", dest="m", mode="ro") | param_override
    jail_root = pathlib.Path("/jail/test")

    with pytest.raises(error.LabError, match=match):
        jail_conf.Mount.from_module_param(param, jail_root)


@pytest.mark.usefixtures("fake_hier")
@pytest.mark.parametrize(
    "fake_hier,fstab,want_override",
    [
        pytest.param(
            dict(dirs=["/a", "/jail/test/b"]),
            "/a /jail/test/b nullfs ro 0 0",
            {},
            id="readonly",
        ),
        pytest.param(
            dict(dirs=["/a", "/jail/test/b"]),
            "/a /jail/test/b nullfs rw 0 0",
            dict(opts={jail_conf.Mount.Option.READ_WRITE}),
            id="read write",
        ),
    ],
    indirect=["fake_hier"],
)
def test_mount_from_fstab(fstab: str, want_override: dict[str, typing.Any]):
    jail_root = pathlib.Path("/jail/test")
    want_spec: dict[str, typing.Any] = (
        dict(
            src="/a",
            dest="/jail/test/b",
            opts={jail_conf.Mount.Option.READ_ONLY},
            jail_root="/jail/test",
        )
        | want_override
    )
    want = jail_conf.Mount(
        src=pathlib.Path(want_spec["src"]),
        dest=pathlib.Path(want_spec["dest"]),
        opts=want_spec["opts"],
        jail_root=pathlib.Path(want_spec["jail_root"]),
    )

    got = jail_conf.Mount.from_fstab(fstab, jail_root)

    assert got == want


@pytest.mark.usefixtures("fake_hier")
@pytest.mark.parametrize(
    "fake_hier,fstab,match",
    [
        pytest.param(
            dict(dirs=["/jail/test/b"]),
            "/a /jail/test/b nullfs ro 0 0",
            "source.*does not exist",
            id="source does not exist",
        ),
        pytest.param(
            dict(dirs=["/jail/test/b"], files=["/a"]),
            "/a /jail/test/b nullfs ro 0 0",
            "source.*is not a folder",
            id="source is a file",
        ),
        pytest.param(
            dict(dirs=["/a"]),
            "/a /jail/test/b nullfs ro 0 0",
            "destination.*does not exist",
            id="destination does not exist",
        ),
        pytest.param(
            dict(dirs=["/a"], files=["/jail/test/b"]),
            "/a /jail/test/b nullfs ro 0 0",
            "destination.*is not a folder",
            id="destination is a file",
        ),
        pytest.param(
            dict(dirs=["/a", "/jail/b"]),
            "/a /jail/b nullfs ro 0 0",
            "destination.*not relative to.*jail root",
            id="destination is outside of jail root",
        ),
        pytest.param(
            {},
            "/a /jail/test/b",
            "invalid line",
            id="few items in the line",
        ),
        pytest.param(
            dict(dirs=["/a", "/jail/test/b"]),
            "/a /jail/test/b tmpfs ro 0 0",
            "invalid line",
            id="unsupported fstype",
        ),
        pytest.param(
            dict(dirs=["/a", "/jail/test/b"]),
            "/a /jail/test/b nullfs test-option 0 0",
            "invalid line",
            id="unsupported option",
        ),
        pytest.param(
            dict(dirs=["/a", "/jail/test/b"]),
            "a /jail/test/b nullfs ro 0 0",
            "source.*is not an absolute path",
            id="relative source",
        ),
    ],
    indirect=["fake_hier"],
)
def test_mount_from_fstab_fail(fstab: str, match: str):
    jail_root = pathlib.Path("/jail/test")

    with pytest.raises(error.LabError, match=match):
        jail_conf.Mount.from_fstab(fstab, jail_root)


@pytest.mark.usefixtures("fake_hier")
@pytest.mark.parametrize(
    "fake_hier,param,want_override",
    [
        pytest.param(
            dict(dirs=["/a", "/jail/test/b"]),
            "/a /jail/test/b nullfs ro 0 0",
            {},
            id="readonly",
        ),
        pytest.param(
            dict(dirs=["/a", "/jail/test/b"]),
            "/a /jail/test/b nullfs rw 0 0",
            dict(opts={jail_conf.Mount.Option.READ_WRITE}),
            id="read write",
        ),
        pytest.param(
            dict(dirs=["/a", "/jail/test/b"]),
            "/a $path/b nullfs ro 0 0",
            {},
            id="relative dest",
        ),
    ],
    indirect=["fake_hier"],
)
def test_mount_from_jail_param_mount(
    param: str, want_override: dict[str, typing.Any]
):
    jail_root = pathlib.Path("/jail/test")
    want_spec: dict[str, typing.Any] = (
        dict(
            src="/a",
            dest="/jail/test/b",
            opts={jail_conf.Mount.Option.READ_ONLY},
            jail_root="/jail/test",
        )
        | want_override
    )
    want = jail_conf.Mount(
        src=pathlib.Path(want_spec["src"]),
        dest=pathlib.Path(want_spec["dest"]),
        opts=want_spec["opts"],
        jail_root=pathlib.Path(want_spec["jail_root"]),
    )

    got = jail_conf.Mount.from_jail_param_mount(param, jail_root)

    assert got == want


@pytest.mark.usefixtures("fake_hier")
@pytest.mark.parametrize(
    "fake_hier,param,match",
    [
        pytest.param(
            dict(dirs=["/jail/test/b"]),
            "/a /jail/test/b nullfs ro 0 0",
            "source.*does not exist",
            id="source does not exist",
        ),
        pytest.param(
            dict(dirs=["/jail/test/b"], files=["/a"]),
            "/a /jail/test/b nullfs ro 0 0",
            "source.*is not a folder",
            id="source is a file",
        ),
        pytest.param(
            dict(dirs=["/a"]),
            "/a /jail/test/b nullfs ro 0 0",
            "destination.*does not exist",
            id="destination does not exist",
        ),
        pytest.param(
            dict(dirs=["/a"]),
            "/a /jail/outside/b nullfs ro 0 0",
            "destination.*is not relative to.*jail",
            id="destination is not relative to jail",
        ),
        pytest.param(
            dict(dirs=["/a"], files=["/jail/test/b"]),
            "/a /jail/test/b nullfs ro 0 0",
            "destination.*is not a folder",
            id="destination is a file",
        ),
        pytest.param(
            dict(dirs=["/a"]),
            "/a $path/b nullfs ro 0 0",
            "destination.*does not exist",
            id="relative destination does not exist",
        ),
        pytest.param(
            dict(dirs=["/a"], files=["/jail/test/b"]),
            "/a $path/b nullfs ro 0 0",
            "destination.*is not a folder",
            id="relative destination is a file",
        ),
        pytest.param(
            dict(dirs=["/a", "/jail/test/b"]),
            "/a $path/b",
            "invalid line",
            id="few items in the line",
        ),
        pytest.param(
            dict(dirs=["/a", "/jail/test/b"]),
            "/a /jail/test/b tmpfs ro 0 0",
            "invalid line",
            id="unsupported fstype",
        ),
        pytest.param(
            dict(dirs=["/a", "/jail/test/b"]),
            "/a /jail/test/b nullfs test-option 0 0",
            "invalid line",
            id="unsupported option",
        ),
        pytest.param(
            dict(dirs=["/a", "/jail/test/b"]),
            "a /jail/test/b nullfs ro 0 0",
            "source.*is not an absolute path",
            id="relative source",
        ),
        pytest.param(
            dict(dirs=["/a", "/jail/b"]),
            "/a /jail/test/../b nullfs ro 0 0",
            r"destination.*\.\.",
            id="destination has ..",
        ),
    ],
    indirect=["fake_hier"],
)
def test_mount_from_jail_param_mount_fail(param: str, match: str):
    jail_root = pathlib.Path("/jail/test")

    with pytest.raises(error.LabError, match=match):
        jail_conf.Mount.from_jail_param_mount(param, jail_root)


@pytest.mark.parametrize(
    "override,want",
    [
        pytest.param(
            dict(opts=(jail_conf.Mount.Option.READ_ONLY,)),
            "/a /jail/example/b nullfs ro 0 0",
            id="one option",
        ),
        pytest.param(
            dict(
                opts=(
                    jail_conf.Mount.Option.READ_ONLY,
                    jail_conf.Mount.Option.ASYNC,
                ),
            ),
            "/a /jail/example/b nullfs async,ro 0 0",
            id="two options",
        ),
    ],
)
def test_mount_fstab(override: dict[str, typing.Any], want: str):
    spec: dict[str, typing.Any] = (
        dict(
            src="/a",
            dest="/jail/example/b",
            jail_root="/jail/example",
        )
        | override
    )
    mount = jail_conf.Mount(
        src=pathlib.Path(spec["src"]),
        dest=pathlib.Path(spec["dest"]),
        opts=frozenset(spec["opts"]),
        jail_root=pathlib.Path(spec["jail_root"]),
    )

    got = mount.fstab()

    assert got == want


@pytest.mark.parametrize(
    "override,want",
    [
        pytest.param(
            dict(opts=(jail_conf.Mount.Option.READ_ONLY,)),
            "/a $path/b nullfs ro 0 0",
            id="one option",
        ),
        pytest.param(
            dict(
                opts=(
                    jail_conf.Mount.Option.READ_ONLY,
                    jail_conf.Mount.Option.ASYNC,
                ),
            ),
            "/a $path/b nullfs async,ro 0 0",
            id="two options",
        ),
    ],
)
def test_mount_jail_param_mount(override: dict[str, typing.Any], want: str):
    spec: dict[str, typing.Any] = (
        dict(
            src="/a",
            dest="/jail/example/b",
            jail_root="/jail/example",
        )
        | override
    )
    mount = jail_conf.Mount(
        src=pathlib.Path(spec["src"]),
        dest=pathlib.Path(spec["dest"]),
        opts=frozenset(spec["opts"]),
        jail_root=pathlib.Path(spec["jail_root"]),
    )

    got = mount.jail_param_mount()

    assert got == want


@pytest.mark.parametrize(
    "override",
    [
        pytest.param(dict(jail_root="/jail/x"), id="different jail root"),
        pytest.param(dict(dump=1), id="different dump"),
        pytest.param(dict(passno=1), id="different passno"),
    ],
)
def test_mount_equal(override: dict[str, typing.Any]):
    spec_a: dict[str, typing.Any] = dict(
        src="/a",
        dest="/jail/example/b",
        opts=(jail_conf.Mount.Option.READ_ONLY,),
        jail_root="/jail/example",
    )
    spec_b = spec_a | override
    a = jail_conf.Mount(
        src=pathlib.Path(spec_a["src"]),
        dest=pathlib.Path(spec_a["dest"]),
        opts=frozenset(spec_a["opts"]),
        dump=spec_a.get("dump", 0),
        passno=spec_a.get("passno", 0),
        jail_root=pathlib.Path(spec_a["jail_root"]),
    )
    b = jail_conf.Mount(
        src=pathlib.Path(spec_b["src"]),
        dest=pathlib.Path(spec_b["dest"]),
        opts=frozenset(spec_b["opts"]),
        dump=spec_b.get("dump", 0),
        passno=spec_b.get("passno", 0),
        jail_root=pathlib.Path(spec_b["jail_root"]),
    )

    assert a == b
    assert hash(a) == hash(b)


@pytest.mark.parametrize(
    "override",
    [
        pytest.param(dict(src="/c"), id="different src"),
        pytest.param(dict(dest="/jail/example/c"), id="different dest"),
        pytest.param(
            dict(opts=(jail_conf.Mount.Option.READ_WRITE,)),
            id="different opts",
        ),
        pytest.param(
            dict(
                opts=(
                    jail_conf.Mount.Option.READ_ONLY,
                    jail_conf.Mount.Option.NO_EXEC,
                )
            ),
            id="extra opts",
        ),
    ],
)
def test_mount_not_equal(override: dict[str, typing.Any]):
    spec_a: dict[str, typing.Any] = dict(
        src="/a",
        dest="/jail/example/b",
        opts=(jail_conf.Mount.Option.READ_ONLY,),
        jail_root="/jail/example",
    )
    spec_b = spec_a | override
    a = jail_conf.Mount(
        src=pathlib.Path(spec_a["src"]),
        dest=pathlib.Path(spec_a["dest"]),
        opts=frozenset(spec_a["opts"]),
        jail_root=pathlib.Path(spec_a["jail_root"]),
    )
    b = jail_conf.Mount(
        src=pathlib.Path(spec_b["src"]),
        dest=pathlib.Path(spec_b["dest"]),
        opts=frozenset(spec_b["opts"]),
        jail_root=pathlib.Path(spec_b["jail_root"]),
    )

    assert a != b
