# Copyright 2026 Samvel Khalatyan. All rights reserved.
#
# Use of this source code is governed by a BSD-style
# license that can be found in the LICENSE file.

import json
import pathlib

import pytest
from ansible.playbook import play_context
from ansible.plugins.connection import ssh
from ansible_collections.lab.jail.plugins.connection import jexec_over_ssh

from ansible import errors

_JLS_OUTPUT = json.dumps(
    {
        "__version": "2",
        "jail-information": {
            "jail": [
                {"jid": 1, "name": "foo", "path": "/jail/foo"},
            ]
        },
    }
)


class FakeSsh:
    """It replaces ssh.Connection.exec_command and records the commands."""

    def __init__(self, jls_rc: int = 0, jls_out: str = _JLS_OUTPUT) -> None:
        self.commands: list[str] = []
        self.in_data: list[bytes | None] = []
        self.jls_rc = jls_rc
        self.jls_out = jls_out
        self.rc = 0
        self.out = b""
        self.err = b""

    def exec_command(
        self,
        cmd: str,
        in_data: bytes | None = None,
        sudoable: bool = True,
    ) -> tuple[int, bytes, bytes]:
        if cmd.startswith("/usr/sbin/jls "):
            return self.jls_rc, self.jls_out.encode(), b""
        self.commands.append(cmd)
        self.in_data.append(in_data)
        return self.rc, self.out, self.err


@pytest.fixture
def fake_ssh(monkeypatch: pytest.MonkeyPatch) -> FakeSsh:
    fake = FakeSsh()
    monkeypatch.setattr(ssh.Connection, "exec_command", fake.exec_command)
    return fake


def new_connection(
    monkeypatch: pytest.MonkeyPatch, **options: str | None
) -> jexec_over_ssh.Connection:
    opts = {"host": "host", "jail_name": "foo"} | options
    conn = jexec_over_ssh.Connection(play_context.PlayContext(), None)
    monkeypatch.setattr(conn, "get_option", opts.get)
    return conn


@pytest.mark.parametrize(
    ("data", "want"),
    [
        pytest.param(
            {"jail-information": {"jail": []}},
            {"jail": []},
            id="unwrap jail-information",
        ),
        pytest.param(
            {"jid": 1, "name": "foo", "path": "/jail/foo"},
            jexec_over_ssh.Jail(name="foo", path="/jail/foo"),
            id="jail record",
        ),
        pytest.param(
            {"jid": 1, "name": "foo", "path": "/jail/foo", "host": "bar"},
            jexec_over_ssh.Jail(name="foo", path="/jail/foo"),
            id="jail record drops unknown keys",
        ),
        pytest.param(
            {"__version": "2"},
            {"__version": "2"},
            id="other dict",
        ),
    ],
)
def test_as_jail_list(data: dict, want: dict | jexec_over_ssh.Jail) -> None:
    got = jexec_over_ssh.as_jail_list(data)

    assert got == want


def test_parse_jls_output() -> None:
    got = jexec_over_ssh.Connection._parse_jls_output(_JLS_OUTPUT, "foo")

    assert got == jexec_over_ssh.Jail(name="foo", path="/jail/foo")


@pytest.mark.parametrize(
    ("out", "jail_name"),
    [
        pytest.param(_JLS_OUTPUT, "bar", id="other jail"),
        pytest.param(
            json.dumps({"__version": "2", "jail-information": {}}),
            "foo",
            id="no jails",
        ),
    ],
)
def test_parse_jls_output_not_found(out: str, jail_name: str) -> None:
    with pytest.raises(jexec_over_ssh.JailNotFoundError):
        jexec_over_ssh.Connection._parse_jls_output(out, jail_name)


def test_jail_jls_fails(
    monkeypatch: pytest.MonkeyPatch, fake_ssh: FakeSsh
) -> None:
    fake_ssh.jls_rc = 1
    conn = new_connection(monkeypatch)

    with pytest.raises(jexec_over_ssh.JailNotFoundError):
        conn.jail  # noqa: B018


@pytest.mark.parametrize(
    ("escalator", "want"),
    [
        pytest.param(jexec_over_ssh.Escalator(), ["ls", "-l"], id="none"),
        pytest.param(
            jexec_over_ssh.DoasEscalator(),
            ["/usr/local/bin/doas", "-n", "ls", "-l"],
            id="doas",
        ),
        pytest.param(
            jexec_over_ssh.SudoEscalator(),
            ["/usr/local/bin/sudo", "-n", "ls", "-l"],
            id="sudo",
        ),
    ],
)
def test_escalate(escalator: jexec_over_ssh.Escalator, want: list[str]) -> None:
    got = escalator.escalate(["ls", "-l"])

    assert got == want


@pytest.mark.parametrize(
    ("option", "want"),
    [
        pytest.param(None, jexec_over_ssh.Escalator, id="none"),
        pytest.param("doas", jexec_over_ssh.DoasEscalator, id="doas"),
        pytest.param("sudo", jexec_over_ssh.SudoEscalator, id="sudo"),
    ],
)
def test_escalator(
    monkeypatch: pytest.MonkeyPatch,
    option: str | None,
    want: type[jexec_over_ssh.Escalator],
) -> None:
    conn = new_connection(monkeypatch, escalator=option)

    got = conn.escalator

    assert type(got) is want


def test_escalator_unsupported(monkeypatch: pytest.MonkeyPatch) -> None:
    conn = new_connection(monkeypatch, escalator="su")

    with pytest.raises(errors.AnsibleError, match="unsupported escalator su"):
        conn.escalator  # noqa: B018


@pytest.mark.parametrize(
    ("options", "want"),
    [
        pytest.param({}, "/usr/sbin/jexec -l foo /bin/sh -c ls", id="default"),
        pytest.param(
            {"jail_user": "root"},
            "/usr/sbin/jexec -l foo /bin/sh -c ls",
            id="root user",
        ),
        pytest.param(
            {"jail_user": "operator"},
            "/usr/sbin/jexec -l -U operator foo /bin/sh -c ls",
            id="jail user",
        ),
        pytest.param(
            {"escalator": "doas"},
            "/usr/local/bin/doas -n /usr/sbin/jexec -l foo /bin/sh -c ls",
            id="doas",
        ),
        pytest.param(
            {"escalator": "sudo", "jail_user": "operator"},
            "/usr/local/bin/sudo -n "
            "/usr/sbin/jexec -l -U operator foo /bin/sh -c ls",
            id="sudo and jail user",
        ),
    ],
)
def test_exec_command(
    monkeypatch: pytest.MonkeyPatch,
    fake_ssh: FakeSsh,
    options: dict[str, str],
    want: str,
) -> None:
    conn = new_connection(monkeypatch, **options)

    conn.exec_command("ls")

    assert fake_ssh.commands[-1] == want


@pytest.mark.parametrize(
    ("cmd", "want"),
    [
        pytest.param(
            "echo a; echo b",
            "/usr/sbin/jexec -l foo /bin/sh -c 'echo a; echo b'",
            id="shell operator",
        ),
        pytest.param(
            "/bin/sh -c 'echo ~'",
            "/usr/sbin/jexec -l foo "
            "/bin/sh -c '/bin/sh -c '\"'\"'echo ~'\"'\"''",
            id="quoted command",
        ),
    ],
)
def test_exec_command_quotes(
    monkeypatch: pytest.MonkeyPatch, fake_ssh: FakeSsh, cmd: str, want: str
) -> None:
    conn = new_connection(monkeypatch)

    conn.exec_command(cmd)

    assert fake_ssh.commands[-1] == want


def test_exec_command_shell_executable(
    monkeypatch: pytest.MonkeyPatch, fake_ssh: FakeSsh
) -> None:
    conn = new_connection(monkeypatch)
    conn._play_context.executable = "/usr/local/bin/bash"

    conn.exec_command("ls")

    assert (
        fake_ssh.commands[-1]
        == "/usr/sbin/jexec -l foo /usr/local/bin/bash -c ls"
    )


@pytest.mark.parametrize(
    "executable",
    [
        pytest.param(None, id="none"),
        pytest.param("", id="empty"),
    ],
)
def test_shell_executable_not_set(
    monkeypatch: pytest.MonkeyPatch, executable: str | None
) -> None:
    conn = new_connection(monkeypatch)
    conn._play_context.executable = executable

    with pytest.raises(
        errors.AnsibleError, match="ansible_shell_executable is not set"
    ):
        conn.shell_executable  # noqa: B018


@pytest.mark.parametrize(
    ("data", "want_cmd", "want_in_data"),
    [
        pytest.param(
            b"hello",
            "/usr/sbin/jexec -l foo "
            "/bin/sh -c '/bin/cat > '\"'\"'/tmp/a b'\"'\"''",
            b"hello",
            id="content",
        ),
        pytest.param(
            b"",
            "/usr/sbin/jexec -l foo /bin/sh -c ': > '\"'\"'/tmp/a b'\"'\"''",
            None,
            id="empty",
        ),
    ],
)
def test_put_file(
    monkeypatch: pytest.MonkeyPatch,
    fake_ssh: FakeSsh,
    tmp_path: pathlib.Path,
    data: bytes,
    want_cmd: str,
    want_in_data: bytes | None,
) -> None:
    src = tmp_path / "src"
    src.write_bytes(data)
    conn = new_connection(monkeypatch)

    conn.put_file(str(src), "/tmp/a b")

    assert fake_ssh.commands == [want_cmd]
    assert fake_ssh.in_data == [want_in_data]


def test_put_file_not_found(
    monkeypatch: pytest.MonkeyPatch,
    fake_ssh: FakeSsh,
    tmp_path: pathlib.Path,
) -> None:
    conn = new_connection(monkeypatch)

    with pytest.raises(errors.AnsibleFileNotFound):
        conn.put_file(str(tmp_path / "missing"), "/tmp/a")

    assert fake_ssh.commands == []


def test_put_file_fails(
    monkeypatch: pytest.MonkeyPatch,
    fake_ssh: FakeSsh,
    tmp_path: pathlib.Path,
) -> None:
    src = tmp_path / "src"
    src.write_bytes(b"hello")
    fake_ssh.rc = 1
    fake_ssh.err = b"permission denied"
    conn = new_connection(monkeypatch)

    with pytest.raises(errors.AnsibleError, match="permission denied"):
        conn.put_file(str(src), "/tmp/a")


def test_fetch_file(
    monkeypatch: pytest.MonkeyPatch,
    fake_ssh: FakeSsh,
    tmp_path: pathlib.Path,
) -> None:
    dst = tmp_path / "dst"
    fake_ssh.out = b"hello"
    conn = new_connection(monkeypatch)

    conn.fetch_file("/tmp/a b", str(dst))

    assert fake_ssh.commands == [
        "/usr/sbin/jexec -l foo /bin/sh -c '/bin/cat '\"'\"'/tmp/a b'\"'\"''"
    ]
    assert dst.read_bytes() == b"hello"


def test_fetch_file_fails(
    monkeypatch: pytest.MonkeyPatch,
    fake_ssh: FakeSsh,
    tmp_path: pathlib.Path,
) -> None:
    dst = tmp_path / "dst"
    fake_ssh.rc = 1
    fake_ssh.err = b"no such file"
    conn = new_connection(monkeypatch)

    with pytest.raises(errors.AnsibleError, match="no such file"):
        conn.fetch_file("/tmp/a", str(dst))

    assert not dst.exists()
