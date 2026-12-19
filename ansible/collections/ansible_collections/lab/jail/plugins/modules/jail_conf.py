# Copyright 2026 Samvel Khalatyan. All rights reserved.
#
# Use of this source code is governed by a BSD-style
# license that can be found in the LICENSE file.

"""Updates boolean flags, integer params, dependencies, and mounts of a jail(8).

jail_conf manages flags, such as allow.mount, integer params, such as
children.max, dependencies, and nullfs mounts in /etc/jail.conf.d/<name>.conf:

- normalize every statement of a managed flag to a canonical one, e.g.
  "allow.mount;" or "allow.nomount;".
- normalize every statement of a managed param to a canonical one when its
  value changes, e.g. 'children.max = "1";'.
- normalize depend statements when missing dependencies are added:
  'depend = "a";' and 'depend += "b";'
- normalize mount statements when missing mounts are added, with the
  destination relative to the jail path: 'mount = "/a $path/b nullfs ro 0 0";'
- validate the updated configuration with jail(8) before replacing the file.
- restart the jail if any of the flags or params change and the jail is
  running: stop the jail with the old config and start the jail with the new
  config.
- mount the missing mounts in the running jail with mount(8), unless the
  restart mounts them from the new config.
- fail on a mount conflict in the config or in the running jail before any
  change.
"""

from __future__ import annotations

import contextlib
import dataclasses
import enum
import functools
import os
import pathlib
import re
import tempfile
import traceback
import typing
from collections import abc

from ansible.module_utils import basic
from ansible_collections.lab.general.plugins.module_utils import error, runner


class Flag(enum.StrEnum):
    """Enumerates supported jail(8) flags."""

    # keep-sorted start
    ALLOW_CHFLAGS = "allow.chflags"
    ALLOW_MLOCK = "allow.mlock"
    ALLOW_MOUNT = "allow.mount"
    ALLOW_MOUNT_DEVFS = "allow.mount.devfs"
    ALLOW_MOUNT_LINPROCFS = "allow.mount.linprocfs"
    ALLOW_MOUNT_NULLFS = "allow.mount.nullfs"
    ALLOW_MOUNT_PROCFS = "allow.mount.procfs"
    ALLOW_MOUNT_TMPFS = "allow.mount.tmpfs"
    ALLOW_MOUNT_ZFS = "allow.mount.zfs"
    # keep-sorted end
    _TEST = "test.flag"  # do not use in production


@dataclasses.dataclass(frozen=True)
class Mount:
    """Specification for a jail mount parameter in fstab(5) format.

    In general, an fstab record has the following format:

        <src> <dest> <fstype> <opts> <dump> <passno>

    Mount treats fstab records relative to the jail root. In memory, Mount
    objects keep source and destination paths absolute, but use
    `$path/<rel_dest>` when they generate an fstab record, where `rel_dest` is
    the destination path relative to the jail root.
    """

    class FSType(enum.StrEnum):
        """Selected fs types from mount(8)."""

        NULLFS = enum.auto()

    class Option(enum.StrEnum):
        """Enumerates mount options except MOUNTPROG (see mount(8))."""

        # keep-sorted start
        ACCESS_CONTROL_LISTS = "acls"
        ASYNC = enum.auto()
        ATIME = enum.auto()
        AUTO_MOUNTED = "automounted"
        AUTO_RO = "autoro"
        CURRENT = enum.auto()
        EMPTY_DIR = "emptydir"
        FORCE = enum.auto()
        FSTAB = enum.auto()
        LATE = enum.auto()
        # missing MOUNTPROG
        MULTI_LABEL = "multilabel"
        NFS_V4_ACLS = "nfsv4acls"
        NO_ASYNC = "noasync"
        NO_ATIME = "noatime"
        NO_AUTO = "noauto"
        NO_CLUTTER = "noclutter"
        NO_CLUTTER_RW = "noclutterrw"
        NO_COVER = "nocover"
        NO_EXEC = "noexec"
        NO_SUID = "nosuid"
        NO_SYMLINK_FOLLOW = "nosymfollow"
        READ_ONLY = "ro"
        READ_WRITE = "rw"
        SNAPSHOT = enum.auto()
        SUID_DIR = "suiddir"
        SYNC = enum.auto()
        UNION = enum.auto()
        UNTRUSTED = enum.auto()
        UPDATE = enum.auto()
        # keep-sorted end

    src: pathlib.Path  # absolute
    dest: pathlib.Path  # absolute
    _: dataclasses.KW_ONLY
    fstype: FSType = FSType.NULLFS
    opts: frozenset[Option] = dataclasses.field(default_factory=frozenset)
    dump: int = dataclasses.field(compare=False, default=0)
    passno: int = dataclasses.field(compare=False, default=0)

    jail_root: pathlib.Path = dataclasses.field(compare=False)

    @classmethod
    def from_module_param(
        cls, param: dict[str, str], jail_root: pathlib.Path
    ) -> Mount:
        """Make Mount from the module's mount param.

        The source and destination paths must be existing directories with
        destination being relative to the jail root.

        It defaults to `nullfs` fstype, and 0 for dump and passno.

        Args:
            param: module's mount param.
            jail_root: jail root.

        Returns:
            A mount point.

        Raises:
            LabError: invalid source, destination, or mode.
        """
        src = param.get("src")
        if src is None:
            raise error.LabError("missing src field")

        if not pathlib.Path(src).is_absolute():
            raise error.LabError(f"source {src} is not an absolute path")

        if not os.path.isdir(src):
            raise error.LabError(
                f"source {src} does not exist or is not a folder"
            )

        rel_dest = param.get("dest")
        if rel_dest is None:
            raise error.LabError("missing dest field")

        if pathlib.Path(rel_dest).is_absolute():
            raise error.LabError(
                f"destination {rel_dest} must be a relative path"
            )

        if ".." in pathlib.Path(rel_dest).parts:
            raise error.LabError(f"destination {rel_dest} has '..'")

        dest = jail_root / rel_dest
        if not os.path.isdir(dest):
            raise error.LabError(
                f"destination {dest} does not exist or is not a folder;"
                f" jail: {jail_root} rel: {rel_dest}"
            )

        mode = param.get("mode")
        if mode is None:
            raise error.LabError("missing mode field")

        try:
            opt = cls.Option(mode)
        except ValueError as err:
            raise error.LabError(f"unsupported option {mode}") from err

        return cls(
            src=pathlib.Path(src),
            dest=dest,
            opts=frozenset((opt,)),
            jail_root=jail_root,
        )

    @classmethod
    def from_fstab(cls, line: str, jail_root: pathlib.Path) -> Mount:
        """Make Mount from the `mount -p` line.

        `mount -p` prints a line in fstab(5) format.

        The source and destination must be absolute paths pointing at existing
        directories. The destination must point at a directory under
        `jail_root`.

        Args:
            line: output line from `mount -p`.
            jail_root: jail root.

        Returns:
            A mount point.

        Raises:
            LabError: the line fails to parse, or the source or destination is
              invalid.
        """
        try:
            src, dest, fstype, mode, dump, passno = line.split()
        except ValueError as err:
            raise error.LabError(f"invalid line: {line}") from err

        if not pathlib.Path(src).is_absolute():
            raise error.LabError(f"source {src} is not an absolute path")

        if not os.path.isdir(src):
            raise error.LabError(
                f"source {src} does not exist or is not a folder"
            )

        if not os.path.isdir(dest):
            raise error.LabError(
                f"destination {dest} does not exist or is not a folder"
            )

        if not pathlib.Path(dest).is_relative_to(jail_root):
            raise error.LabError(
                f"destination {dest} is not relative to the jail root "
                f"{jail_root}"
            )

        try:
            return cls(
                src=pathlib.Path(src),
                dest=pathlib.Path(dest),
                fstype=cls.FSType(fstype),
                opts=frozenset(cls.Option(m) for m in mode.split(",")),
                dump=int(dump),
                passno=int(passno),
                jail_root=jail_root,
            )
        except ValueError as err:
            raise error.LabError(f"invalid line: {line}") from err

    @classmethod
    def from_jail_param_mount(cls, line: str, jail_root: pathlib.Path) -> Mount:
        """Make Mount from the jail `mount` param.

        Jail `mount` param uses fstab(5) format with destination possibly set
        as `$path/<rel_dest>`, where `$path` is the jail root. This method
        expands `$path` if present.

        Args:
            line: jail `mount` param.
            jail_root: jail root.

        Returns:
            A mount point.

        Raises:
            LabError: the line fails to parse, or the source or destination is
              invalid.
        """
        try:
            src, dest, fstype, mode, dump, passno = line.split()
        except ValueError as err:
            raise error.LabError(f"invalid line: {line}") from err

        if not pathlib.Path(src).is_absolute():
            raise error.LabError(f"source {src} is not an absolute path")

        if not os.path.isdir(src):
            raise error.LabError(
                f"source {src} does not exist or is not a folder: {line}"
            )

        if ".." in pathlib.Path(dest).parts:
            raise error.LabError(f"destination {dest} has '..'")

        if (d := dest.removeprefix("$path/")) != dest:
            abs_dest = jail_root / d
        else:
            abs_dest = pathlib.Path(dest)

        if not abs_dest.is_relative_to(jail_root):
            raise error.LabError(
                f"destination {abs_dest} is not relative to the jail root "
                f"{jail_root}"
            )

        if not os.path.isdir(abs_dest):
            raise error.LabError(
                f"destination {abs_dest} does not exist or is not a folder:"
                f" {line}"
            )

        try:
            return cls(
                src=pathlib.Path(src),
                dest=abs_dest,
                fstype=cls.FSType(fstype),
                opts=frozenset(cls.Option(m) for m in mode.split(",")),
                dump=int(dump),
                passno=int(passno),
                jail_root=jail_root,
            )
        except ValueError as err:
            raise error.LabError(f"invalid line: {line}") from err

    def jail_param_mount(self) -> str:
        """Generate a value for the jail's mount parameter in fstab format.

        Write destination as a relative path to the jail root,
        `$path/<rel_dest>`.

        Returns:
            An fstab record for the jail configuration.
        """
        return " ".join(
            (
                str(self.src),
                f"$path/{self.dest.relative_to(self.jail_root)}",
                self.fstype,
                ",".join(sorted(self.opts)),
                str(self.dump),
                str(self.passno),
            )
        )

    def fstab(self) -> str:
        """Generate an fstab record with the absolute destination path.

        Returns:
            An fstab record.
        """
        return " ".join(
            (
                str(self.src),
                str(self.dest),
                self.fstype,
                ",".join(sorted(self.opts)),
                str(self.dump),
                str(self.passno),
            )
        )


def _negate(name: str) -> str:
    """Negate the last component of the name of a boolean parameter.

    jail(8) negates a boolean parameter with the `no` prefix on the last
    component of the name, e.g. "allow.nomount" for "allow.mount".

    Args:
        name: boolean parameter name.

    Returns:
        A name with the negated last component.
    """
    prefix, dot, last = name.rpartition(".")
    return f"{prefix}{dot}no{last}"


_NAME_TO_FLAG = {f.value: f for f in Flag} | {_negate(f): f for f in Flag}

_PARAM_TO_FLAG = {f.replace(".", "_"): f for f in Flag if f is not Flag._TEST}

# A parameter statement: the name, an optional value, and the ";" terminator.
_PARAM_RE = re.compile(r"\s*(?P<name>[\w.]+)\s*(?:=[^;]*)?;")


class Param(enum.StrEnum):
    """Enumerates supported integer jail(8) params."""

    # keep-sorted start
    CHILDREN_MAX = "children.max"
    ENFORCE_STATFS = enum.auto()
    # keep-sorted end


_MODULE_ARG_TO_PARAM = {p.replace(".", "_"): p for p in Param}


# A param statement: the name of a supported param, = with one optionally quoted
# value, followed by the ; terminator.
_PARAM_VALUE_RE = re.compile(
    r"\s*(?P<name>(?:" + "|".join(re.escape(p) for p in Param) + "))"
    r"\s*="
    r'\s*(?P<quote>["\']?)(?P<value>[^"\']+)(?P=quote)'
    r"\s*;"
)

# A depend statement: = or += with one optionally quoted value, followed by the
# ; terminator. The value can be a comma-separated list for =.
_DEPEND_RE = re.compile(
    r"\s*depend"
    r"\s*(?P<add>\+?)="
    r'\s*(?P<quote>["\']?)(?P<value>[^"\']*)(?P=quote)'
    r"\s*;"
)

_MOUNT_RE = re.compile(
    r"\s*mount"
    r"\s*(?P<add>\+?)="
    r'\s*(?P<quote>["\'])(?P<value>[^"\']+)(?P=quote)'
    r"\s*;"
)

# A restrictive jail name to accept only word characters and hyphens, no dots
# allowed.
_JAIL_NAME_RE = re.compile(r"[\w-]+")


def _flags_from_params(params: dict[str, bool | None]) -> dict[Flag, bool]:
    """Convert the module's flag params to a flag map.

    Ansible sets the options missing in the task to None. Such flags are not
    managed and are left out of the map.

    Args:
        params: map of param name to desired value.

    Returns:
        A map of flag to desired value.

    Raises:
        LabError: unsupported flag param.
    """
    flags = {}
    for param, enabled in params.items():
        if enabled is None:
            continue
        flag = _PARAM_TO_FLAG.get(param)
        if flag is None:
            raise error.LabError(f"unsupported flag {param}")
        flags[flag] = enabled
    return flags


class Update(enum.Flag):
    """Enumerates configuration changes."""

    NONE = 0

    # keep-sorted start
    DEPS = enum.auto()
    FLAGS = enum.auto()
    MOUNTS = enum.auto()
    PARAMS = enum.auto()
    # keep-sorted end


def update_conf(
    lines: abc.Sequence[str],
    *,
    flags: dict[Flag, bool],
    depend: list[str],
    mount: list[Mount],
    params: dict[Param, str],
) -> tuple[abc.Sequence[str], Update]:
    r"""Set flags and params, and add dependencies and mounts to the config.

    It normalizes boolean flags to the short form, `<flag>;` to enable and
    `<noflag>;` to disable, e.g. `allow.mount;` and `allow.nomount;`. Changed
    flags are inserted either at the `# flags` marker or before the closing
    brace.

    A single missing dependency triggers normalization of all dependencies,
    one per line, inserted before the closing brace:

        depend = "a";
        depend += "b";

    A single missing mount triggers normalization of all mounts, one per line
    with the destination relative to the jail root, inserted before the
    closing brace:

        mount = "<src> $path/<rel_dest> nullfs <opts> 0 0";
        mount += "<src> $path/<rel_dest> nullfs <opts> 0 0";

    A param with a new value replaces every statement of the param with a
    canonical one, inserted before the closing brace:

        children.max = "1";

    Args:
        lines: config lines, each ending in '\n'.
        flags: desired flag states.
        depend: list of jails to add to the jail dependencies.
        mount: mount points to add.
        params: desired param values.

    Returns:
        The updated lines along with the update mask, or lines unchanged with
        Update.NONE.

    Raises:
        LabError: failed to parse a config mount, a requested mount conflicts
          with a config mount, or there is no closing brace to insert at.
    """
    updates = Update.NONE

    flags_lines = _update_flags(lines, flags)
    if flags_lines != lines:
        updates |= Update.FLAGS

    deps_lines = _update_deps(flags_lines, depend)
    if deps_lines != flags_lines:
        updates |= Update.DEPS

    mount_lines = _update_mounts(deps_lines, mount)
    if mount_lines != deps_lines:
        updates |= Update.MOUNTS

    params_lines = _update_params(mount_lines, params)
    if params_lines != mount_lines:
        updates |= Update.PARAMS

    return params_lines, updates


def _update_flags(
    lines: abc.Sequence[str], flags: dict[Flag, bool]
) -> abc.Sequence[str]:
    """Move flags to the canonical form and add missing flags."""
    if not flags:
        return lines

    current = _collect_flag_statements(lines)
    changed = {
        f: v
        for f, v in flags.items()
        if current.get(f) != [_flag_statement(f, v)]
    }
    if not changed:
        return lines

    new_lines = [ln for ln in lines if _parse_flag(ln) not in changed]
    idx = _find_flags_insert_position(new_lines)
    block = [f"  {_flag_statement(f, v)}\n" for f, v in changed.items()]
    return [*new_lines[:idx], *block, *new_lines[idx:]]


def _collect_flag_statements(lines: abc.Sequence[str]) -> dict[Flag, list[str]]:
    """Collect the statements of every flag, stripped of whitespace."""
    statements = {}
    for line in lines:
        flag = _parse_flag(line)
        if flag is not None:
            statements.setdefault(flag, []).append(line.strip())
    return statements


def _parse_flag(line: str) -> Flag | None:
    """Return the flag that the line sets in any form, or None."""
    m = _PARAM_RE.match(line)
    return _NAME_TO_FLAG.get(m.group("name")) if m else None


def _flag_statement(flag: Flag, enabled: bool) -> str:
    """Return the canonical statement that sets the flag."""
    return f"{flag if enabled else _negate(flag)};"


def _find_flags_insert_position(lines: abc.Sequence[str]) -> int:
    """Return the index to insert the flag statements at.

    The position is right after the "# flags" marker comment, or before the
    last closing brace when there is no marker.

    Args:
        lines: configuration lines.

    Returns:
        The index of the line to insert the statements before.

    Raises:
        LabError: neither the marker nor the closing brace is found.
    """
    for idx, line in enumerate(lines):
        if re.match(r"\s*# flags", line, re.IGNORECASE):
            return idx + 1  # insert after the marker

    return _find_closing_brace_insert_position(lines)


def _find_closing_brace_insert_position(lines: abc.Sequence[str]) -> int:
    """Find the closing brace of the jail block assuming one block per lines."""
    for idx in range(len(lines) - 1, -1, -1):
        if re.match(r"\s*}", lines[idx]):
            return idx

    raise error.LabError("failed to find the closing brace")


def _update_deps(
    lines: abc.Sequence[str], deps: list[str]
) -> abc.Sequence[str]:
    """Add missing dependencies and return updated or unmodified lines."""
    if not deps:
        return lines

    current = _collect_deps(lines)
    current = _unique(current)

    exclude = set(current)
    changed = [d for d in deps if d not in exclude]
    if not changed:
        return lines

    deps_block = [
        f'  depend {"+" if i > 0 else ""}= "{d}";\n'
        for i, d in enumerate([*current, *changed])
    ]

    no_deps_lines = [ln for ln in lines if not _DEPEND_RE.match(ln)]

    idx = _find_closing_brace_insert_position(no_deps_lines)

    return [*no_deps_lines[:idx], *deps_block, *no_deps_lines[idx:]]


def _collect_deps(lines: abc.Sequence[str]) -> list[str]:
    """Collect jail dependencies."""
    deps = []
    for line in lines:
        m = _DEPEND_RE.match(line)
        if m is None:
            continue

        if m.group("add"):
            # The config line is `depend += "example";` with a single value.
            deps.append(m.group("value").strip())
        else:
            # The config line is `depend = "example";`. The value may be a
            # comma-separated list.
            deps = [s for v in m.group("value").split(",") if (s := v.strip())]

    return deps


def _unique(items: list[str]) -> list[str]:
    """Keep the first of the duplicate items in the list."""
    unique, seen = [], set()
    for item in items:
        if item in seen:
            continue
        unique.append(item)
        seen.add(item)
    return unique


def _update_mounts(
    lines: abc.Sequence[str], mounts: list[Mount]
) -> abc.Sequence[str]:
    """Add missing mounts and return updated or unmodified lines."""
    if not mounts:
        return lines

    # The requested mounts are for the same jail. Each mount includes the jail
    # root.
    current = _collect_mounts(lines, mounts[0].jail_root)

    changed = _filter_changed_mounts(current, mounts)
    if not changed:
        return lines

    mount_block = _gen_mount_block((*current, *changed))

    no_mount_lines = _clean_mounts(lines)

    return _insert_mounts(mount_block, no_mount_lines)


def _collect_mounts(
    lines: abc.Sequence[str], dest_root: pathlib.Path
) -> list[Mount]:
    """Collect jail mounts with destinations under dest_root."""
    mounts = []
    for line in lines:
        m = _MOUNT_RE.match(line)
        if not m:
            continue

        # _MOUNT_RE matches a single value per line: `=` resets the mounts,
        # and `+=` appends to them.
        mount = Mount.from_jail_param_mount(m.group("value"), dest_root)
        if m.group("add"):
            mounts.append(mount)
        else:
            mounts = [mount]

    return mounts


def _filter_changed_mounts(
    current: list[Mount], mounts: list[Mount]
) -> list[Mount]:
    """Return requested mounts missing from current, or raise on conflict."""
    # A requested mount may share the destination with a current mount, but
    # differ in source or fstype, or ask for options the current mount lacks.
    # Treat it as an environment error, and raise to let the operator fix the
    # setup.
    changed = []

    current_by_dest = {m.dest: m for m in current}
    for want in mounts:
        if (got := current_by_dest.get(want.dest)) is not None:
            if _mounts_conflict(got, want=want):
                raise error.LabError(
                    f"config: destination {want.dest} has a conflict\n"
                    f"have: {got.fstab()}\n"
                    f"want: {want.fstab()}"
                )
            continue
        changed.append(want)

    return changed


def _gen_mount_block(mounts: abc.Sequence[Mount]) -> list[str]:
    """Generate mount lines, one mount per line."""
    return [
        f'  mount {"+" if i else ""}= "{m.jail_param_mount()}";\n'
        for i, m in enumerate(mounts)
    ]


def _clean_mounts(lines: abc.Sequence[str]) -> list[str]:
    """Remove mount lines."""
    return [ln for ln in lines if not _MOUNT_RE.match(ln)]


def _insert_mounts(block: list[str], lines: list[str]) -> list[str]:
    """Insert the mount block before the closing brace."""
    idx = _find_closing_brace_insert_position(lines)

    return [*lines[:idx], *block, *lines[idx:]]


def _update_params(
    lines: abc.Sequence[str], params: dict[Param, str]
) -> abc.Sequence[str]:
    """Set params to the desired values and return updated or unmodified lines.

    A param is up to date if the last statement of the param in the config has
    the desired value. Otherwise, all statements of the param are removed and
    a canonical one is inserted before the closing brace.

    Args:
        lines: config lines.
        params: desired param values.

    Returns:
        The updated lines, or lines unchanged if all params are up to date.

    Raises:
        LabError: there is no closing brace to insert at.
    """
    if not params:
        return lines

    current = _collect_params(lines)
    changed = {p: v for p, v in params.items() if current.get(p) != v}
    if not changed:
        return lines

    def keep(ln: str) -> bool:
        pv = _parse_param(ln)
        if pv is None:
            return True
        name, _ = pv
        return name not in changed

    new_lines = [ln for ln in lines if keep(ln)]
    idx = _find_closing_brace_insert_position(new_lines)
    block = [f"  {_param_statement(p, v)}\n" for p, v in changed.items()]
    return [*new_lines[:idx], *block, *new_lines[idx:]]


def _collect_params(
    lines: abc.Sequence[str],
) -> dict[Param, str]:
    """Collect the value of every param from its last statement."""
    params = {}
    for line in lines:
        pv = _parse_param(line)
        if pv is None:
            continue
        name, value = pv
        params[name] = value
    return params


def _param_statement(param: Param, value: str) -> str:
    """Return the canonical statement that sets the param."""
    return f'{param} = "{value}";'


def _parse_param(line: str) -> tuple[Param, str] | None:
    """Return the param and its stripped value that the line sets, or None."""
    m = _PARAM_VALUE_RE.match(line)
    if m is None:
        return None
    return Param(m.group("name")), m.group("value").strip()


class JailCmd:
    """jail(8) command with selected flags."""

    PATH: typing.Final = "/usr/sbin/jail"

    class Flag(enum.StrEnum):
        """Selected jail(8) flags."""

        # keep-sorted start
        CONF_FILE = "-f"
        EXHIBIT = "-e"
        # keep-sorted end


class ServiceCmd:
    """service(8) command with selected sub-commands."""

    PATH: typing.Final = "/usr/sbin/service"

    class Command(enum.StrEnum):
        """Selected service commands."""

        # keep-sorted start
        ONESTART = enum.auto()
        ONESTOP = enum.auto()
        # keep-sorted end


class JailStartError(error.LabError):
    """Failed to start the jail."""


class JailService:
    """Jail service proxy.

    It uses service(8) to manage jails. The supported API includes:
    - onestart
    - onestop
    """

    def __init__(self, cmd_runner: runner.Runner) -> None:
        """Initialize JailService.

        Args:
            cmd_runner: command runner.
        """
        self._runner = cmd_runner

    def onestart(self, name: str) -> None:
        """Start the jail regardless of the service_enable rc flag.

        Args:
            name: jail name.

        Raises:
            JailStartError: the jail failed to start.
        """
        cmd = [ServiceCmd.PATH, "jail", ServiceCmd.Command.ONESTART, name]
        (rc, _, err) = self._runner.run_command(cmd)
        if rc != os.EX_OK:
            raise JailStartError(f"failed to start jail {name}\n{err}")

    def onestop(self, name: str) -> None:
        """Stop the jail regardless of the service_enable rc flag.

        Args:
            name: jail name.

        Raises:
            LabError: the jail failed to stop.
        """
        cmd = [ServiceCmd.PATH, "jail", ServiceCmd.Command.ONESTOP, name]
        (rc, _, err) = self._runner.run_command(cmd)
        if rc != os.EX_OK:
            raise error.LabError(f"failed to stop jail {name}\n{err}")


class JLSCmd:
    """jls(8) command and selected flags."""

    PATH: typing.Final = "/usr/sbin/jls"

    class Flag(enum.StrEnum):
        """Selected jls(8) flags."""

        # keep-sorted start
        CHECK = "-c"
        JAIL = "-j"
        # keep-sorted end


class MountCmd:
    """mount(8) command and selected flags."""

    PATH: typing.Final = "/sbin/mount"

    class Flag(enum.StrEnum):
        """Selected mount(8) flags."""

        # keep-sorted start
        OPTIONS = "-o"
        PRINT = "-p"
        TYPE = "-t"
        # keep-sorted end


class JailControl:
    """Manages jail configuration updates with auto-restart, and mounts."""

    _JAIL_EXHIBIT_SEPARATOR = "\x1f"  # Unicode unit separator U+001F

    def __init__(self, name: str, module: basic.AnsibleModule) -> None:
        """Initialize JailControl.

        Args:
            name: jail name.
            module: Ansible module.
        """
        self._name = name
        self._module = module

        self._service = JailService(typing.cast(runner.Runner, self._module))

    @functools.cached_property
    def conf_file(self) -> pathlib.Path:
        """Return path to the jail's configuration file."""
        return _JAIL_CONF_D / f"{self._name}.conf"

    @functools.cached_property
    def jail_path(self) -> pathlib.Path:
        """Extract the path parameter from the jail configuration.

        Returns:
            The path to the jail.

        Raises:
            LabError: error parsing the jail configuration.
        """
        p = self.jail_params.get("path")
        # path is a required singular parameter (aka core parameter).
        assert isinstance(p, str)

        return pathlib.Path(p)

    @functools.cached_property
    def jail_params(self) -> dict[str, bool | str | list[str]]:
        r"""Parse jail params from `jail -e <separator>`.

        It picks the line from the jail(8) output that starts with `name=<jail>`
        and splits it into params on the Unicode unit separator `\x1f`.

        Every parameter is one of:

        - _boolean_: `True` if set, `False` if the last component of the
          dot-separated name has a `no` prefix.

        - _singular_: the value is a string.

        - _list_: the value is a list of strings, `depend="a","b","c"`.
          A single quoted value with commas stays singular, `depend="a,b,c"`.

        Returns:
            A map of jail params.

        Raises:
            LabError: failed to get jail params.
        """
        cmd = [
            JailCmd.PATH,
            JailCmd.Flag.EXHIBIT,
            self._JAIL_EXHIBIT_SEPARATOR,
        ]
        (rc, out, err) = self._module.run_command(cmd)
        if rc != os.EX_OK:
            raise error.LabError(
                f"failed to get jail {self._name} config\n{err}"
            )
        assert isinstance(out, str)  # silence the LSP checker.

        for ln in out.splitlines():
            if ln.startswith(
                f"name={self._name}{self._JAIL_EXHIBIT_SEPARATOR}"
            ):
                return _parse_params(ln, self._JAIL_EXHIBIT_SEPARATOR)

        raise error.LabError(
            f"jail {self._name} does not exist\n-- jail output:\n{out}"
        )

    def write_config(self, lines: abc.Sequence[str], restart: bool) -> None:
        """Replace the config if valid and restart the jail on request.

        It writes the new configuration to a temporary file, validates it, and
        commits the new valid configuration to the jail's config.

        If restart is True and the jail runs, update_config stops it with the
        old config before the move and starts it with the new config after.

        Args:
            lines: new configuration.
            restart: restart the running jail when set to True.

        Raises:
            LabError: the new config validation failed or the jail failed to
              stop.
            JailStartError: the jail failed to start after the config update.
        """
        tmpfile = self._write_tmpconf(lines)

        self._validate_conf(tmpfile)

        stopped = False
        if restart:
            stopped = self._stop()

        self._module.atomic_move(tmpfile, self.conf_file, keep_dest_attrs=True)

        if stopped:
            self._service.onestart(self._name)

        # Invalidate the cached params. Skip the AttributeError, raised
        # by `delattr`, when the params were never read, so nothing is cached.
        for prop in ["jail_path", "jail_params"]:
            with contextlib.suppress(AttributeError):
                delattr(self, prop)

    def _write_tmpconf(self, lines: abc.Sequence[str]) -> str:
        """Write config lines to a temporary file."""
        tmpfd, tmpfile = tempfile.mkstemp(dir=self._module.tmpdir)
        with os.fdopen(tmpfd, "w") as f:
            f.writelines(lines)

        return tmpfile

    def _validate_conf(self, file: str) -> None:
        """Validate configuration file."""
        cmd = [
            JailCmd.PATH,
            JailCmd.Flag.CONF_FILE,
            file,
            JailCmd.Flag.EXHIBIT,
            " ",
        ]
        (rc, _, err) = self._module.run_command(cmd)
        if rc != os.EX_OK:
            raise error.LabError(
                f"config validation failed: config unchanged\n{err}"
            )

    def _stop(self) -> bool:
        """Stop the jail if running."""
        if not self.is_running():
            return False

        self._service.onestop(self._name)
        return True

    def is_running(self) -> bool:
        """Use jls(8) to check whether the jail runs."""
        cmd = [
            JLSCmd.PATH,
            JLSCmd.Flag.JAIL,
            self._name,
            JLSCmd.Flag.CHECK,
        ]
        (rc, _, _) = self._module.run_command(cmd)
        return rc == os.EX_OK

    def missing_mounts(self, mounts: list[Mount]) -> list[Mount]:
        """Find mounts that are not live yet.

        Args:
            mounts: list of wanted mount points.

        Returns:
            List of wanted mount points that are not live, in request order.

        Raises:
            LabError: failed to retrieve existing mounts, or the mounts
              contradict the request.
        """
        missing = []

        existing = {m.dest: m for m in self._get_current_mounts()}
        for want in mounts:
            if (live := existing.get(want.dest)) is not None:
                if _mounts_conflict(live, want=want):
                    raise error.LabError(
                        f"mount: destination {want.dest} has a conflict\n"
                        f"live: {live.fstab()}\n"
                        f"want: {want.fstab()}"
                    )
                continue

            missing.append(want)

        return missing

    def mount(self, mounts: list[Mount]) -> None:
        """Add mount points to the live jail.

        Args:
            mounts: list of mount points to add.

        Raises:
            LabError: mount(8) fails.
        """
        for m in mounts:
            self._mount(m)

    def _get_current_mounts(self) -> list[Mount]:
        """Get a list of mounts under jail root using mount(8).

        Returns:
            A list of mountpoints under the jail.

        Raises:
            LabError: mount(8) fails.
        """
        cmd = [MountCmd.PATH, MountCmd.Flag.TYPE, "nullfs", MountCmd.Flag.PRINT]
        (rc, out, err) = self._module.run_command(cmd)
        if rc != os.EX_OK:
            raise error.LabError(err)
        assert isinstance(out, str)  # silence the LSP checker.

        mounts = []
        for ln in out.splitlines():
            _, dest, _ = ln.split(maxsplit=2)
            if pathlib.Path(dest).is_relative_to(self.jail_path):
                mounts.append(Mount.from_fstab(ln, self.jail_path))

        return mounts

    def _mount(self, m: Mount) -> None:
        cmd = [
            MountCmd.PATH,
            MountCmd.Flag.TYPE,
            m.fstype,
            MountCmd.Flag.OPTIONS,
            ",".join(sorted(m.opts)),
            str(m.src),
            str(m.dest),
        ]
        (rc, _, err) = self._module.run_command(cmd)
        if rc != os.EX_OK:
            raise error.LabError(f"failed to mount {m.src} on {m.dest}\n{err}")


def _mounts_conflict(live: Mount, *, want: Mount) -> bool:
    """Return whether the live mount conflicts with the wanted one.

    They conflict when src, dest or fstype differ, or live lacks some of
    want's options.

    Args:
        live: existing mount.
        want: desired mount.

    Returns:
        `True` when live and want conflict, else `False`.
    """
    return (live.src, live.dest, live.fstype) != (
        want.src,
        want.dest,
        want.fstype,
    ) or not want.opts <= live.opts


def _parse_params(line: str, sep: str) -> dict[str, bool | str | list[str]]:
    """Parse parameters from a single line of `jail -e ...` output.

    Each parameter uses one of the three canonical forms:

        `name`
        `name=value`
        `name="a","b",...`

    Returns:
        A map of parsed parameters.
    """
    params = {}
    for unit in line.split(sep):
        name, _, value = unit.partition("=")
        name, value = _parse_param_name_value(name, value)
        params[name] = value
    return params


def _parse_param_name_value(
    name: str, value: str
) -> tuple[str, bool | str | list[str]]:
    """Parse the param as boolean, singular, or multi-value.

    A boolean parameter has an empty string value. It is equal to `True`
    unless the last component of the dot-separated tokens in the name has a `no`
    prefix:
        allow.mount -> True
        allow.nomount -> False

    Returns:
        The parameter name and value with normalized value for boolean
        params.
    """
    if not value:
        prefix, dot, last = name.rpartition(".")
        return (
            f"{prefix}{dot}{last.removeprefix('no')}",
            not last.startswith("no"),
        )

    values = value.split('","')
    if len(values) == 1:
        return name, value.strip('"')

    return name, [v.strip('"') for v in values]


_JAIL_CONF_D = pathlib.Path("/") / "etc" / "jail.conf.d"


def _validate_depend(depend: list[str], conf_jail: str) -> None:
    """Ensure the depend items are acceptable jail names excluding conf_jail."""
    seen = set()
    for name in depend:
        if name in seen:
            raise error.LabError(f"depend: duplicate entry {name}")

        if name == conf_jail:
            raise error.LabError(f"depend: self-reference {name}")

        try:
            _validate_jail_name(name)
        except error.LabError as err:
            raise error.LabError(f"depend: {err}") from None

        seen.add(name)


def _validate_jail_name(name: str) -> None:
    """Make sure the jail name only includes alphanum chars and hyphens."""
    if not _JAIL_NAME_RE.fullmatch(name):
        raise error.LabError(f"invalid jail name {name}")


def _parse_module_param_mounts(
    params: list[dict], jail_root: pathlib.Path
) -> list[Mount]:
    """Make mounts from the module's mount param.

    Args:
        params: module's mount param.
        jail_root: jail root.

    Returns:
        Mounts in the param order.

    Raises:
        LabError: a mount is invalid, or two mounts share a destination.
    """
    # Populate a list instead of getting items from `seen_by_dest` to preserve
    # the order of mounts.
    mounts = []

    seen_by_dest = {}
    for param in params:
        try:
            mount = Mount.from_module_param(param, jail_root)
        except error.LabError as err:
            raise error.LabError(f"invalid mount {param}") from err

        if (seen := seen_by_dest.get(mount.dest)) is not None:
            raise error.LabError(
                f"param: destination {mount.dest} has a conflict\n"
                f"first: {seen.fstab()}\n"
                f"second: {mount.fstab()}"
            )

        seen_by_dest[mount.dest] = mount
        mounts.append(mount)

    return mounts


def _parse_module_arg_param(params: dict[str, int | None]) -> dict[Param, str]:
    """Convert the module's param option to a param map.

    Ansible sets the options missing in the task to None. Such params are not
    managed and are left out of the map.

    Args:
        params: map of param name to desired value.

    Returns:
        A map of param to the desired value as a string.

    Raises:
        LabError: unsupported param name.
    """
    parsed = {}
    for name, val in params.items():
        if val is None:
            continue
        param = _MODULE_ARG_TO_PARAM.get(name)
        if param is None:
            raise error.LabError(f"unsupported param {name}")
        parsed[param] = str(val)
    return parsed


def run(module: basic.AnsibleModule) -> dict:
    """Run the module to update the configuration and mounts of the jail.

    It updates the configuration first and restarts the running jail if flags
    or params change. Then it mounts the missing mounts in the running jail. It
    checks the running jail for mount conflicts before it updates the
    configuration.

    Args:
        module: Ansible module with the task params.

    Returns:
        The module state change and diffs of the configuration and the new
        mounts, or an empty dict if nothing changes.

    Raises:
        LabError: the flags can't be set, dependencies or mounts fail, the
          result fails validation, or mount(8) fails.
        JailStartError: the jail failed to start.
    """
    name = module.params["name"]
    _validate_jail_name(name)

    flags = _flags_from_params(module.params["flags"] or {})

    depend = module.params["depend"] or []
    _validate_depend(depend, name)

    jctl = JailControl(name, module)
    mounts: list[Mount] = []
    if mount_params := module.params.get("mount"):
        mounts = _parse_module_param_mounts(mount_params, jctl.jail_path)

    params = {}
    if arg := module.params.get("param"):
        params = _parse_module_arg_param(arg)

    if not flags and not depend and not mounts and not params:
        return {}

    running = bool(mounts) and jctl.is_running()
    if running:
        # Fail on a live mount conflict before the config changes. The result
        # is unused: a restart below may bring the mounts up from the config.
        jctl.missing_mounts(mounts)

    result = _update_config(
        module, jctl, flags=flags, depend=depend, mount=mounts, params=params
    )
    if not running:
        return result

    try:
        missing = jctl.missing_mounts(mounts)
        if missing and not module.check_mode:
            jctl.mount(missing)
    except error.LabError as err:
        err.set_result(result)
        raise

    if not missing:
        return result

    diffs = [d] if (d := result.get("diff")) else []
    diffs.extend(
        dict(
            before=dict(state="absent"),
            after=dict(state="mounted"),
            before_header=str(m.dest),
            after_header=str(m.dest),
        )
        for m in missing
    )
    return dict(changed=True, diff=diffs)


# Keyword-only args carry the desired config state.
def _update_config(  # noqa: PLR0913
    module: basic.AnsibleModule,
    jctl: JailControl,
    *,
    flags: dict[Flag, bool],
    depend: list[str],
    mount: list[Mount],
    params: dict[Param, str],
) -> dict[str, typing.Any]:
    """Update the jail config and restart the jail if flags or params change.

    Args:
        module: Ansible module with the task params.
        jctl: jail control.
        flags: desired flag states.
        depend: list of jails to add to the jail dependencies.
        mount: mount points to add.
        params: desired param values.

    Returns:
        The module state change and diff, or an empty dict if the config is
        up to date.

    Raises:
        LabError: the config update or validation failed.
        JailStartError: the jail failed to start.
    """
    with open(jctl.conf_file) as f:
        lines = f.readlines()

    new_lines, updates = update_conf(
        lines, flags=flags, depend=depend, mount=mount, params=params
    )
    if not updates:
        return {}

    result: dict[str, typing.Any] = dict(
        changed=True,
        diff={
            "before": "".join(lines),
            "before_header": str(jctl.conf_file),
            "after": "".join(new_lines),
            "after_header": str(jctl.conf_file),
        },
    )
    if module.check_mode:
        return result

    try:
        jctl.write_config(
            new_lines, Update.FLAGS in updates or Update.PARAMS in updates
        )
    except JailStartError as err:
        err.set_result(result)
        raise

    return result


def main() -> None:
    """Run the module as the entry point."""
    module = basic.AnsibleModule(
        argument_spec=dict(
            name=dict(type="str", required=True),
            # keep-sorted start block=yes
            depend=dict(type="list", elements="str"),
            flags=dict(
                type="dict",
                options={p: dict(type="bool") for p in _PARAM_TO_FLAG},
            ),
            mount=dict(
                type="list",
                elements="dict",
                options=dict(
                    src=dict(type="str", required=True),
                    dest=dict(type="str", required=True),
                    mode=dict(type="str", choices=["ro", "rw"], required=True),
                ),
            ),
            param=dict(
                type="dict",
                options={p: dict(type="int") for p in _MODULE_ARG_TO_PARAM},
            ),
            # keep-sorted end
        ),
        supports_check_mode=True,
    )

    try:
        res = run(module)
        module.exit_json(**res)
    except error.LabError as err:
        result = err.result or {}
        module.fail_json(msg=error.error_chain(err), **result)
    except Exception:
        module.fail_json(msg=traceback.format_exc())


if __name__ == "__main__":
    main()
