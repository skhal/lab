# Copyright 2026 Samvel Khalatyan. All rights reserved.
#
# Use of this source code is governed by a BSD-style
# license that can be found in the LICENSE file.

from __future__ import annotations

from contextlib import AbstractContextManager, nullcontext
from dataclasses import KW_ONLY, dataclass, field
from typing import Any, Sequence, cast

import pytest
from ansible.module_utils.lab.zfs import ZFS, CommandError, DatasetNotExistError
from ansible_collections.lab.general.plugins.module_utils.runner import Runner


@dataclass(kw_only=True)
class FakeAnsibleModule:
    run_command_return: tuple[int, str, str]
    check_mode: bool
    cmd: list[Sequence[str]] | None = field(
        default=None, init=False, repr=False
    )

    def run_command(self, cmd: Sequence[str]) -> tuple[int, str, str]:
        if self.cmd is None:
            self.cmd = [cmd]
        else:
            self.cmd.append(cmd)
        return self.run_command_return


@dataclass(frozen=True)
class ModuleParams:
    __test__ = False

    _: KW_ONLY
    run_command_return: tuple[int, str, str] = field(default=(0, "", ""))
    check_mode: bool = field(default=False)


@pytest.fixture
def module(request) -> FakeAnsibleModule:
    test_case: ModuleParams = request.param
    return FakeAnsibleModule(
        run_command_return=test_case.run_command_return,
        check_mode=test_case.check_mode,
    )


class TestZFS_Get:
    @dataclass(frozen=True)
    class Args:
        __test__ = False

        _: KW_ONLY
        name: str
        props: list[ZFS.Property]

    @dataclass(frozen=True)
    class Want:
        __test__ = False

        _: KW_ONLY
        expect: AbstractContextManager[Any] = field(default_factory=nullcontext)
        cmd: list[str] = field(default_factory=list)
        props: list[str] = field(default_factory=list)

    _PARAMS = (
        pytest.param(
            ModuleParams(run_command_return=(0, "zroot/test-dset-name", "")),
            Args(
                name="zroot/test-dset",
                props=[ZFS.Property.NAME],
            ),
            Want(
                cmd=[
                    "/sbin/zfs",
                    ZFS.Command.GET,
                    ZFS.GetFlag.NO_HEADER,
                    ZFS.GetFlag.PARSABLE_VALUE,
                    ZFS.GetFlag.COLUMN,
                    "value",
                    ZFS.Property.NAME,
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
                props=[ZFS.Property.NAME],
            ),
            Want(
                cmd=[
                    "/sbin/zfs",
                    ZFS.Command.GET,
                    ZFS.GetFlag.NO_HEADER,
                    ZFS.GetFlag.PARSABLE_VALUE,
                    ZFS.GetFlag.COLUMN,
                    "value",
                    ZFS.Property.NAME,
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
                props=[ZFS.Property.NAME],
            ),
            Want(
                expect=pytest.raises(DatasetNotExistError),
                cmd=[
                    "/sbin/zfs",
                    ZFS.Command.GET,
                    ZFS.GetFlag.NO_HEADER,
                    ZFS.GetFlag.PARSABLE_VALUE,
                    ZFS.GetFlag.COLUMN,
                    "value",
                    ZFS.Property.NAME,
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
                props=[ZFS.Property.NAME],
            ),
            Want(
                expect=pytest.raises(CommandError),
                cmd=[
                    "/sbin/zfs",
                    ZFS.Command.GET,
                    ZFS.GetFlag.NO_HEADER,
                    ZFS.GetFlag.PARSABLE_VALUE,
                    ZFS.GetFlag.COLUMN,
                    "value",
                    ZFS.Property.NAME,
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
                props=[ZFS.Property.NAME],
            ),
            Want(
                expect=pytest.raises(DatasetNotExistError),
                cmd=[
                    "/sbin/zfs",
                    ZFS.Command.GET,
                    ZFS.GetFlag.NO_HEADER,
                    ZFS.GetFlag.PARSABLE_VALUE,
                    ZFS.GetFlag.COLUMN,
                    "value",
                    ZFS.Property.NAME,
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
                props=[ZFS.Property.NAME, ZFS.Property.MOUNTPOINT],
            ),
            Want(
                cmd=[
                    "/sbin/zfs",
                    ZFS.Command.GET,
                    ZFS.GetFlag.NO_HEADER,
                    ZFS.GetFlag.PARSABLE_VALUE,
                    ZFS.GetFlag.COLUMN,
                    "value",
                    ",".join((ZFS.Property.NAME, ZFS.Property.MOUNTPOINT)),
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
                props=[ZFS.Property.NAME, ZFS.Property.MOUNTPOINT],
            ),
            Want(
                cmd=[
                    "/sbin/zfs",
                    ZFS.Command.GET,
                    ZFS.GetFlag.NO_HEADER,
                    ZFS.GetFlag.PARSABLE_VALUE,
                    ZFS.GetFlag.COLUMN,
                    "value",
                    ",".join((ZFS.Property.NAME, ZFS.Property.MOUNTPOINT)),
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
        zfs = ZFS(cast(Runner, module))

        props = []
        with want.expect:
            props = zfs.get(args.name, *args.props)

        assert module.cmd == [want.cmd]
        assert props == want.props


class TestZFS_Clone:
    @dataclass(frozen=True)
    class Args:
        __test__ = False

        _: KW_ONLY
        snapshot: str
        dset: str
        props: dict[ZFS.Property, str] = field(default_factory=dict)

    @dataclass(frozen=True)
    class Want:
        __test__ = False

        _: KW_ONLY
        expect: AbstractContextManager[Any] = field(default_factory=nullcontext)
        cmd: list[str] | None = field(default=None)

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
                    ZFS.Command.CLONE,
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
                expect=pytest.raises(CommandError),
                cmd=[
                    "/sbin/zfs",
                    ZFS.Command.CLONE,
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
                props={ZFS.Property.CAN_MOUNT: "on"},
            ),
            Want(
                cmd=[
                    "/sbin/zfs",
                    ZFS.Command.CLONE,
                    ZFS.CloneFlag.OPTION,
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
                    ZFS.Property.CAN_MOUNT: "on",
                    ZFS.Property.READ_ONLY: "off",
                },
            ),
            Want(
                cmd=[
                    "/sbin/zfs",
                    ZFS.Command.CLONE,
                    ZFS.CloneFlag.OPTION,
                    "canmount=on",
                    ZFS.CloneFlag.OPTION,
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
        zfs = ZFS(cast(Runner, module))

        with want.expect:
            zfs.clone(args.snapshot, args.dset, args.props)

        assert module.cmd == (None if want.cmd is None else [want.cmd])


class TestZFS_Create:
    @dataclass(frozen=True)
    class Args:
        __test__ = False

        _: KW_ONLY
        dset: str
        props: dict[ZFS.Property, str] = field(default_factory=dict)
        parent_props: dict[ZFS.Property, str] = field(default_factory=dict)

    @dataclass(frozen=True)
    class Want:
        __test__ = False

        _: KW_ONLY
        expect: AbstractContextManager[Any] = field(default_factory=nullcontext)
        cmd: list[list[str]] = field(default_factory=list)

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
                        ZFS.Command.CREATE,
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
                expect=pytest.raises(CommandError),
                cmd=[
                    [
                        "/sbin/zfs",
                        ZFS.Command.CREATE,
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
                props={ZFS.Property.CAN_MOUNT: "off"},
            ),
            Want(
                cmd=[
                    [
                        "/sbin/zfs",
                        ZFS.Command.CREATE,
                        ZFS.CreateFlag.OPTION,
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
                    ZFS.Property.CAN_MOUNT: "off",
                    ZFS.Property.READ_ONLY: "on",
                },
            ),
            Want(
                cmd=[
                    [
                        "/sbin/zfs",
                        ZFS.Command.CREATE,
                        ZFS.CreateFlag.OPTION,
                        "canmount=off",
                        ZFS.CreateFlag.OPTION,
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
        zfs = ZFS(cast(Runner, module))

        with want.expect:
            zfs.create(args.dset, args.props, args.parent_props)

        assert module.cmd == want.cmd


class TestZFS_List:
    @dataclass(frozen=True)
    class Args:
        __test__ = False

        _: KW_ONLY
        dset: str
        fstype: ZFS.FSType

    @dataclass(frozen=True)
    class Want:
        __test__ = False

        _: KW_ONLY
        expect: AbstractContextManager[Any] = field(default_factory=nullcontext)
        cmd: list[str] = field(default_factory=list)
        out: list[str] = field(default_factory=list)

    _PARAMS = (
        pytest.param(
            ModuleParams(run_command_return=(0, "zroot/test-dset@one", "")),
            Args(
                dset="zroot/test-dset",
                fstype=ZFS.FSType.SNAPSHOT,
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
                fstype=ZFS.FSType.SNAPSHOT,
            ),
            Want(
                expect=pytest.raises(DatasetNotExistError),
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
                fstype=ZFS.FSType.SNAPSHOT,
            ),
            Want(
                expect=pytest.raises(CommandError),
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
        zfs = ZFS(cast(Runner, module))

        out = []
        with want.expect:
            out = zfs.list(args.dset, args.fstype)

        assert module.cmd == [want.cmd]
        assert out == want.out
