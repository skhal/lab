# Copyright 2026 Samvel Khalatyan. All rights reserved.
#
# Use of this source code is governed by a BSD-style
# license that can be found in the LICENSE file.

import contextlib
import dataclasses
import pathlib
from typing import Any

import pytest
from pyfakefs import fake_filesystem

from poetry_plugin_patch import error, spec


@pytest.fixture
def fake_fs(
    request: pytest.FixtureRequest, fs: fake_filesystem.FakeFilesystem
) -> None:
    files: list[str] = request.param
    for f in files:
        fs.create_file(f)


@dataclasses.dataclass(frozen=True)
class Want:
    patch_spec: spec.PatchSpec | None = None
    expect: contextlib.AbstractContextManager[Any] = dataclasses.field(
        default_factory=contextlib.nullcontext
    )


@pytest.mark.parametrize(
    "patch_spec,base,want",
    (
        pytest.param(
            {},
            pathlib.Path("/tmp"),
            Want(
                expect=pytest.raises(error.InvalidSpecError),
            ),
            id="empty spec",
        ),
        pytest.param(
            dict(package="test", patches=[], test="unexpected field"),
            pathlib.Path("/tmp"),
            Want(
                expect=pytest.raises(error.InvalidSpecError),
            ),
            id="unknown fields",
        ),
    ),
)
def test_parse(patch_spec: dict, base: pathlib.Path, want: Want) -> None:
    with want.expect:
        got = spec.PatchSpec.parse(patch_spec, base)

        assert got == want.patch_spec


@pytest.mark.usefixtures("fake_fs")
@pytest.mark.parametrize(
    "fake_fs,patch_spec,base,want",
    (
        pytest.param(
            [],
            dict(patches=[]),
            pathlib.Path("/tmp"),
            Want(
                expect=pytest.raises(error.InvalidSpecError),
            ),
            id="missing",
        ),
        pytest.param(
            ["/tmp/a.patch"],
            dict(package="", patches=["a.patch"]),
            pathlib.Path("/tmp"),
            Want(
                expect=pytest.raises(error.InvalidSpecError),
            ),
            id="empty",
        ),
        pytest.param(
            ["/tmp/a.patch"],
            dict(package=123, patches=["a.patch"]),
            pathlib.Path("/tmp"),
            Want(
                expect=pytest.raises(error.InvalidSpecError),
            ),
            id="must be a string",
        ),
    ),
    indirect=["fake_fs"],
)
def test_parse_package(
    patch_spec: dict, base: pathlib.Path, want: Want
) -> None:
    with want.expect:
        got = spec.PatchSpec.parse(patch_spec, base)

        assert got == want.patch_spec


@pytest.mark.usefixtures("fake_fs")
@pytest.mark.parametrize(
    "fake_fs,patch_spec,base,want",
    (
        pytest.param(
            [],
            dict(package="test"),
            pathlib.Path("/tmp"),
            Want(
                expect=pytest.raises(error.InvalidSpecError),
            ),
            id="missing",
        ),
        pytest.param(
            [],
            dict(package="test", patches="not a list"),
            pathlib.Path("/tmp"),
            Want(
                expect=pytest.raises(error.InvalidSpecError),
            ),
            id="not a list",
        ),
        pytest.param(
            [],
            dict(package="test", patches=[1, 2, 3]),
            pathlib.Path("/tmp"),
            Want(
                expect=pytest.raises(error.InvalidSpecError),
            ),
            id="not a list of strings",
        ),
        pytest.param(
            ["/tmp/a.patch"],
            dict(package="test", patches=["/tmp/a.patch"]),
            pathlib.Path("/tmp"),
            Want(
                expect=pytest.raises(error.InvalidSpecError),
            ),
            id="absolute path",
        ),
        pytest.param(
            [],
            dict(package="test", patches=[]),
            pathlib.Path("/tmp"),
            Want(
                patch_spec=spec.PatchSpec(package="test", patches=tuple()),
            ),
            id="empty",
        ),
        pytest.param(
            ["/tmp/a.patch"],
            dict(package="test", patches=["a.patch"]),
            pathlib.Path("/tmp"),
            Want(
                patch_spec=spec.PatchSpec(
                    package="test",
                    patches=(pathlib.Path("/tmp/a.patch"),),
                    strip=1,
                ),
            ),
            id="relative patch",
        ),
    ),
    indirect=["fake_fs"],
)
def test_parse_patches(
    patch_spec: dict, base: pathlib.Path, want: Want
) -> None:
    with want.expect:
        got = spec.PatchSpec.parse(patch_spec, base)

        assert got == want.patch_spec


@pytest.mark.usefixtures("fake_fs")
@pytest.mark.parametrize(
    "fake_fs,patch_spec,base,want",
    (
        pytest.param(
            ["/tmp/a.patch"],
            dict(package="test", patches=["a.patch"], strip="test"),
            pathlib.Path("/tmp"),
            Want(
                expect=pytest.raises(error.InvalidSpecError),
            ),
            id="not integer",
        ),
        pytest.param(
            ["/tmp/a.patch"],
            dict(package="test", patches=["a.patch"], strip=True),
            pathlib.Path("/tmp"),
            Want(
                expect=pytest.raises(error.InvalidSpecError),
            ),
            id="bool",
        ),
        pytest.param(
            ["/tmp/a.patch"],
            dict(package="test", patches=["a.patch"], strip=-1),
            pathlib.Path("/tmp"),
            Want(
                expect=pytest.raises(error.InvalidSpecError),
            ),
            id="negative",
        ),
        pytest.param(
            ["/tmp/a.patch"],
            dict(package="test", patches=["a.patch"]),
            pathlib.Path("/tmp"),
            Want(
                patch_spec=spec.PatchSpec(
                    package="test",
                    patches=(pathlib.Path("/tmp/a.patch"),),
                    strip=1,
                ),
            ),
            id="implicit strip",
        ),
        pytest.param(
            ["/tmp/a.patch"],
            dict(package="test", patches=["a.patch"], strip=2),
            pathlib.Path("/tmp"),
            Want(
                patch_spec=spec.PatchSpec(
                    package="test",
                    patches=(pathlib.Path("/tmp/a.patch"),),
                    strip=2,
                ),
            ),
            id="explicit strip",
        ),
    ),
    indirect=["fake_fs"],
)
def test_parse_strip(patch_spec: dict, base: pathlib.Path, want: Want) -> None:
    with want.expect:
        got = spec.PatchSpec.parse(patch_spec, base)

        assert got == want.patch_spec
