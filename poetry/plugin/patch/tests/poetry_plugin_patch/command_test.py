# Copyright 2026 Samvel Khalatyan. All rights reserved.
#
# Use of this source code is governed by a BSD-style
# license that can be found in the LICENSE file.

import dataclasses
import pathlib
import types
from typing import Any, cast

import pytest
from cleo.testers import command_tester
from poetry.utils import env

from poetry import poetry
from poetry_plugin_patch import command, error, patch, spec


@dataclasses.dataclass(frozen=True)
class Params:
    specs: list[dict[str, Any]]
    dists: frozenset[str] = frozenset()
    patch_error: error.PatchError | None = None


@dataclasses.dataclass(frozen=True)
class Want:
    status: int = 0
    out: str = ""
    err: str = ""
    patched: list[str] = dataclasses.field(default_factory=list)


_SPEC = {"package": "foo", "patches": ["foo.patch"]}


@pytest.mark.parametrize(
    "params, want",
    [
        pytest.param(
            Params(specs=[]),
            Want(),
            id="no specs",
        ),
        pytest.param(
            Params(specs=[{"package": "foo"}]),
            Want(status=1, err="patches must be a list of strings"),
            id="invalid spec",
        ),
        pytest.param(
            Params(specs=[_SPEC]),
            Want(status=1, err="package not found foo"),
            id="package not found",
        ),
        pytest.param(
            Params(specs=[_SPEC], dists=frozenset({"foo"})),
            Want(out="patched foo", patched=["foo"]),
            id="patched",
        ),
        pytest.param(
            Params(
                specs=[_SPEC],
                dists=frozenset({"foo"}),
                patch_error=error.AlreadyPatchedError("foo"),
            ),
            Want(out="package foo is already patched", patched=["foo"]),
            id="already patched",
        ),
        pytest.param(
            Params(
                specs=[_SPEC],
                dists=frozenset({"foo"}),
                patch_error=error.PatchError("test error"),
            ),
            Want(status=1, err="test error", patched=["foo"]),
            id="patch error",
        ),
    ],
)
def test_handle(
    params: Params,
    want: Want,
    tmp_path: pathlib.Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    (tmp_path / "foo.patch").touch()
    patched = []

    def fake_patch(dist: str, patch_spec: spec.PatchSpec) -> None:
        patched.append(dist)
        if params.patch_error is not None:
            raise params.patch_error

    monkeypatch.setattr(patch, "patch", fake_patch)
    cmd = command.PatchCommand()
    cmd.set_poetry(
        cast(
            poetry.Poetry,
            types.SimpleNamespace(
                pyproject_path=tmp_path / "pyproject.toml",
                pyproject=types.SimpleNamespace(
                    data={
                        "tool": {"poetry-plugin-patch": {"spec": params.specs}}
                    }
                ),
            ),
        )
    )
    cmd.set_env(
        cast(
            env.Env,
            types.SimpleNamespace(
                site_packages=types.SimpleNamespace(
                    find_distribution=lambda name: (
                        name if name in params.dists else None
                    )
                )
            ),
        )
    )
    tester = command_tester.CommandTester(cmd)

    status = tester.execute()

    assert status == want.status
    assert tester.io.fetch_output().strip() == want.out
    err = tester.io.fetch_error()
    assert want.err in err
    assert bool(err) == bool(want.err)
    assert patched == want.patched
