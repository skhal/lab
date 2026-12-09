# Copyright 2026 Samvel Khalatyan. All rights reserved.
#
# Use of this source code is governed by a BSD-style
# license that can be found in the LICENSE file.

"""Migrates users between different root dirs.

user_migrate module migrates requested users from the source to the target root
dir using pw(8), e.g. from the hosting system into a newly created jail. It also
migrates supplemental groups as needed.
"""

from __future__ import annotations

import dataclasses
import enum
import os
import traceback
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

    def __init__(
        self, user: User, supplemental_groups: list[int], stderr: str
    ) -> None:
        """Initialize UserAddError.

        Args:
            user: failed user.
            supplemental_groups: optional list of supplemental group ids.
            stderr: failed pw(8) standard error.
        """
        msg = f"failed to add user {user.name}"
        if supplemental_groups:
            groups = ",".join(str(gid) for gid in supplemental_groups)
            msg += f" with supplemental groups {groups}"
        super().__init__(f"{msg}\n{stderr}")
        self.user = user
        self.supplemental_groups = supplemental_groups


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
    uid: int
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
                uid=int(tokens[cls._PasswdIndex.UID]),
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
    gid: int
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
                gid=int(tokens[cls._GroupIndex.GID]),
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
        GROUP_LIST = "-G"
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

    def useradd(self, user: User, supplemental_groups: set[int]) -> None:
        """Add a user along with supplemental groups to the system.

        Args:
            user: user to add.
            supplemental_groups: a collection of groups to add user to. The
                groups must exist and should not include the user's primary
                group.

        Raises:
            UserAddError: when pw useradd fails.
        """
        self._useradd(user, supplemental_groups)

        self._changed = True
        self._diff.append(
            {
                "before_header": f"user: {user.name}",
                "before": dict(state="absent"),
                "after_header": f"user: {user.name}",
                "after": dict(state="present"),
            }
        )

    def _useradd(self, user: User, supplemental_groups: set[int]) -> None:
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
            str(user.uid),
            # keep-sorted end
        ]
        if supplemental_groups:
            cmd.extend(
                [
                    PW.UserFlag.GROUP_LIST,
                    ",".join(str(gid) for gid in supplemental_groups),
                ]
            )

        rc, _, stderr = self._runner.run_command(cmd)
        if rc != os.EX_OK:
            raise UserAddError(
                user, sorted(supplemental_groups), stderr.strip()
            )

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
            str(user.uid),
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
            str(group.gid),
            PW.GroupFlag.NAME,
            group.name,
            # keep-sorted end
        ]

        rc, _, stderr = self._runner.run_command(cmd)
        if rc != os.EX_OK:
            raise GroupAddError(group, stderr.strip())

    def groupmod(self, group: Group) -> None:
        """Modify a group.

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
            # want to preserve existing group members
            PW.GroupFlag.ADD_MEMBERS,
            ",".join(group.users),
            PW.GroupFlag.GROUP_ID,
            str(group.gid),
            PW.GroupFlag.NAME,
            group.name,
            # keep-sorted end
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


class UserMigrator:
    """Migrates users to the target root dir.

    It ensures that requested users exist at the root dir and does not remove
    the users from the source. The migration covers:

    - users and primary groups
    - supplementary groups

    It does not recursively migrate non-requested members of supplementary
    groups.
    """

    def __init__(self, cmd_runner: runner.Runner) -> None:
        """Initialize UserMigrator.

        Args:
            cmd_runner: runs the commands and reports whether Ansible runs in
                the check mode.
        """
        self._runner = cmd_runner
        self._migrated_users = []
        self._migrated_groups = []
        self._changed = False
        self._diff: list[dict[str, Any]] = []

    @property
    def migrated_users(self) -> list[str]:
        """Returns a list of migrated users."""
        return self._migrated_users

    @property
    def migrated_groups(self) -> list[str]:
        """Returns a list of migrated groups."""
        return self._migrated_groups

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

        Raises:
            UserNotFoundError: some of the users are missing at the source.
            UserShowError, GroupShowError: failed to list users or groups.
            PasswdRecordError: failed to parse a passwd record.
            GroupRecordError: failed to parse a group record.
            UserAddError, GroupAddError: failed to add a user or a group.
            UserModError, GroupModError: failed to modify a user or a group.
        """
        if not users:
            return

        srcdb, missing_users = self._filter(self._getent(), users)
        if missing_users:
            raise UserNotFoundError(*missing_users)

        dstdb = self._getent(dest)

        adddb, moddb = self._diff_db(srcdb, dstdb)

        self._migrate(adddb, moddb, dest)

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

        requested_users = set(users)

        filtered_users = [u for u in db.users if u.name in requested_users]

        filtered_user_gids = {u.gid for u in filtered_users}

        def requested_group(g: Group) -> bool:
            return g.gid in filtered_user_gids or bool(
                g.users & requested_users
            )

        filtered_groups = [g for g in db.groups if requested_group(g)]

        missing_users = requested_users - {u.name for u in filtered_users}

        return AdminDB(filtered_users, filtered_groups), sorted(missing_users)

    def _diff_db(self, src: AdminDB, dst: AdminDB) -> tuple[AdminDB, AdminDB]:
        """Find the users and groups to add to or modify in dst to match src.

        Args:
            src: source database.
            dst: destination database.

        Returns:
            A database of entries to add to dst and a database of entries to
            modify in dst, see _split_diff().
        """
        add_users, mod_users = self._split_diff(src.users, dst.users)
        add_groups, mod_groups = self._split_diff(src.groups, dst.groups)

        add_db = AdminDB(add_users, add_groups)
        mod_db = AdminDB(mod_users, mod_groups)

        return add_db, mod_db

    def _split_diff[T: User | Group](
        self, src: list[T], dst: list[T]
    ) -> tuple[list[T], list[T]]:
        """Split the entries of src missing from dst into add and modify.

        An entry is missing from dst if dst has no entry with the same
        fields. A missing entry is to add if dst has no entry with its name,
        and to modify otherwise.

        Args:
            src: source entries.
            dst: destination entries.

        Returns:
            A list of entries to add and a list of entries to modify, both
            in src order.
        """
        dst_set = set(dst)
        dst_names = {v.name for v in dst}

        missing = [v for v in src if v not in dst_set]

        add = [v for v in missing if v.name not in dst_names]
        mod = [v for v in missing if v.name in dst_names]

        return add, mod

    def _migrate(self, add_db: AdminDB, mod_db: AdminDB, rootdir: str) -> None:
        """Add and modify users and groups at rootdir.

        Add users and groups from add_db at rootdir. Modify users and groups
        from mod_db at rootdir.

        Args:
            add_db: users and groups to add.
            mod_db: users and groups to modify.
            rootdir: target root dir.
        """
        self._add(add_db, rootdir)
        self._modify(mod_db, rootdir)

    def _add(self, db: AdminDB, rootdir: str) -> None:
        """Add users and groups from db at rootdir.

        Add the groups first, so that the users can join them, and record
        the changes.

        Args:
            db: users and groups to add.
            rootdir: target root dir.

        Raises:
            UserAddError, GroupAddError: failed to add a user or a group.
        """
        if db.empty():
            return

        pw = PW(self._runner, rootdir=rootdir)

        user_groups = self._add_groups(pw, db.groups)
        self._add_users(pw, db.users, user_groups)

        self._changed |= pw.changed
        self._diff.extend(pw.diff)

    def _add_groups(self, pw: PW, groups: list[Group]) -> dict[str, set[int]]:
        """Add groups with pw and map their members to the group IDs.

        Args:
            pw: pw command at the target root dir.
            groups: groups to add.

        Returns:
            A map from a user name to the IDs of the added groups that list
            the user as a member, including the user's primary group.

        Raises:
            GroupAddError: failed to add a group.
        """
        user_groups = {}  # includes primary groups
        for g in groups:
            for u in g.users:
                user_groups.setdefault(u, set()).add(g.gid)
            pw.groupadd(g)

        self._migrated_groups.extend(g.name for g in groups)

        return user_groups

    def _add_users(
        self, pw: PW, users: list[User], user_groups: dict[str, set[int]]
    ) -> None:
        """Add users with pw and their supplemental groups.

        A user joins every group from user_groups, except the primary
        group.

        Args:
            pw: pw command at the target root dir.
            users: users to add.
            user_groups: map from a user name to group IDs to join.

        Raises:
            UserAddError: failed to add a user.
        """
        for u in users:
            supplemental_groups = user_groups.get(u.name, set())
            if u.gid in supplemental_groups:
                supplemental_groups.remove(u.gid)

            pw.useradd(u, supplemental_groups)

        self._migrated_users.extend(u.name for u in users)

    def _modify(self, db: AdminDB, rootdir: str) -> None:
        """Modify users and groups from db at rootdir.

        Modify the groups first, then the users, and record the changes.

        Args:
            db: users and groups to modify.
            rootdir: target root dir.

        Raises:
            UserModError, GroupModError: failed to modify a user or a group.
        """
        if db.empty():
            return

        pw = PW(self._runner, rootdir=rootdir)

        self._modify_groups(pw, db.groups)
        self._modify_users(pw, db.users)

        self._changed |= pw.changed
        self._diff.extend(pw.diff)

    def _modify_groups(self, pw: PW, groups: list[Group]) -> None:
        """Modify groups with pw.

        Args:
            pw: pw command at the target root dir.
            groups: groups to modify.

        Raises:
            GroupModError: failed to modify a group.
        """
        for g in groups:
            pw.groupmod(g)

        self._migrated_groups.extend(g.name for g in groups)

    def _modify_users(self, pw: PW, users: list[User]) -> None:
        """Modify users with pw.

        Args:
            pw: pw command at the target root dir.
            users: users to modify.

        Raises:
            UserModError: failed to modify a user.
        """
        for u in users:
            pw.usermod(u)

        self._migrated_users.extend(u.name for u in users)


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
        users=um.migrated_users,
        groups=um.migrated_groups,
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
