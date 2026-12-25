# Copyright 2026 Samvel Khalatyan. All rights reserved.
#
# Use of this source code is governed by a BSD-style
# license that can be found in the LICENSE file.

# ruff: noqa: D100 [undocumented-public-module]
# ruff: noqa: E402 [module-import-not-at-top-of-file

from __future__ import annotations

DOCUMENTATION = """
  name: jexec_over_ssh
  short_description: Run tasks using jexec on the remote host.
  description:
    - Run commands or put/fetch files to a jail on the remote host using jexec.
  options:
    jail_name:
      description:
        - Jail name to connect to.
      type: str
      required: true
      vars:
        - name: ansible_jexec_over_ssh_jail_name
    jail_user:
      description:
        - Jail user to run commands as using jexec(8) -U flag.
      type: str
      vars:
        - name: ansible_user
        - name: ansible_jexec_over_ssh_jail_user
    escalator:
      description:
        - Method used to escalate jexec(8) privileges.
      type: str
      choices: [doas, sudo]
      vars:
        - name: ansible_jexec_over_ssh_escalator
  author: Samvel Khalatyan
"""

EXAMPLES = """
  # Setup: a hostname foo.example.com runs a jail bar with hostname
  # bar.example.com.

  # Run ping module inside the jail using `doas jexec -U {{ ansible_user }}`
  - name: Example
    hosts: bar.example.com
    connection: lab.jail.jexec_over_ssh
    vars:
      ansible_ssh_host: foo.example.com
      ansible_jexec_over_ssh_jail_name: bar
      ansible_jexec_over_ssh_escalator: doas
    tasks:
      - name: Ping the jail
        ansible.builtin.ping:

  # Run ping module inside the jail with operator-user using
  # `doas jexec -U operator`
  - name: Example
    hosts: bar.example.com
    connection: lab.jail.jexec_over_ssh
    vars:
      ansible_ssh_host: foo.example.com
      ansible_jexec_over_ssh_jail_name: bar
      ansible_jexec_over_ssh_jail_user: operator
      ansible_jexec_over_ssh_escalator: doas
    tasks:
      - name: Ping the jail
        ansible.builtin.ping:

  # Same but using Ansible CLI:
  #   ansible foo.example.com \
  #       -c lab.jail.jexec_over_ssh \
  #       -e ansible_ssh_host=foo.example.com \
  #       -e ansible_jexec_over_ssh_jail_name=bar \
  #       -e ansible_jexec_over_ssh_escalator=doas \
  #       -m ping
"""

"""It provides access to a jail via a hosting node using ssh and jexec.

jexec_over_ssh connection plugin uses ssh(1) to connect to a remote host and
then runs jexec(8) to run commands in the jail.
"""

import dataclasses
import functools
import json
import os
import shlex
from typing import override

import yaml
from ansible.module_utils.common.text import converters
from ansible.plugins.connection import ssh

from ansible import errors


def _merge_doc_options(src: str, dst: str) -> str:
    """Merge documentation options from the source to destination.

    It uses `dict.update()` to merge documentation options from the source
    to destination.

    Args:
        src: source DOCUMENTATION.
        dst: destination DOCUMENTATION.

    Returns:
        Merged DOCUMENTATION.
    """
    src_doc = yaml.safe_load(src) or {}
    src_doc_opts = src_doc.get("options", {})

    dst_doc = yaml.safe_load(dst) or {}
    dst_doc_opts = dst_doc.get("options", {})

    dst_doc_opts.update(src_doc_opts)
    dst_doc["options"] = dst_doc_opts

    return yaml.safe_dump(dst_doc)


globals().update(
    DOCUMENTATION=_merge_doc_options(ssh.DOCUMENTATION, DOCUMENTATION)
)

# keep-sorted start
_CAT_CMD = "/bin/cat"
_DOAS_CMD = "/usr/local/bin/doas"
_JEXEC_CMD = "/usr/sbin/jexec"
_JLS_CMD = "/usr/sbin/jls"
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
        """Transfer a local in_path file to the out_path file in the jail.

        The file content goes through the standard input of a shell in the
        jail, so that the host never touches the jail file system and
        symlinks in the jail can't point it at host files.

        Args:
            in_path: local file to transfer.
            out_path: file in the jail to write.

        Returns:
            a tuple of the return code, stdout, and stderr of the write.

        Raises:
            AnsibleFileNotFound: in_path does not exist.
            AnsibleError: failed to write out_path in the jail.
        """
        self._display.vvv(
            f"{self.transport}: put {in_path} to {out_path}",
            host=f"{self.remote_host} {self.jail.name}",
        )
        try:
            with open(in_path, "rb") as f:
                data = f.read()
        except FileNotFoundError as e:
            raise errors.AnsibleFileNotFound(
                f"{self.transport}: file not found: {in_path}"
            ) from e
        dst = shlex.quote(out_path)
        # An empty in_data may leave stdin open, and cat(1) would wait on it.
        if data:
            rc, out, err = self.exec_command(
                f"{_CAT_CMD} > {dst}", in_data=data, sudoable=False
            )
        else:
            rc, out, err = self.exec_command(f": > {dst}", sudoable=False)
        if rc != os.EX_OK:
            raise errors.AnsibleError(
                f"{self.transport}: failed to put {in_path} to {out_path}: "
                f"{converters.to_text(err)}"
            )
        return rc, out, err

    @override
    def fetch_file(
        self, in_path: str, out_path: str
    ) -> tuple[int, bytes, bytes]:
        """Fetch the in_path file in the jail to the local out_path file.

        The file content comes from the standard output of a shell in the
        jail, see put_file().

        Args:
            in_path: file in the jail to fetch.
            out_path: local file to write.

        Returns:
            a tuple of the return code, stdout, and stderr of the read.

        Raises:
            AnsibleError: failed to read in_path in the jail.
        """
        self._display.vvv(
            f"{self.transport}: fetch {in_path} to {out_path}",
            host=f"{self.remote_host} {self.jail.name}",
        )
        src = shlex.quote(in_path)
        rc, out, err = self.exec_command(f"{_CAT_CMD} {src}", sudoable=False)
        if rc != os.EX_OK:
            raise errors.AnsibleError(
                f"{self.transport}: failed to fetch {in_path} to {out_path}: "
                f"{converters.to_text(err)}"
            )
        with open(out_path, "wb") as f:
            f.write(out)
        return rc, out, err
