# Copyright 2026 Samvel Khalatyan. All rights reserved.
#
# Use of this source code is governed by a BSD-style
# license that can be found in the LICENSE file.

"""Migrates users between different root dirs.

user_migrate module migrates requested users from the source to the target root
dir using pw(8), e.g. from the hosting system into a newly created jail. It also
migrates supplemental groups as needed.

The module expects a jail created from the FreeBSD base set and changed only by
this module. It does not repair users or groups changed by other means.
"""

from __future__ import annotations

import dataclasses
import enum
import os
import traceback
from functools import cached_property
from typing import Any, cast

from ansible.module_utils import basic
from ansible_collections.lab.general.plugins.module_utils import error, runner


class GroupAddError(error.LabError):
    """Failed to add a group."""

    def __init__(self, group: Group, stderr: str) -> None:
        """Initialize GroupAddError.

        Args:
            group: failed group.
            stderr: failed pw(8) standard error.
        """
        super().__init__(f"failed to add group {group.name}\n{stderr}")
        self.group = group


class GroupModError(error.LabError):
    """Failed to modify a group."""

    def __init__(self, group: Group, stderr: str) -> None:
        """Initialize GroupModError.

        Args:
            group: failed group.
            stderr: failed pw(8) standard error.
        """
        super().__init__(f"failed to modify group {group.name}\n{stderr}")
        self.group = group


class GroupShowError(error.LabError):
    """Failed to show a group."""

    def __init__(self, stderr: str) -> None:
        """Initialize GroupShowError.

        Args:
            stderr: failed pw(8) standard error.
        """
        super().__init__(f"failed to show group\n{stderr}")


class InvalidGroupError(error.LabError):
    """Group failed validation."""

    def __init__(self, g: Group, msg: str) -> None:
        """Initialize an invalid group error.

        Args:
            g: invalid group.
            msg: error message.
        """
        super().__init__(f"invalid group {g}: {msg}")
        self.group = g


class InvalidUserError(error.LabError):
    """User failed validation."""

    def __init__(self, u: User, msg: str) -> None:
        """Initialize an invalid user error.

        Args:
            u: invalid user.
            msg: error message.
        """
        super().__init__(f"invalid user {u}: {msg}")
        self.user = u


class UserNotFoundError(error.LabError):
    """Requested users are not found."""

    def __init__(self, *users: str) -> None:
        """Initialize UserNotFoundError.

        Args:
            users: a list of users that are not found.
        """
        super().__init__(f"users '{','.join(users)}' not found")
        self.users = list(users)


class UserAddError(error.LabError):
    """Failed to add a user."""

    def __init__(self, user: User, stderr: str) -> None:
        """Initialize UserAddError.

        Args:
            user: failed user.
            stderr: failed pw(8) standard error.
        """
        msg = f"failed to add user {user.name}"
        super().__init__(f"{msg}\n{stderr}")
        self.user = user


class UserModError(error.LabError):
    """Failed to modify a user."""

    def __init__(self, user: User, stderr: str) -> None:
        """Initialize UserModError.

        Args:
            user: failed user.
            stderr: failed pw(8) standard error.
        """
        super().__init__(f"failed to modify user {user.name}\n{stderr}")
        self.user = user


class UserShowError(error.LabError):
    """Failed to show a user."""

    def __init__(self, stderr: str) -> None:
        """Initialize UserShowError.

        Args:
            stderr: failed pw(8) standard error.
        """
        super().__init__(f"failed to show user\n{stderr}")


class PasswdRecordError(error.LabError):
    """Invalid passwd record."""

    def __init__(self, record: str) -> None:
        """Initialize PasswdRecordError.

        Args:
            record: invalid record.
        """
        super().__init__(f"invalid passwd record: {record}")
        self.record = record


class GroupRecordError(error.LabError):
    """Invalid group record."""

    def __init__(self, record: str) -> None:
        """Initialize GroupRecordError.

        Args:
            record: invalid record.
        """
        super().__init__(f"invalid group record: {record}")
        self.record = record


@dataclasses.dataclass(eq=True, frozen=True)
class User:
    """Describes a user from `getent passwd`."""

    name: str
    id: int
    gid: int
    gecos: str
    home: str
    shell: str

    class _PasswdIndex(enum.IntEnum):
        """Indices into the passwd(5) record.

        A passwd record is:

          % pw usershow root
          root:*:0:0::0:0:Charlie &:/root:/bin/tcsh

        Ref:
        https://github.com/freebsd/freebsd-src/blob/9145e8a2ebe57b260e8e929043ed2052188eddae/lib/libutil/pw_util.c#L400-L403
        """

        NAME = 0
        UID = 2
        GID = 3
        GECOS = 7
        HOME = 8
        SHELL = 9

    @classmethod
    def from_passwd(cls, record: str) -> User:
        """Create a User from a passwd(5) record."""
        tokens = record.split(sep=":")
        try:
            return cls(
                name=tokens[cls._PasswdIndex.NAME],
                id=int(tokens[cls._PasswdIndex.UID]),
                gid=int(tokens[cls._PasswdIndex.GID]),
                gecos=tokens[cls._PasswdIndex.GECOS],
                home=tokens[cls._PasswdIndex.HOME],
                shell=tokens[cls._PasswdIndex.SHELL],
            )
        except (IndexError, ValueError) as ex:
            raise PasswdRecordError(record) from ex


@dataclasses.dataclass(eq=True, frozen=True)
class Group:
    """Represents a group from `getent group`."""

    name: str
    id: int
    users: frozenset[str]

    class _GroupIndex(enum.IntEnum):
        """Indices into the group(5) record.

        A group record is:

          % pw groupshow wheel
          wheel:*:0:root,user

        Ref:
        https://github.com/freebsd/freebsd-src/blob/208d30a8f594e5683992a71dd01747179a1f923d/lib/libutil/gr_util.c#L448-L457
        """

        NAME = 0
        GID = 2
        USERS = 3

    @classmethod
    def from_group(cls, record: str) -> Group:
        """Create a Group from a group(5) record."""
        tokens = record.split(sep=":")
        try:
            return cls(
                name=tokens[cls._GroupIndex.NAME],
                id=int(tokens[cls._GroupIndex.GID]),
                users=frozenset(
                    u for u in tokens[cls._GroupIndex.USERS].split(",") if u
                ),
            )
        except (IndexError, ValueError) as ex:
            raise GroupRecordError(record) from ex


class PW:
    """Wraps selected pw(8) commands to manage users and groups."""

    _CMD = "/usr/sbin/pw"

    class Command(enum.StrEnum):
        """Lists selected commands from pw(8)."""

        # keep-sorted start by_regex="(\w+)"
        GROUP_ADD = "groupadd"
        GROUP_MODIFY = "groupmod"
        GROUP_SHOW = "groupshow"
        USER_ADD = "useradd"
        USER_MODIFY = "usermod"
        USER_SHOW = "usershow"
        # keep-sorted end

    class Flag(enum.StrEnum):
        """Lists selected pw(8) flags."""

        ROOTDIR = "-R"

    class UserFlag(enum.StrEnum):
        """Lists selected pw(8) flags used in useradd."""

        # keep-sorted start by_regex=(-\w)
        COMMENT = "-c"
        HOME_DIR = "-d"
        GROUP_ID = "-g"
        CREATE_USER_HOME = "-m"
        NAME = "-n"
        SHELL = "-s"
        USER_ID = "-u"
        # keep-sorted end

    class GroupFlag(enum.StrEnum):
        """Lists selected pw(8) flags used in groupadd and groupmod."""

        # keep-sorted start by_regex="(-\w)"
        GROUP_ID = "-g"
        ADD_MEMBERS = "-m"
        NAME = "-n"
        # keep-sorted end

    def __init__(
        self, cmd_runner: runner.Runner, *, rootdir: str | None = None
    ) -> None:
        """Initialize PW.

        Args:
            cmd_runner: runs the commands and reports whether Ansible runs in
                the check mode.
            rootdir: the rootdir for the pw(8).
        """
        self._runner = cmd_runner
        self._rootdir = rootdir
        self._changed = False
        self._diff: list[dict[str, Any]] = []

    @property
    def changed(self) -> bool:
        """Indicates whether the state has changed."""
        return self._changed

    @property
    def diff(self) -> list[dict[str, Any]]:
        """Returns a list of changes if the state mutates."""
        return self._diff

    @property
    def _command(self) -> list[str]:
        """Return the pw(8) command, with -R rootdir if set."""
        cmd = [PW._CMD]
        if self._rootdir is not None:
            cmd.extend([PW.Flag.ROOTDIR, self._rootdir])
        return cmd

    def useradd(self, user: User) -> None:
        """Add a user to the system, without supplemental groups.

        Args:
            user: user to add.

        Raises:
            UserAddError: when pw useradd fails.
        """
        self._useradd(user)

        self._changed = True
        self._diff.append(
            {
                "before_header": f"user: {user.name}",
                "before": dict(state="absent"),
                "after_header": f"user: {user.name}",
                "after": dict(state="present"),
            }
        )

    def _useradd(self, user: User) -> None:
        if self._runner.check_mode:
            return

        cmd = [
            *self._command,
            PW.Command.USER_ADD,
            # keep-sorted start group_start_regex=['^\s+PW\.UserFlag\.']
            PW.UserFlag.COMMENT,
            user.gecos,
            PW.UserFlag.CREATE_USER_HOME,
            PW.UserFlag.GROUP_ID,
            str(user.gid),
            PW.UserFlag.HOME_DIR,
            user.home,
            PW.UserFlag.NAME,
            user.name,
            PW.UserFlag.SHELL,
            user.shell,
            PW.UserFlag.USER_ID,
            str(user.id),
            # keep-sorted end
        ]

        rc, _, stderr = self._runner.run_command(cmd)
        if rc != os.EX_OK:
            raise UserAddError(user, stderr.strip())

    def usermod(self, user: User) -> None:
        """Modify a user.

        Args:
            user: user to modify.

        Raises:
            UserModError: when pw usermod fails.
        """
        self._usermod(user)

        self._changed = True
        self._diff.append(
            {
                "before_header": f"user: {user.name}",
                "before": dict(state="present"),
                "after_header": f"user: {user.name}",
                "after": dict(state="updated"),
            }
        )

    def _usermod(self, user: User) -> None:
        if self._runner.check_mode:
            return

        cmd = [
            *self._command,
            PW.Command.USER_MODIFY,
            # keep-sorted start group_start_regex=['^\s+PW\.UserFlag\.']
            PW.UserFlag.COMMENT,
            user.gecos,
            PW.UserFlag.CREATE_USER_HOME,
            PW.UserFlag.GROUP_ID,
            str(user.gid),
            PW.UserFlag.HOME_DIR,
            user.home,
            PW.UserFlag.NAME,
            user.name,
            PW.UserFlag.SHELL,
            user.shell,
            PW.UserFlag.USER_ID,
            str(user.id),
            # keep-sorted end
        ]

        rc, _, stderr = self._runner.run_command(cmd)
        if rc != os.EX_OK:
            raise UserModError(user, stderr.strip())

    def usershow_all(self) -> list[User]:
        """List all users registered with the system.

        Raises:
            UserShowError: when pw usershow fails.
            PasswdRecordError: failed to parse a passwd record.

        Returns:
            A list of users.
        """
        cmd = [*self._command, PW.Command.USER_SHOW, "-a"]

        rc, stdout, stderr = self._runner.run_command(cmd)
        if rc != os.EX_OK:
            raise UserShowError(stderr.strip())

        return list(User.from_passwd(line) for line in stdout.splitlines())

    def groupadd(self, group: Group) -> None:
        """Add a group.

        Args:
            group: a group to add.

        Raises:
            GroupAddError: when pw groupadd fails.
        """
        self._groupadd(group)

        self._changed = True
        self._diff.append(
            {
                "before_header": f"group: {group.name}",
                "before": dict(state="absent"),
                "after_header": f"group: {group.name}",
                "after": dict(state="present"),
            }
        )

    def _groupadd(self, group: Group) -> None:
        if self._runner.check_mode:
            return

        cmd = [
            *self._command,
            PW.Command.GROUP_ADD,
            # keep-sorted start group_start_regex=['^\s+PW\.GroupFlag\.']
            PW.GroupFlag.GROUP_ID,
            str(group.id),
            PW.GroupFlag.NAME,
            group.name,
            # keep-sorted end
        ]

        rc, _, stderr = self._runner.run_command(cmd)
        if rc != os.EX_OK:
            raise GroupAddError(group, stderr.strip())

    def groupmod(self, group: Group) -> None:
        """Modify a group and add its members, keeping the existing ones.

        A group without members keeps its member list unchanged.

        Args:
            group: a group to modify.

        Raises:
            GroupModError: when pw groupmod fails.
        """
        self._groupmod(group)

        self._changed = True
        self._diff.append(
            {
                "before_header": f"group: {group.name}",
                "before": dict(state="present"),
                "after_header": f"group: {group.name}",
                "after": dict(state="updated"),
            }
        )

    def _groupmod(self, group: Group) -> None:
        if self._runner.check_mode:
            return

        cmd = [
            *self._command,
            PW.Command.GROUP_MODIFY,
            # keep-sorted start group_start_regex=['^\s+PW\.GroupFlag\.']
            PW.GroupFlag.GROUP_ID,
            str(group.id),
            PW.GroupFlag.NAME,
            group.name,
            # keep-sorted end
        ]
        # -m adds members and keeps the existing ones, unlike -M. Omit it for
        # a group without members instead of passing an empty list.
        if group.users:
            cmd = [
                *cmd,
                PW.GroupFlag.ADD_MEMBERS,
                ",".join(group.users),
            ]

        rc, _, stderr = self._runner.run_command(cmd)
        if rc != os.EX_OK:
            raise GroupModError(group, stderr.strip())

    def groupshow_all(self) -> list[Group]:
        """List all registered groups.

        Raises:
            GroupShowError: when pw groupshow fails.
            GroupRecordError: failed to parse a group record.

        Returns:
            A list of groups.
        """
        cmd = [*self._command, PW.Command.GROUP_SHOW, "-a"]

        rc, stdout, stderr = self._runner.run_command(cmd)
        if rc != os.EX_OK:
            raise GroupShowError(stderr.strip())

        return list(Group.from_group(line) for line in stdout.splitlines())


@dataclasses.dataclass(frozen=True)
class AdminDB:
    """Collects registered users and groups."""

    users: list[User]
    groups: list[Group]

    def empty(self) -> bool:
        """Return whether the object is empty (a zero value)."""
        return not self.users and not self.groups

    @cached_property
    def groups_by_id(self) -> dict[int, Group]:
        """Groups indexed by GID."""
        return self._by_id(self.groups)

    @cached_property
    def groups_by_name(self) -> dict[str, Group]:
        """Groups indexed by name."""
        return self._by_name(self.groups)

    @cached_property
    def users_by_id(self) -> dict[int, User]:
        """Users indexed by UID."""
        return self._by_id(self.users)

    @cached_property
    def users_by_name(self) -> dict[str, User]:
        """Users indexed by name."""
        return self._by_name(self.users)

    @staticmethod
    def _by_name[T: User | Group](items: list[T] | list[T]) -> dict[str, T]:
        """Index items by name.

        Args:
            items: users or groups to index.

        Returns:
            A map from a name to its item.
        """
        return {v.name: v for v in items}

    @staticmethod
    def _by_id[T: User | Group](items: list[T]) -> dict[int, T]:
        """Index items by ID: UID for users, GID for groups.

        Args:
            items: users or groups to index.

        Returns:
            A map from an ID to its item.
        """
        return {v.id: v for v in items}


class UserMigrator:
    """Migrates users to the target root dir.

    It ensures that requested users exist at the root dir and does not remove
    the users from the source. The migration covers:

    - users and primary groups
    - supplemental groups

    It does not migrate non-requested members of supplemental groups.

    The migration first validates the target against the source and fails
    before any change if they conflict, see _validate(). Then it changes only
    what is missing or different, so a target that is up to date stays
    unchanged.
    """

    def __init__(self, cmd_runner: runner.Runner) -> None:
        """Initialize UserMigrator.

        Args:
            cmd_runner: runs the commands and reports whether Ansible runs in
                the check mode.
        """
        self._runner = cmd_runner
        self._changed = False
        self._diff: list[dict[str, Any]] = []

    @property
    def changed(self) -> bool:
        """Indicates whether anything migrated between the rootdirs."""
        return self._changed

    @property
    def diff(self) -> list[dict[str, Any]]:
        """Lists changes if any."""
        return self._diff

    def migrate(self, users: list[str], dest: str) -> None:
        """Migrate users to the target root dir.

        Args:
            users: names of the users to migrate.
            dest: target root dir.

        Raises:
            UserNotFoundError: some of the users are missing at the source.
            UserShowError, GroupShowError: failed to list users or groups.
            PasswdRecordError: failed to parse a passwd record.
            GroupRecordError: failed to parse a group record.
            InvalidGroupError, InvalidUserError: the target conflicts with
                the source.
            UserAddError, GroupAddError: failed to add a user or a group.
            UserModError, GroupModError: failed to modify a user or a group.
        """
        if not users:
            return

        srcdb, missing = self._filter(self._getent(), users)
        if missing:
            raise UserNotFoundError(*missing)

        dstdb = self._getent(dest)

        self._validate(srcdb, dstdb)

        self._migrate(srcdb, dstdb, dest)

    def _getent(self, rootdir: str | None = None) -> AdminDB:
        """Load all users and groups from optional rootdir.

        Args:
            rootdir: target root dir.

        Returns:
            AdminDB with loaded users and groups.
        """
        if rootdir is not None and not os.path.exists(rootdir):
            return AdminDB([], [])

        pw = PW(self._runner, rootdir=rootdir)

        users = pw.usershow_all()
        groups = pw.groupshow_all()

        return AdminDB(users=users, groups=groups)

    def _filter(
        self, db: AdminDB, users: list[str]
    ) -> tuple[AdminDB, list[str]]:
        """Select the requested users and their groups from db.

        The result keeps:

        - users whose name is in users.
        - groups that are the primary group of a kept user.
        - groups that list one of the users as a member.

        Args:
            db: user database to select from.
            users: names of the requested users.

        Returns:
            A database with the selected users and groups, and a sorted list
            of the requested users that db does not have.
        """
        if db.empty():
            return db, sorted(users)

        users_set = set(users)

        selected_users = [u for u in db.users if u.name in users_set]

        primary_group_ids = {u.gid for u in selected_users}

        def is_primary_group(g: Group) -> bool:
            return g.id in primary_group_ids

        def is_supplemental_group(g: Group) -> bool:
            return bool(g.users & users_set)

        selected_groups = [
            g
            for g in db.groups
            if is_primary_group(g) or is_supplemental_group(g)
        ]

        missing_users = users_set - {u.name for u in selected_users}

        return AdminDB(selected_users, selected_groups), sorted(missing_users)

    def _validate(self, srcdb: AdminDB, dstdb: AdminDB) -> None:
        """Check that the target does not conflict with the source.

        A target group conflicts with a source group if they have:

        - the same name and a different GID, or
        - the same GID and a different name.

        A target user conflicts with a source user if they have:

        - the same name and a different UID,
        - the same UID and a different name, or
        - the same name and a different primary GID.

        The migration does not change IDs, names, or primary groups of the
        existing entries, so it stops before any change instead.

        Args:
            srcdb: selected source users and groups.
            dstdb: all target users and groups.

        Raises:
            InvalidGroupError: a target group conflicts with a source group.
            InvalidUserError: a target user conflicts with a source user.
        """
        for dst in dstdb.groups:
            if (
                src := srcdb.groups_by_name.get(dst.name, None)
            ) is not None and dst.id != src.id:
                raise InvalidGroupError(
                    dst, f"does not match source group id {src.id}"
                )
            if (
                src := srcdb.groups_by_id.get(dst.id, None)
            ) is not None and dst.name != src.name:
                raise InvalidGroupError(
                    dst, f"does not match source group name {src.name}"
                )

        for dst in dstdb.users:
            if (src := srcdb.users_by_name.get(dst.name, None)) is not None:
                if dst.id != src.id:
                    raise InvalidUserError(
                        dst, f"does not match source user id {src.id}"
                    )
                if dst.gid != src.gid:
                    raise InvalidUserError(
                        dst, f"does not match source user gid {src.gid}"
                    )
            if (
                src := srcdb.users_by_id.get(dst.id, None)
            ) is not None and dst.name != src.name:
                raise InvalidUserError(
                    dst, f"does not match source user name {src.name}"
                )

    def _migrate(self, src: AdminDB, dst: AdminDB, rootdir: str) -> None:
        """Make users and groups at rootdir match the source.

        Each step changes only what is missing or different in dst. The steps
        run in order, so that the groups exist before the users, and the users
        exist before they join the supplemental groups.

        Args:
            src: selected source users and groups.
            dst: all target users and groups, validated against src.
            rootdir: target root dir.

        Raises:
            UserAddError, GroupAddError: failed to add a user or a group.
            UserModError, GroupModError: failed to modify a user or a group.
        """
        pw = PW(self._runner, rootdir=rootdir)

        self._add_missing_groups(pw, src, dst)
        self._add_missing_users(pw, src, dst)
        self._modify_existing_users(pw, src, dst)
        self._join_supplemental_groups(pw, src, dst)

        self._changed |= pw.changed
        self._diff.extend(pw.diff)

    def _add_missing_groups(self, pw: PW, src: AdminDB, dst: AdminDB) -> None:
        """Add the source groups that dst does not have, without members.

        Args:
            pw: pw command at the target root dir.
            src: selected source users and groups.
            dst: all target users and groups.

        Raises:
            GroupAddError: failed to add a group.
        """
        for group in (g for g in src.groups if g.id not in dst.groups_by_id):
            pw.groupadd(group)

    def _add_missing_users(self, pw: PW, src: AdminDB, dst: AdminDB) -> None:
        """Add the source users that dst does not have.

        Args:
            pw: pw command at the target root dir.
            src: selected source users and groups.
            dst: all target users and groups.

        Raises:
            UserAddError: failed to add a user.
        """
        for user in (u for u in src.users if u.id not in dst.users_by_id):
            pw.useradd(user)

    def _modify_existing_users(
        self, pw: PW, src: AdminDB, dst: AdminDB
    ) -> None:
        """Modify the users in dst that differ from the source.

        Validation guarantees the same name, UID, and primary GID, so a user
        differs only in the comment, home, or shell.

        Args:
            pw: pw command at the target root dir.
            src: selected source users and groups.
            dst: all target users and groups.

        Raises:
            UserModError: failed to modify a user.
        """
        # A user missing from dst defaults to itself and compares equal, so
        # only the existing users that differ are modified.
        for user in (u for u in src.users if u != dst.users_by_id.get(u.id, u)):
            pw.usermod(user)

    def _join_supplemental_groups(
        self, pw: PW, src: AdminDB, dst: AdminDB
    ) -> None:
        """Add the requested users to their supplemental groups in dst.

        A group gets only the requested users it lists at the source, and
        only if dst is missing some of them. A group added by this run is not in
        dst, so it gets all of them.

        Args:
            pw: pw command at the target root dir.
            src: selected source users and groups.
            dst: all target users and groups, before this run.

        Raises:
            GroupModError: failed to modify a group.
        """

        def clean_users(g: Group) -> Group:
            """Keep only the requested users among the group members."""
            return Group(
                g.name,
                g.id,
                frozenset(u for u in g.users if u in src.users_by_name),
            )

        for group in (
            g for g in src.groups if g.users & src.users_by_name.keys()
        ):
            srcgrp = clean_users(group)
            # Skip the group if dst already has all its requested users. The
            # dst group may have more members, which the migration keeps.
            if (dstgrp := dst.groups_by_id.get(group.id)) is not None and (
                srcgrp.users <= dstgrp.users
            ):
                continue
            pw.groupmod(srcgrp)


def run(module: basic.AnsibleModule) -> dict:
    """Migrate the requested users and their groups to the dest root dir.

    Args:
        module: Ansible module.

    Returns:
        The module result with migrated users, groups, changed flag, and diff.
    """
    users = module.params["name"]
    dest = module.params["dest"]

    um = UserMigrator(cast(runner.Runner, module))
    um.migrate(users, dest)

    return dict(
        changed=um.changed,
        diff=um.diff,
    )


def main() -> None:
    """Parse the arguments, run the migration, and report the result."""
    module = basic.AnsibleModule(
        argument_spec=dict(
            name=dict(type="list", elements="str", required=True),
            dest=dict(type="str", required=True),
        ),
        supports_check_mode=True,
    )

    try:
        res = run(module)
        module.exit_json(**res)
    except error.LabError as err:
        module.fail_json(msg=error.error_chain(err))
    except Exception:
        module.fail_json(msg=traceback.format_exc())


if __name__ == "__main__":
    main()
