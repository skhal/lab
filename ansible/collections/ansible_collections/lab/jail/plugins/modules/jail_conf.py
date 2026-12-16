# Copyright 2026 Samvel Khalatyan. All rights reserved.
#
# Use of this source code is governed by a BSD-style
# license that can be found in the LICENSE file.

"""Updates boolean flags and dependencies in a jail(8) configuration file.

jail_conf manages flags, such as allow.mount, and dependencies in
/etc/jail.conf.d/<name>.conf:

- normalize every statement of a managed flag to a canonical one, e.g.
  "allow.mount;" or "allow.nomount;".
- normalize depend statements when missing dependencies are added:
  'depend = "a";' and 'depend += "b";'
- validate the updated configuration with jail(8) before replacing the file.
- restart the jail if any of the flags change and the jail is running: stop the
  jail with the old config and start the jail with the new config.
"""

from __future__ import annotations

import contextlib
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

# A depend statement: = or += with one optionally quoted value, followed by the
# ; terminator. The value can be a comma-separated list for =.
_DEPEND_RE = re.compile(
    r"\s*depend"
    r"\s*(?P<add>\+?)="
    r'\s*(?P<quote>["\']?)(?P<value>[^"\']*)(?P=quote)'
    r"\s*;"
)

# A restrictive jail name to accept only word characters and hyphens, no dots
# allowed.
_JAIL_NAME_RE = re.compile(r"[\w-]+")


def _from_params(params: dict[str, bool | None]) -> dict[Flag, bool]:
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

    # keep-sorted start
    DEPS = enum.auto()
    FLAGS = enum.auto()
    # keep-sorted end


def update_conf(
    lines: abc.Sequence[str], flags: dict[Flag, bool], depend: list[str]
) -> tuple[abc.Sequence[str], Update]:
    r"""Set flags and dependencies in the configuration lines, ending in '\n'.

    update_conf normalizes the flags:

        allow.mount;    # enable
        allow.nomount;  # disable

    New flags insert either at the "# flags" marker or before the closing brace
    of the jail block.

    It normalizes dependencies if missing ones are added to one dependency per
    line:

        depend = "a";
        depend += "b";

    Args:
        lines: configuration lines, each ending in '\n'.
        flags: desired flag states.
        depend: list of jails to add to the jail dependencies.

    Returns:
        The updated lines, or lines unchanged when every flag is already set
        with its canonical statement and dependencies are present.

    Raises:
        LabError: failed to update flags or dependencies.
    """
    updates = Update(0)

    flags_lines = _update_flags(lines, flags)
    if flags_lines != lines:
        updates |= Update.FLAGS

    deps_lines = _update_deps(flags_lines, depend)
    if deps_lines != flags_lines:
        updates |= Update.DEPS

    return deps_lines, updates


def _update_flags(
    lines: abc.Sequence[str], flags: dict[Flag, bool]
) -> abc.Sequence[str]:
    """Move flags to the canonical form and add missing flags."""
    if not flags:
        return lines

    current = _collect_statements(lines)
    changed = {
        f: v for f, v in flags.items() if current.get(f) != [_statement(f, v)]
    }
    if not changed:
        return lines

    new_lines = [ln for ln in lines if _parse_flag(ln) not in changed]
    idx = _find_flags_insert_position(new_lines)
    block = [f"  {_statement(f, v)}\n" for f, v in changed.items()]
    return [*new_lines[:idx], *block, *new_lines[idx:]]


def _collect_statements(lines: abc.Sequence[str]) -> dict[Flag, list[str]]:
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


def _statement(flag: Flag, enabled: bool) -> str:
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


class JailControl:
    """Manages jail configuration updates with auto-restart."""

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


def run(module: basic.AnsibleModule) -> dict:
    """Run the module to update the configuration with jail restart.

    Args:
        module: Ansible module with the task params.

    Returns:
        The module state change and diff if the jail configuration was updated.

    Raises:
        LabError: the flags can't be set, dependencies fail, or the result fails
          validation.
        JailStartError: the jail failed to start.
    """
    name = module.params["name"]
    _validate_jail_name(name)

    flags = _from_params(module.params["flags"] or {})

    depend = module.params["depend"] or []
    _validate_depend(depend, name)

    jctl = JailControl(name, module)

    with open(jctl.conf_file) as f:
        lines = f.readlines()

    new_lines, updates = update_conf(lines, flags, depend)
    if not updates:
        return {}

    result = dict(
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
        jctl.write_config(new_lines, Update.FLAGS in updates)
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
