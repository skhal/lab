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
from typing import Sequence
from unittest import mock

import pytest
from ansible_collections.lab.general.plugins.module_utils import error

_MODULE_PATH = (
    pathlib.Path(__file__).parents[4]
    / "roles/jail_skel/library/pkg_bootstrap.py"
)


@pytest.fixture
def pkg_bootstrap():
    """Loads pkg_bootstrap.py with a fake ansible.module_utils.basic.

    The module is registered in sys.modules so that pyfakefs patches its os and
    shutil references.
    """
    fake_basic = types.SimpleNamespace(AnsibleModule=object)
    with mock.patch.dict(
        sys.modules, {"ansible.module_utils.basic": fake_basic}
    ):
        spec = importlib.util.spec_from_file_location(
            "pkg_bootstrap", _MODULE_PATH
        )
        assert spec is not None
        assert spec.loader is not None
        mod = importlib.util.module_from_spec(spec)
        sys.modules["pkg_bootstrap"] = mod
        spec.loader.exec_module(mod)
        yield mod


_KEYS = "/usr/share/keys"
_ROOT = "/jail"


@dataclasses.dataclass(frozen=True)
class FakeRunner:
    """Fakes pkg(8) commands.

    query and install are the results of `pkg query` and `pkg install`.
    commands records every command that runs.
    """

    check_mode: bool
    query: tuple[int, str, str] = (os.EX_OK, "", "")
    install: tuple[int, str, str] = (os.EX_OK, "", "")
    commands: list[Sequence[str]] = dataclasses.field(default_factory=list)

    def run_command(self, cmd: Sequence[str]) -> tuple[int, str, str]:
        self.commands.append(cmd)
        if "query" in cmd:
            return self.query
        if "install" in cmd:
            return self.install
        return (os.EX_OK, "", "")


def new_pkg(pkg_bootstrap, *, check_mode: bool):
    return pkg_bootstrap.PKG(FakeRunner(check_mode=check_mode))


@pytest.fixture
def keys(pkg_bootstrap, fs):
    """Creates source keys in the fake filesystem.

    The pkg_bootstrap fixture must come first so that the module is loaded
    from the real filesystem, before pyfakefs replaces it.
    """
    fs.create_file(f"{_KEYS}/pkg/trusted/a", contents="A")
    fs.create_file(f"{_KEYS}/pkg/revoked/b", contents="B")
    fs.create_dir(_ROOT)
    return _KEYS


def dest(path: str) -> pathlib.Path:
    return pathlib.Path(_ROOT + _KEYS) / path


def test_fresh_install(pkg_bootstrap, keys):
    pkg = new_pkg(pkg_bootstrap, check_mode=False)

    pkg.bootstrap(_ROOT)

    assert pkg.changed
    assert len(pkg.diff) == 2
    assert dest("pkg/trusted/a").read_text() == "A"
    assert dest("pkg/revoked/b").read_text() == "B"


def test_existing_dest_dir(pkg_bootstrap, keys, fs):
    fs.create_dir(_ROOT + _KEYS)
    pkg = new_pkg(pkg_bootstrap, check_mode=False)

    pkg.bootstrap(_ROOT)

    assert dest("pkg/trusted/a").read_text() == "A"


def test_idempotent(pkg_bootstrap, keys):
    new_pkg(pkg_bootstrap, check_mode=False).bootstrap(_ROOT)
    pkg = new_pkg(pkg_bootstrap, check_mode=False)

    pkg.bootstrap(_ROOT)

    assert not pkg.changed
    assert pkg.diff == []


def test_outdated_file_is_replaced(pkg_bootstrap, keys, fs):
    fs.create_file(str(dest("pkg/trusted/a")), contents="old")
    pkg = new_pkg(pkg_bootstrap, check_mode=False)

    pkg.bootstrap(_ROOT)

    assert dest("pkg/trusted/a").read_text() == "A"
    assert {d["before"]["state"] for d in pkg.diff} == {"outdated", "absent"}


def test_check_mode(pkg_bootstrap, keys):
    pkg = new_pkg(pkg_bootstrap, check_mode=True)

    pkg.bootstrap(_ROOT)

    assert pkg.changed
    assert len(pkg.diff) == 2
    assert not pathlib.Path(_ROOT + _KEYS).exists()


def test_error_propagates(pkg_bootstrap, keys):
    pkg = new_pkg(pkg_bootstrap, check_mode=False)

    with (
        mock.patch.object(
            pkg_bootstrap.shutil, "copy2", side_effect=OSError("boom")
        ),
        pytest.raises(pkg_bootstrap.BootstrapError) as exc,
    ):
        pkg.bootstrap(_ROOT)

    assert "boom" in error.error_chain(exc.value)
    assert not pkg.changed


@pytest.mark.parametrize("check_mode", [False, True])
def test_missing_source_fails(pkg_bootstrap, fs, check_mode):
    fs.create_dir(_ROOT)
    pkg = new_pkg(pkg_bootstrap, check_mode=check_mode)

    with pytest.raises(pkg_bootstrap.BootstrapError) as exc:
        pkg.bootstrap(_ROOT)

    assert _KEYS in str(exc.value)
    assert not pkg.changed
    assert os.listdir(_ROOT) == []


def _install_cmd(*packages: str) -> list[str]:
    return ["/usr/sbin/pkg", "--rootdir", _ROOT, "install", "--yes", *packages]


@pytest.fixture
def root(pkg_bootstrap, fs):
    """Creates the jail rootdir in the fake filesystem."""
    fs.create_dir(_ROOT)
    return _ROOT


def test_install_missing_packages(pkg_bootstrap, root):
    runner = FakeRunner(check_mode=False, query=(os.EX_OK, "vim\n", ""))
    pkg = pkg_bootstrap.PKG(runner)

    pkg.install(["vim", "git"], rootdir=root)

    assert runner.commands[-1] == _install_cmd("git")
    assert pkg.installed_packages == ["git"]
    assert [d["after_header"] for d in pkg.diff] == ["git"]
    assert pkg.changed


def test_install_missing_rootdir(pkg_bootstrap, fs):
    runner = FakeRunner(check_mode=False)
    pkg = pkg_bootstrap.PKG(runner)

    pkg.install(["git"], rootdir=_ROOT)

    assert runner.commands == [_install_cmd("git")]
    assert pkg.installed_packages == ["git"]
    assert pkg.changed


def test_install_all_present(pkg_bootstrap, root):
    runner = FakeRunner(check_mode=False, query=(os.EX_OK, "git\nvim\n", ""))
    pkg = pkg_bootstrap.PKG(runner)

    pkg.install(["vim", "git"], rootdir=root)

    assert all("install" not in cmd for cmd in runner.commands)
    assert pkg.installed_packages == []
    assert pkg.diff == []
    assert not pkg.changed


def test_install_check_mode(pkg_bootstrap, root):
    runner = FakeRunner(check_mode=True, query=(os.EX_OK, "vim\n", ""))
    pkg = pkg_bootstrap.PKG(runner)

    pkg.install(["vim", "git"], rootdir=root)

    assert all("install" not in cmd for cmd in runner.commands)
    assert pkg.installed_packages == ["git"]
    assert [d["after_header"] for d in pkg.diff] == ["git"]
    assert pkg.changed


def test_install_query_fails(pkg_bootstrap, root):
    runner = FakeRunner(check_mode=False, query=(1, "", "boom"))
    pkg = pkg_bootstrap.PKG(runner)

    with pytest.raises(pkg_bootstrap.InstallError) as exc:
        pkg.install(["git"], rootdir=root)

    assert "boom" in str(exc.value)
    assert not pkg.changed


def test_install_fails(pkg_bootstrap, root):
    runner = FakeRunner(check_mode=False, install=(1, "", "boom"))
    pkg = pkg_bootstrap.PKG(runner)

    with pytest.raises(pkg_bootstrap.InstallError) as exc:
        pkg.install(["git"], rootdir=root)

    assert "git" in str(exc.value)
    assert "boom" in str(exc.value)
    assert pkg.installed_packages == []
    assert pkg.diff == []
    assert not pkg.changed
