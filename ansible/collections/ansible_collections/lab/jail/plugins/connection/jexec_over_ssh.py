# Copyright 2026 Samvel Khalatyan. All rights reserved.
#
# Use of this source code is governed by a BSD-style
# license that can be found in the LICENSE file.

"""It provides access to a jail via a hosting node using ssh and jexec.

jexec_over_ssh connection plugin uses ssh(1) to connect to a remote host and
then runs jexec(8) to run commands in the jail.
"""

import contextlib
import dataclasses
import functools
import json
import os
import shlex
from collections.abc import Generator
from typing import override

from ansible.module_utils.common.text import converters
from ansible.plugins.connection import ssh

from ansible import errors

# keep-sorted start
_CP_CMD = "/bin/cp"
_DOAS_CMD = "/usr/local/bin/doas"
_JEXEC_CMD = "/usr/sbin/jexec"
_JLS_CMD = "/usr/sbin/jls"
_MKTEMP_CMD = "/usr/bin/mktemp"
_RM_CMD = "/bin/rm"
_SUDO_CMD = "/usr/local/bin/sudo"
# keep-sorted end


@dataclasses.dataclass
class Jail:
    """It holds jail parameters.

    Attributes:
        name: the jail name.
        path: path to the jail.
    """

    name: str
    path: str


class JailNotFoundError(errors.AnsibleError):
    """A jail is not found."""

    def __init__(self, name: str) -> None:
        """Initialize JailNotFoundError.

        Args:
            name: the jail name.
        """
        super().__init__(f"jail {name} not found")


def as_jail_list(d: dict) -> dict | Jail:
    """Remove wrapper json header and parse jails.

    jls(8) JSON output is:
        {
          "__version": "2",
          "jail-information": {
            "jail": [
              {
                "jid": 123
                "name": "foo",
                "path": "/jail/foo"
              }
            ]
          }
        }

    This function parses every jail as Jail structure and removes the wrapper
    layer at "jail-information". The returned data are:

        dict(jail=[
            Jail(name="foo", path="/jail/foo"),
        ])

    Returns:
        The value under "jail-information", a Jail for a jail record, or d
        unchanged otherwise.
    """
    jail_information_key = "jail-information"
    if jail_information_key in d:
        return d[jail_information_key]
    if "jid" not in d:
        return d
    # jls output parameters must match Jail field names
    keys = {f.name for f in dataclasses.fields(Jail)}
    return Jail(**{k: d[k] for k in d.keys() & keys})


class Escalator:
    """It is a protocol to escalate privileges.

    Escalator implementations should wrap the command in corresponding
    mechanism, e.g. doas, sudo, etc.
    """

    def escalate(self, cmd: list[str]) -> list[str]:
        """Pass command as is."""
        return cmd


class DoasEscalator(Escalator):
    """Runs command using doas(1)."""

    @override
    def escalate(self, cmd: list[str]) -> list[str]:
        return [
            _DOAS_CMD,
            "-n",  # non-interactive
            *cmd,
        ]


class SudoEscalator(Escalator):
    """Runs commands using sudo(8)."""

    @override
    def escalate(self, cmd: list[str]) -> list[str]:
        return [
            _SUDO_CMD,
            "-n",  # non-interactive
            *cmd,
        ]


class Connection(ssh.Connection):
    """Remote BSD jail connection."""

    # keep-sorted start
    _OPT_ESCALATOR = "escalator"
    _OPT_JAIL_NAME = "jail_name"
    _OPT_JAIL_USER = "jail_user"
    # keep-sorted end

    transport = "jexec_over_ssh"  # plugin identifier
    has_pipelining = True  # send module code over stdin, no temp files

    @functools.cached_property
    def escalator(self) -> Escalator:
        """The privilege escalator selected by the escalator option.

        Raises:
            AnsibleError: the escalator option is not supported.
        """
        escalator = self.get_option(Connection._OPT_ESCALATOR)
        match escalator:
            case "doas":
                return DoasEscalator()
            case "sudo":
                return SudoEscalator()
            case None:
                return Escalator()
            case _:
                raise errors.AnsibleError(f"unsupported escalator {escalator}")

    @functools.cached_property
    def jexec_args(self) -> list[str]:
        """A list of arguments for jexec(8) command."""
        args = [
            "-l",  # run in clean environment
        ]
        user = self.get_option(Connection._OPT_JAIL_USER)
        if user and user != "root":
            args.extend(["-U", user])
        return args

    @functools.cached_property
    def jail(self) -> Jail:
        """Access to the jail properties pulled from the remote using jls(8).

        Raises:
            JailNotFoundError: the jail does not exist on the remote host.
        """
        jname = self.get_option(Connection._OPT_JAIL_NAME)
        cmd = [_JLS_CMD, "--libxo=json", "-j", jname, "jid", "name", "path"]
        rc, out, _ = super().exec_command(" ".join(cmd))
        if rc != os.EX_OK:
            raise JailNotFoundError(jname)
        jail = self._parse_jls_output(converters.to_text(out.strip()), jname)
        return jail

    @staticmethod
    def _parse_jls_output(out: str, jail_name: str) -> Jail:
        jail_list = json.loads(out, object_hook=as_jail_list)
        jails = {j.name: j for j in jail_list.get("jail", [])}
        if jail_name not in jails:
            raise JailNotFoundError(jail_name)
        return jails[jail_name]

    @functools.cached_property
    def remote_host(self) -> str:
        """A remote host running the jail.

        Raises:
            AnsibleError: the remote host is not set.
        """
        host = self.get_option("host") or self._play_context.remote_addr
        if not isinstance(host, str) or not host:
            raise errors.AnsibleError(
                f"{self.transport}: remote host is not set"
            )
        return host

    @property
    def shell_executable(self) -> str:
        """The shell that runs commands inside the jail.

        Raises:
            AnsibleError: the shell executable is not set.
        """
        cmd = self._play_context.executable
        if not isinstance(cmd, str) or not cmd:
            raise errors.AnsibleError(
                f"{self.transport}: ansible_shell_executable is not set: "
                f"{cmd!r}"
            )
        return cmd

    @override
    def exec_command(
        self, cmd: str, in_data: bytes | None = None, sudoable: bool = True
    ) -> tuple[int, bytes, bytes]:
        """Run a remote command with optional stdin and privilege escalation.

        Args:
            cmd: a command to run.
            in_data: data to be passed to standard input when present.
            sudoable: run command with escalated privileges when set to True.

        Returns:
            a tuple of the return code, stdout, and stderr.
        """
        self._display.vvv(
            f"{self.transport}: original command: {cmd}",
            host=f"{self.remote_host} {self.jail.name}",
        )
        jexec_cmd = [
            _JEXEC_CMD,
            *self.jexec_args,
            self.jail.name,
            self.shell_executable,
            "-c",
            cmd,
        ]
        jexec_cmd = self.escalator.escalate(jexec_cmd)
        return self._exec_command(jexec_cmd, in_data, sudoable)

    def _exec_command(
        self,
        command: list[str],
        in_data: bytes | None = None,
        sudoable: bool = True,
    ) -> tuple[int, bytes, bytes]:
        cmd = shlex.join(command)
        self._display.vvv(
            f"{self.transport}: command: {cmd}",
            host=f"{self.remote_host} {self.jail.name}",
        )
        return super().exec_command(cmd, in_data=in_data, sudoable=sudoable)

    @override
    def put_file(self, in_path: str, out_path: str) -> tuple[int, bytes, bytes]:
        """Transfer a local in_path file to the remote out_path file."""
        self._display.vvv(
            f"{self.transport}: put {in_path} to {out_path}",
            host=f"{self.remote_host} {self.jail.name}",
        )
        with self._remote_mktemp() as tmp_file:
            rc, out, err = super().put_file(in_path, tmp_file)
            if rc != os.EX_OK:
                return rc, out, err
            dst = self._to_jail_path(out_path)
            return self._remote_copy(tmp_file, dst)

    def _to_jail_path(self, path: str) -> str:
        # os.path.join() drops arguments before out_path if the latter one
        # is an absolute path. Strip of leading slash from out_path to join
        # it to the jail path.
        if os.path.isabs(path):
            path = os.path.splitroot(path)[2]
        return os.path.join(self.jail.path, path)

    @override
    def fetch_file(
        self, in_path: str, out_path: str
    ) -> tuple[int, bytes, bytes]:
        """Fetch a remote in_path file to the local out_path file."""
        self._display.vvv(
            f"{self.transport}: fetch {in_path} to {out_path}",
            host=f"{self.remote_host} {self.jail.name}",
        )
        with self._remote_mktemp() as tmp_file:
            src = self._to_jail_path(in_path)
            rc, out, err = self._remote_copy(src, tmp_file)
            if rc != os.EX_OK:
                return rc, out, err
            return super().fetch_file(tmp_file, out_path)

    def _remote_copy(self, src: str, dst: str) -> tuple[int, bytes, bytes]:
        """Copy src file to dst file on the remote host."""
        cp_cmd = [
            _CP_CMD,
            "-f",
            src,
            dst,
        ]
        return self._exec_command(cp_cmd)

    @contextlib.contextmanager
    def _remote_mktemp(self) -> Generator[str]:
        """Create a temporary file on the remote host.

        The file is removed upon exit from the context, even if the body
        raises an exception.

        Yields:
            The path to the temporary file on the remote host.

        Raises:
            AnsibleError: mktemp(1) failed to create the file.
        """
        cmd = [_MKTEMP_CMD, "--quiet", "-t", f"ansible.{self.transport}"]
        rc, out, _ = super().exec_command(" ".join(cmd))
        if rc != os.EX_OK:
            raise errors.AnsibleError(
                f"failed to create temporary file on {self.remote_host}"
            )
        tmp_file = converters.to_text(out.strip())
        try:
            yield tmp_file
        finally:
            cmd = [_RM_CMD, "-f", tmp_file]
            super().exec_command(" ".join(cmd))
