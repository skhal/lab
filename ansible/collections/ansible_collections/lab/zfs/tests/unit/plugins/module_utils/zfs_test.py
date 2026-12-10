# Copyright 2026 Samvel Khalatyan. All rights reserved.
#
# Use of this source code is governed by a BSD-style
# license that can be found in the LICENSE file.

from __future__ import annotations

import contextlib
import dataclasses
from typing import Any, Sequence, cast

import pytest
from ansible_collections.lab.general.plugins.module_utils import runner
from ansible_collections.lab.zfs.plugins.module_utils import zfs


@dataclasses.dataclass(kw_only=True)
class FakeAnsibleModule:
    run_command_return: tuple[int, str, str]
    check_mode: bool
    cmd: list[Sequence[str]] | None = dataclasses.field(
        default=None, init=False, repr=False
    )

    def run_command(self, cmd: Sequence[str]) -> tuple[int, str, str]:
        if self.cmd is None:
            self.cmd = [cmd]
        else:
            self.cmd.append(cmd)
        return self.run_command_return


@dataclasses.dataclass(frozen=True)
class ModuleParams:
    __test__ = False

    _: dataclasses.KW_ONLY
    run_command_return: tuple[int, str, str] = dataclasses.field(
        default=(0, "", "")
    )
    check_mode: bool = dataclasses.field(default=False)


@pytest.fixture
def module(request) -> FakeAnsibleModule:
    test_case: ModuleParams = request.param
    return FakeAnsibleModule(
        run_command_return=test_case.run_command_return,
        check_mode=test_case.check_mode,
    )


class TestZFSGet:
    @dataclasses.dataclass(frozen=True)
    class Args:
        __test__ = False

        _: dataclasses.KW_ONLY
        name: str
        props: list[zfs.ZFS.Property]

    @dataclasses.dataclass(frozen=True)
    class Want:
        __test__ = False

        _: dataclasses.KW_ONLY
        expect: contextlib.AbstractContextManager[Any] = dataclasses.field(
            default_factory=contextlib.nullcontext
        )
        cmd: list[str] = dataclasses.field(default_factory=list)
        props: list[str] = dataclasses.field(default_factory=list)

    _PARAMS = (
        pytest.param(
            ModuleParams(run_command_return=(0, "zroot/test-dset-name", "")),
            Args(
                name="zroot/test-dset",
                props=[zfs.ZFS.Property.NAME],
            ),
            Want(
                cmd=[
                    "/sbin/zfs",
                    zfs.ZFS.Command.GET,
                    zfs.ZFS.GetFlag.NO_HEADER,
                    zfs.ZFS.GetFlag.PARSABLE_VALUE,
                    zfs.ZFS.GetFlag.COLUMN,
                    "value",
                    zfs.ZFS.Property.NAME,
                    "zroot/test-dset",
                ],
                props=[
                    "zroot/test-dset-name",
                ],
            ),
            id="dataset exists, get name",
        ),
        pytest.param(
            ModuleParams(
                run_command_return=(0, "zroot/test-dset-name", ""),
                check_mode=True,
            ),
            Args(
                name="zroot/test-dset",
                props=[zfs.ZFS.Property.NAME],
            ),
            Want(
                cmd=[
                    "/sbin/zfs",
                    zfs.ZFS.Command.GET,
                    zfs.ZFS.GetFlag.NO_HEADER,
                    zfs.ZFS.GetFlag.PARSABLE_VALUE,
                    zfs.ZFS.GetFlag.COLUMN,
                    "value",
                    zfs.ZFS.Property.NAME,
                    "zroot/test-dset",
                ],
                props=[
                    "zroot/test-dset-name",
                ],
            ),
            id="check mode: dataset exists, get name",
        ),
        pytest.param(
            ModuleParams(
                run_command_return=(
                    1,
                    "",
                    "cannot open 'zroot/test-dset': dataset does not exist",
                ),
            ),
            Args(
                name="zroot/test-dset",
                props=[zfs.ZFS.Property.NAME],
            ),
            Want(
                expect=pytest.raises(zfs.DatasetNotExistError),
                cmd=[
                    "/sbin/zfs",
                    zfs.ZFS.Command.GET,
                    zfs.ZFS.GetFlag.NO_HEADER,
                    zfs.ZFS.GetFlag.PARSABLE_VALUE,
                    zfs.ZFS.GetFlag.COLUMN,
                    "value",
                    zfs.ZFS.Property.NAME,
                    "zroot/test-dset",
                ],
            ),
            id="dataset does not exist, get name",
        ),
        pytest.param(
            ModuleParams(
                run_command_return=(
                    1,
                    "",
                    "cannot open 'zroot/test-dset': permission denied",
                ),
            ),
            Args(
                name="zroot/test-dset",
                props=[zfs.ZFS.Property.NAME],
            ),
            Want(
                expect=pytest.raises(zfs.CommandError),
                cmd=[
                    "/sbin/zfs",
                    zfs.ZFS.Command.GET,
                    zfs.ZFS.GetFlag.NO_HEADER,
                    zfs.ZFS.GetFlag.PARSABLE_VALUE,
                    zfs.ZFS.GetFlag.COLUMN,
                    "value",
                    zfs.ZFS.Property.NAME,
                    "zroot/test-dset",
                ],
            ),
            id="command fails, get name",
        ),
        pytest.param(
            ModuleParams(
                run_command_return=(
                    1,
                    "",
                    "cannot open 'zroot/test-dset': dataset does not exist",
                ),
                check_mode=True,
            ),
            Args(
                name="zroot/test-dset",
                props=[zfs.ZFS.Property.NAME],
            ),
            Want(
                expect=pytest.raises(zfs.DatasetNotExistError),
                cmd=[
                    "/sbin/zfs",
                    zfs.ZFS.Command.GET,
                    zfs.ZFS.GetFlag.NO_HEADER,
                    zfs.ZFS.GetFlag.PARSABLE_VALUE,
                    zfs.ZFS.GetFlag.COLUMN,
                    "value",
                    zfs.ZFS.Property.NAME,
                    "zroot/test-dset",
                ],
            ),
            id="check mode: dataset does not exist, get name",
        ),
        pytest.param(
            ModuleParams(
                run_command_return=(
                    0,
                    "zroot/test-dset-name\nzroot/test-dset-mountpoint",
                    "",
                ),
            ),
            Args(
                name="zroot/test-dset",
                props=[zfs.ZFS.Property.NAME, zfs.ZFS.Property.MOUNTPOINT],
            ),
            Want(
                cmd=[
                    "/sbin/zfs",
                    zfs.ZFS.Command.GET,
                    zfs.ZFS.GetFlag.NO_HEADER,
                    zfs.ZFS.GetFlag.PARSABLE_VALUE,
                    zfs.ZFS.GetFlag.COLUMN,
                    "value",
                    ",".join(
                        (zfs.ZFS.Property.NAME, zfs.ZFS.Property.MOUNTPOINT)
                    ),
                    "zroot/test-dset",
                ],
                props=[
                    "zroot/test-dset-name",
                    "zroot/test-dset-mountpoint",
                ],
            ),
            id="dataset exists, get multiple properties",
        ),
        pytest.param(
            ModuleParams(
                run_command_return=(
                    0,
                    "zroot/test-dset-name\nzroot/test-dset-mountpoint",
                    "",
                ),
                check_mode=True,
            ),
            Args(
                name="zroot/test-dset",
                props=[zfs.ZFS.Property.NAME, zfs.ZFS.Property.MOUNTPOINT],
            ),
            Want(
                cmd=[
                    "/sbin/zfs",
                    zfs.ZFS.Command.GET,
                    zfs.ZFS.GetFlag.NO_HEADER,
                    zfs.ZFS.GetFlag.PARSABLE_VALUE,
                    zfs.ZFS.GetFlag.COLUMN,
                    "value",
                    ",".join(
                        (zfs.ZFS.Property.NAME, zfs.ZFS.Property.MOUNTPOINT)
                    ),
                    "zroot/test-dset",
                ],
                props=[
                    "zroot/test-dset-name",
                    "zroot/test-dset-mountpoint",
                ],
            ),
            id="check mode: dataset exists, get multiple properties",
        ),
    )

    @pytest.mark.parametrize(
        "module,args,want",
        _PARAMS,
        indirect=["module"],
    )
    @staticmethod
    def test(module: FakeAnsibleModule, args: Args, want: Want) -> None:
        zfs_cli = zfs.ZFS(cast(runner.Runner, module))

        props = []
        with want.expect:
            props = zfs_cli.get(args.name, *args.props)

        assert module.cmd == [want.cmd]
        assert props == want.props


class TestZFSClone:
    @dataclasses.dataclass(frozen=True)
    class Args:
        __test__ = False

        _: dataclasses.KW_ONLY
        snapshot: str
        dset: str
        props: dict[zfs.ZFS.Property, str] = dataclasses.field(
            default_factory=dict
        )

    @dataclasses.dataclass(frozen=True)
    class Want:
        __test__ = False

        _: dataclasses.KW_ONLY
        expect: contextlib.AbstractContextManager[Any] = dataclasses.field(
            default_factory=contextlib.nullcontext
        )
        cmd: list[str] | None = dataclasses.field(default=None)

    _PARAMS = (
        pytest.param(
            ModuleParams(),
            Args(
                snapshot="test-origin@snapshot",
                dset="test-target",
            ),
            Want(
                cmd=[
                    "/sbin/zfs",
                    zfs.ZFS.Command.CLONE,
                    "test-origin@snapshot",
                    "test-target",
                ],
            ),
            id="target dataset does not exist",
        ),
        pytest.param(
            ModuleParams(
                run_command_return=(1, "", "dataset test-target exists"),
            ),
            Args(
                snapshot="test-origin@snapshot",
                dset="test-target",
            ),
            Want(
                expect=pytest.raises(zfs.CommandError),
                cmd=[
                    "/sbin/zfs",
                    zfs.ZFS.Command.CLONE,
                    "test-origin@snapshot",
                    "test-target",
                ],
            ),
            id="target dataset exists",
        ),
        pytest.param(
            ModuleParams(),
            Args(
                snapshot="test-origin@snapshot",
                dset="test-target",
                props={zfs.ZFS.Property.CAN_MOUNT: "on"},
            ),
            Want(
                cmd=[
                    "/sbin/zfs",
                    zfs.ZFS.Command.CLONE,
                    zfs.ZFS.CloneFlag.OPTION,
                    "canmount=on",
                    "test-origin@snapshot",
                    "test-target",
                ],
            ),
            id="pass one property",
        ),
        pytest.param(
            ModuleParams(),
            Args(
                snapshot="test-origin@snapshot",
                dset="test-target",
                props={
                    zfs.ZFS.Property.CAN_MOUNT: "on",
                    zfs.ZFS.Property.READ_ONLY: "off",
                },
            ),
            Want(
                cmd=[
                    "/sbin/zfs",
                    zfs.ZFS.Command.CLONE,
                    zfs.ZFS.CloneFlag.OPTION,
                    "canmount=on",
                    zfs.ZFS.CloneFlag.OPTION,
                    "readonly=off",
                    "test-origin@snapshot",
                    "test-target",
                ],
            ),
            id="pass multiple properties",
        ),
        pytest.param(
            ModuleParams(check_mode=True),
            Args(
                snapshot="test-origin@snapshot",
                dset="test-target",
            ),
            Want(),
            id="check mode: target dataset does not exist",
        ),
    )

    @pytest.mark.parametrize("module,args,want", _PARAMS, indirect=["module"])
    @staticmethod
    def test(module: FakeAnsibleModule, args: Args, want: Want) -> None:
        zfs_cli = zfs.ZFS(cast(runner.Runner, module))

        with want.expect:
            zfs_cli.clone(args.snapshot, args.dset, args.props)

        assert module.cmd == (None if want.cmd is None else [want.cmd])


class TestZFSCreate:
    @dataclasses.dataclass(frozen=True)
    class Args:
        __test__ = False

        _: dataclasses.KW_ONLY
        dset: str
        props: dict[zfs.ZFS.Property, str] = dataclasses.field(
            default_factory=dict
        )
        parent_props: dict[zfs.ZFS.Property, str] = dataclasses.field(
            default_factory=dict
        )

    @dataclasses.dataclass(frozen=True)
    class Want:
        __test__ = False

        _: dataclasses.KW_ONLY
        expect: contextlib.AbstractContextManager[Any] = dataclasses.field(
            default_factory=contextlib.nullcontext
        )
        cmd: list[list[str]] = dataclasses.field(default_factory=list)

    _PARAMS = (
        pytest.param(
            ModuleParams(),
            Args(
                dset="zroot/test-target",
            ),
            Want(
                cmd=[
                    [
                        "/sbin/zfs",
                        zfs.ZFS.Command.CREATE,
                        "zroot/test-target",
                    ]
                ],
            ),
            id="target dataset does not exist",
        ),
        pytest.param(
            ModuleParams(
                run_command_return=(1, "", "dataset zroot/test-target exists"),
            ),
            Args(
                dset="zroot/test-target",
            ),
            Want(
                expect=pytest.raises(zfs.CommandError),
                cmd=[
                    [
                        "/sbin/zfs",
                        zfs.ZFS.Command.CREATE,
                        "zroot/test-target",
                    ]
                ],
            ),
            id="target dataset exists",
        ),
        pytest.param(
            ModuleParams(),
            Args(
                dset="zroot/test-target",
                props={zfs.ZFS.Property.CAN_MOUNT: "off"},
            ),
            Want(
                cmd=[
                    [
                        "/sbin/zfs",
                        zfs.ZFS.Command.CREATE,
                        zfs.ZFS.CreateFlag.OPTION,
                        "canmount=off",
                        "zroot/test-target",
                    ]
                ],
            ),
            id="pass one property",
        ),
        pytest.param(
            ModuleParams(),
            Args(
                dset="zroot/test-target",
                props={
                    zfs.ZFS.Property.CAN_MOUNT: "off",
                    zfs.ZFS.Property.READ_ONLY: "on",
                },
            ),
            Want(
                cmd=[
                    [
                        "/sbin/zfs",
                        zfs.ZFS.Command.CREATE,
                        zfs.ZFS.CreateFlag.OPTION,
                        "canmount=off",
                        zfs.ZFS.CreateFlag.OPTION,
                        "readonly=on",
                        "zroot/test-target",
                    ]
                ],
            ),
            id="pass multiple properties",
        ),
    )

    @pytest.mark.parametrize("module,args,want", _PARAMS, indirect=["module"])
    @staticmethod
    def test(module: FakeAnsibleModule, args: Args, want: Want) -> None:
        zfs_cli = zfs.ZFS(cast(runner.Runner, module))

        with want.expect:
            zfs_cli.create(args.dset, args.props, args.parent_props)

        assert module.cmd == want.cmd


class TestZFSList:
    @dataclasses.dataclass(frozen=True)
    class Args:
        __test__ = False

        _: dataclasses.KW_ONLY
        dset: str
        fstype: zfs.ZFS.FSType

    @dataclasses.dataclass(frozen=True)
    class Want:
        __test__ = False

        _: dataclasses.KW_ONLY
        expect: contextlib.AbstractContextManager[Any] = dataclasses.field(
            default_factory=contextlib.nullcontext
        )
        cmd: list[str] = dataclasses.field(default_factory=list)
        out: list[str] = dataclasses.field(default_factory=list)

    _PARAMS = (
        pytest.param(
            ModuleParams(run_command_return=(0, "zroot/test-dset@one", "")),
            Args(
                dset="zroot/test-dset",
                fstype=zfs.ZFS.FSType.SNAPSHOT,
            ),
            Want(
                cmd=[
                    "/sbin/zfs",
                    "list",
                    "-H",
                    "-o",
                    "name",
                    "-t",
                    "snapshot",
                    "zroot/test-dset",
                ],
                out=[
                    "zroot/test-dset@one",
                ],
            ),
            id="dataset exists",
        ),
        pytest.param(
            ModuleParams(
                run_command_return=(
                    1,
                    "",
                    "cannot open 'zroot/test-dset': dataset does not exist",
                )
            ),
            Args(
                dset="zroot/test-dset",
                fstype=zfs.ZFS.FSType.SNAPSHOT,
            ),
            Want(
                expect=pytest.raises(zfs.DatasetNotExistError),
                cmd=[
                    "/sbin/zfs",
                    "list",
                    "-H",
                    "-o",
                    "name",
                    "-t",
                    "snapshot",
                    "zroot/test-dset",
                ],
            ),
            id="dataset does not exist",
        ),
        pytest.param(
            ModuleParams(
                run_command_return=(
                    1,
                    "",
                    "cannot open 'zroot/test-dset': permission denied",
                )
            ),
            Args(
                dset="zroot/test-dset",
                fstype=zfs.ZFS.FSType.SNAPSHOT,
            ),
            Want(
                expect=pytest.raises(zfs.CommandError),
                cmd=[
                    "/sbin/zfs",
                    "list",
                    "-H",
                    "-o",
                    "name",
                    "-t",
                    "snapshot",
                    "zroot/test-dset",
                ],
            ),
            id="command fails",
        ),
    )

    @pytest.mark.parametrize("module,args,want", _PARAMS, indirect=["module"])
    @staticmethod
    def test(module: FakeAnsibleModule, args: Args, want: Want) -> None:
        zfs_cli = zfs.ZFS(cast(runner.Runner, module))

        out = []
        with want.expect:
            out = zfs_cli.list(args.dset, args.fstype)

        assert module.cmd == [want.cmd]
        assert out == want.out


class TestZFSParseCreateProperties:
    @dataclasses.dataclass(frozen=True)
    class Want:
        __test__ = False

        _: dataclasses.KW_ONLY
        expect: contextlib.AbstractContextManager[Any] = dataclasses.field(
            default_factory=contextlib.nullcontext
        )
        props: dict[zfs.ZFS.Property, str] = dataclasses.field(
            default_factory=dict
        )

    _PARAMS = (
        pytest.param(
            {},
            Want(),
            id="empty",
        ),
        pytest.param(
            {"canmount": "noauto", "readonly": "on"},
            Want(
                props={
                    zfs.ZFS.Property.CAN_MOUNT: "noauto",
                    zfs.ZFS.Property.READ_ONLY: "on",
                },
            ),
            id="all set",
        ),
        pytest.param(
            {"canmount": None, "readonly": "on"},
            Want(
                props={zfs.ZFS.Property.READ_ONLY: "on"},
            ),
            id="skip none",
        ),
        pytest.param(
            {"canmount": None, "readonly": None},
            Want(),
            id="all none",
        ),
        pytest.param(
            {"mountpoint": "/mnt"},
            Want(expect=pytest.raises(zfs.PropertyNotAllowedError)),
            id="not allowed",
        ),
    )

    @pytest.mark.parametrize("props,want", _PARAMS)
    @staticmethod
    def test(props: dict[str, str | None], want: Want) -> None:
        got = {}
        with want.expect:
            got = zfs.ZFS.parse_create_properties(props)

        assert got == want.props
