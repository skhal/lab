# Copyright 2026 Samvel Khalatyan. All rights reserved.
#
# Use of this source code is governed by a BSD-style
# license that can be found in the LICENSE file.

"""Sets boolean flags in a jail(8) configuration file.

jail_conf manages flags, such as allow.mount, in /etc/jail.conf.d/<name>.conf:

- normalize every statement of a managed flag to a canonical one, e.g.
  "allow.mount;" or "allow.nomount;".
- validate the updated configuration with jail(8) before replacing the file.
"""

from __future__ import annotations

import enum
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

    jail(8) negates a boolean parameter with the "no" prefix on the last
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


def update_conf(
    lines: abc.Sequence[str], flags: dict[Flag, bool]
) -> abc.Sequence[str]:
    r"""Set flags in the configuration lines, each ending in '\n'.

    The function normalizes the flags instead of interpreting their values. A
    flag is in the desired state only if the lines set it with exactly one
    canonical statement, e.g. "allow.mount;" or "allow.nomount;". Otherwise,
    the function removes every statement of the flag and inserts the canonical
    one either after the "# flags" marker comment or before the closing brace
    of the jail block. The marker comment is case insensitive.

    Args:
        lines: configuration lines, each ending in '\n'.
        flags: desired flag states.

    Returns:
        The updated lines, or lines unchanged when every flag is already set
        with its canonical statement.

    Raises:
        LabError: no position to insert the flags.
    """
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


def _find_flags_insert_position(lines: list[str]) -> int:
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

    for idx in range(len(lines) - 1, -1, -1):
        if re.match(r"\s*}", lines[idx]):
            return idx

    raise error.LabError("can't find insert position for flags")


class JailCmd:
    """jail(8) command with selected flags."""

    PATH: typing.Final = "/usr/sbin/jail"

    class Flag(enum.StrEnum):
        """Selected jail(8) flags."""

        # keep-sorted start
        CONF_FILE = "-f"
        EXHIBIT = "-e"
        # keep-sorted end


def _write(
    module: basic.AnsibleModule,
    file: pathlib.Path,
    lines: abc.Sequence[str],
    *,
    pre_write_hook: abc.Callable[[], None] | None = None,
) -> None:
    """Validate the lines with jail(8) and replace the file with them.

    The lines go to a temporary file in the module's tmpdir first. jail(8)
    parses the temporary file on its own, without /etc/jail.conf, and the
    function replaces the file only if the validation succeeds. The move keeps
    the attributes of the file, such as the mode and the owner.

    The pre_write_hook is called after the new configuration is validated but
    before the atomic move. It allows one to perform actions on the running jail
    using the old configuration file, e.g. stop the jail.

    Args:
        module: Ansible module that runs jail(8) and moves the file.
        file: configuration file to replace.
        lines: new configuration lines.
        pre_write_hook: hook to run before the config is overwritten.

    Raises:
        LabError: jail(8) failed to validate the configuration.
    """
    tmpfd, tmpfile = tempfile.mkstemp(dir=module.tmpdir)
    with os.fdopen(tmpfd, "w") as f:
        f.writelines(lines)

    cmd = [
        JailCmd.PATH,
        JailCmd.Flag.CONF_FILE,
        tmpfile,
        JailCmd.Flag.EXHIBIT,
        " ",
    ]
    (rc, _, err) = module.run_command(cmd)
    if rc != os.EX_OK:
        raise error.LabError(f"{file}: validation failed\n{err}")

    if pre_write_hook:
        pre_write_hook()

    module.atomic_move(tmpfile, str(file), keep_dest_attrs=True)


class ServiceCmd:
    """service(8) command with selected sub-commands."""

    PATH: typing.Final = "/usr/sbin/service"

    class Command(enum.StrEnum):
        """Selected service commands."""

        # keep-sorted start
        ONESTART = enum.auto()
        ONESTOP = enum.auto()
        # keep-sorted end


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
            LabError: the jail failed to start.
        """
        cmd = [ServiceCmd.PATH, "jail", ServiceCmd.Command.ONESTART, name]
        (rc, _, err) = self._runner.run_command(cmd)
        if rc != os.EX_OK:
            raise error.LabError(f"failed to start jail {name}\n{err}")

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


def _is_jail_running(cmd_runner: runner.Runner, name: str) -> bool:
    """Use jls(8) to check whether the jail runs.

    Args:
        cmd_runner: jls(8) runner.
        name: jail name.

    Returns:
        True if the jail runs, else False.
    """
    cmd = [
        JLSCmd.PATH,
        JLSCmd.Flag.JAIL,
        name,
        JLSCmd.Flag.CHECK,
    ]
    (rc, _, _) = cmd_runner.run_command(cmd)
    return rc == os.EX_OK


_JAIL_CONF_D = pathlib.Path("/") / "etc" / "jail.conf.d"


def run(module: basic.AnsibleModule) -> dict:
    """Run the module.

    In check mode, the module reports the change and the diff, but leaves the
    configuration file intact.

    Args:
        module: Ansible module with the task params.

    Returns:
        The module result: an empty dict when the flags are already set, or
        changed and the diff of the configuration file otherwise.

    Raises:
        LabError: the flags can't be set or the result fails validation.
    """
    name = module.params["name"]
    flags = _from_params(module.params["flags"] or {})

    file = _JAIL_CONF_D / f"{name}.conf"
    with open(file) as f:
        lines = f.readlines()

    new_lines = update_conf(lines, flags)
    if new_lines == lines:
        return {}

    result = dict(
        changed=True,
        diff={
            "before": "".join(lines),
            "before_header": str(file),
            "after": "".join(new_lines),
            "after_header": str(file),
        },
    )

    if module.check_mode:
        return result

    jail_stopped = False
    jail_service = JailService(typing.cast(runner.Runner, module))

    def pre_write_hook() -> None:
        nonlocal jail_stopped
        if not _is_jail_running(typing.cast(runner.Runner, module), name):
            return
        jail_service.onestop(name)
        jail_stopped = True

    _write(
        module,
        file,
        new_lines,
        pre_write_hook=pre_write_hook,
    )

    if jail_stopped:
        try:
            jail_service.onestart(name)
        except error.LabError as err:
            err.set_result(result)
            raise

    return result


def main() -> None:
    """Run the module as the entry point."""
    module = basic.AnsibleModule(
        argument_spec=dict(
            name=dict(type="str", required=True),
            flags=dict(
                type="dict",
                options={p: dict(type="bool") for p in _PARAM_TO_FLAG},
            ),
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
