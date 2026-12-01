# Copyright 2026 Samvel Khalatyan. All rights reserved.
#
# Use of this source code is governed by a BSD-style
# license that can be found in the LICENSE file.

"""Bootstraps pkg(7) at a root path.

pkg_bootstrap prepares a new root path for pkg(7) in the following steps:

- copy public keys for canonical repositories.
- install requested packages.
"""

from __future__ import annotations

import filecmp
import os
import shutil
import traceback
from typing import Any, NoReturn, cast

from ansible.module_utils.basic import AnsibleModule
from ansible_collections.lab.general.plugins.module_utils.error import (
    LabError,
    error_chain,
)
from ansible_collections.lab.general.plugins.module_utils.runner import Runner


class BootstrapError(LabError):
    """Bootstrap failed."""


class InstallError(LabError):
    """Install failed."""


class PKG:
    """PKG bootstraps pkg(8) at jail's rootdir.

    It copies the keys and installs packages.

    Args:
        runner: a callable that knows how to run commands whether Ansible runs
                in the check mode.
    """

    _KEYS_PATH = "/usr/share/keys"

    _PKG_CMD = "/usr/sbin/pkg"

    def __init__(self, runner: Runner) -> None:  # noqa: D107
        self._runner = runner
        self._installed_packages: list[str] = []
        self._changed = False
        self._diff: list[dict[str, Any]] = []

    @property
    def installed_packages(self) -> list[str]:
        """List of installed packages."""
        return self._installed_packages

    @property
    def changed(self) -> bool:
        """True if the installed packages changed."""
        return self._changed

    @property
    def diff(self) -> list[dict[str, Any]]:
        """Changes in installed packages."""
        return self._diff

    def bootstrap(self, rootdir: str) -> None:
        """Prepares the rootdir to run pkg.

        Raises:
            BootstrapError: the pkg keys directory is missing, or listing or
                copying the keys fails.
        """
        _, _, tail = os.path.splitroot(PKG._KEYS_PATH)
        dest = os.path.join(rootdir, tail)

        # it is expected that the source has keys path. pkg(8) can't bootstrap
        # without keys. Fail loud if that's the case
        if not os.path.isdir(PKG._KEYS_PATH):
            raise BootstrapError(
                f"pkg keys directory not found: {PKG._KEYS_PATH}"
            )

        try:
            files = self._stale_files(PKG._KEYS_PATH, dest)
        except OSError as err:
            raise BootstrapError("failed to detect stale files") from err
        if not files:
            return

        if not self._runner.check_mode:
            try:
                for src, dst, _ in files:
                    os.makedirs(os.path.dirname(dst), mode=0o755, exist_ok=True)
                    shutil.copy2(src, dst)
            except OSError as err:
                raise BootstrapError("failed to copy keys") from err

        self._changed = True
        self._diff.extend(
            {
                "before_header": dst,
                "before": dict(state=state),
                "after_header": dst,
                "after": dict(state="present"),
            }
            for _, dst, state in files
        )

    @staticmethod
    def _stale_files(
        src_root: str, dest_root: str
    ) -> list[tuple[str, str, str]]:
        """Lists files that are missing or differ in dest_root.

        Returns:
            Tuples of (source, destination, state), where state is the current
            state of the destination: absent or outdated.
        """
        files = []

        def onerror(err: OSError) -> NoReturn:
            raise err

        for dirpath, _, filenames in os.walk(src_root, onerror=onerror):
            relpath = os.path.relpath(dirpath, src_root)
            for name in sorted(filenames):
                src = os.path.join(dirpath, name)
                dst = os.path.normpath(os.path.join(dest_root, relpath, name))
                if not os.path.exists(dst):
                    files.append((src, dst, "absent"))
                elif not filecmp.cmp(src, dst, shallow=False):
                    files.append((src, dst, "outdated"))

        return files

    def install(self, packages: list[str], *, rootdir: str) -> None:
        """Installs packages.

        Raises:
            InstallError: pkg query or pkg install fails.
        """
        if not packages:
            return

        missing_packages = self._filter_missing_packages(rootdir, packages)
        if not missing_packages:
            return

        self._install_packages(missing_packages, rootdir)

        self._installed_packages = missing_packages
        self._changed = True
        self._diff.extend(
            {
                "before_header": p,
                "before": dict(state="absent"),
                "after_header": p,
                "after": dict(state="present"),
            }
            for p in self._installed_packages
        )

    def _filter_missing_packages(
        self, rootdir: str, packages: list[str]
    ) -> list[str]:
        if not os.path.exists(rootdir):
            return packages

        # Get a list of installed package names.
        cmd = [PKG._PKG_CMD, "--rootdir", rootdir, "query", "%n"]

        rc, stdout, stderr = self._runner.run_command(cmd)
        if rc != os.EX_OK:
            raise InstallError(f"failed to query pkg\n{stderr.strip()}")

        installed_packages = set(stdout.splitlines())
        if not installed_packages:
            return packages

        # The requested package will get through if it includes the package
        # version.
        missing_packages = list(set(packages) - installed_packages)
        missing_packages.sort()

        return missing_packages

    def _install_packages(self, packages: list[str], rootdir: str) -> None:
        if self._runner.check_mode:
            return

        cmd = [
            PKG._PKG_CMD,
            "--rootdir",
            rootdir,
            "install",
            "--yes",
            *packages,
        ]

        rc, _, stderr = self._runner.run_command(cmd)
        if rc != os.EX_OK:
            raise InstallError(
                f"failed to install packages: {' '.join(packages)}"
                f"\n{stderr.strip()}"
            )


def run(module: AnsibleModule) -> dict:
    """Runs the module."""
    path = module.params["path"]
    packages = module.params["packages"]

    pkg = PKG(cast(Runner, module))
    pkg.bootstrap(path)
    pkg.install(packages, rootdir=path)

    return dict(
        path=path,
        packages=pkg.installed_packages,
        changed=pkg.changed,
        diff=pkg.diff,
    )


def main() -> None:
    """Module's entry point."""
    module = AnsibleModule(
        argument_spec=dict(
            path=dict(type="str", required=True),
            packages=dict(type="list", required=True),
        ),
        supports_check_mode=True,
    )

    try:
        res = run(module)
        module.exit_json(**res)
    except LabError as err:
        module.fail_json(msg=error_chain(err))
    except Exception:
        module.fail_json(msg=traceback.format_exc())


if __name__ == "__main__":
    main()
