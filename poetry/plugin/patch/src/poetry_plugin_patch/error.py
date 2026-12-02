# Copyright 2026 Samvel Khalatyan. All rights reserved.
#
# Use of this source code is governed by a BSD-style
# license that can be found in the LICENSE file.

"""The exceptions for the patch plugin.

The errors derive from the PatchError.
"""

import pathlib


class PatchError(Exception):
    """Base exception to the poetry patch plugin errors."""


class AlreadyPatchedError(PatchError):
    """The package is already patched."""

    def __init__(self, package: str) -> None:
        """Initializes AlreadyPatchedError.

        Args:
            package: the package name.
        """
        super().__init__(f"package {package} is already patched")
        self.package = package


class CopyError(PatchError):
    """There was error copying package files."""

    def __init__(self, src: pathlib.Path, dst: pathlib.Path) -> None:
        """Initializes CopyError.

        Args:
            src: the source path.
            dst: the destination path.
        """
        super().__init__(f"failed to copy {src} to {dst}")
        self.src = src
        self.dst = dst


class EmptyDistributionRecordsError(PatchError):
    """Distribution has no records."""

    def __init__(self, package: str) -> None:
        """Initializes EmptyDistributionRecordsError.

        Args:
            package: the package name.
        """
        super().__init__(f"distribution {package} has empty records")
        self.package = package


class InvalidPatchError(PatchError):
    """The patch is invalid."""

    def __init__(self, patch: pathlib.Path, output: str) -> None:
        """Initializes InvalidPatchError.

        Args:
            patch: the patch path.
            output: combined standard error and output of the patch(1) run.
        """
        super().__init__(f"invalid patch {patch}\n{output}")
        self.patch = patch
        self.output = output


class InvalidSpecError(PatchError):
    """The patch spec is invalid."""

    def __init__(self, msg: str, spec: dict) -> None:
        """Initializes InvalidSpecError.

        Args:
            msg: an error description.
            spec: a patch spec from TOML configuration.
        """
        super().__init__(f"invalid spec: {msg}\n{spec}")
        self.spec = spec


class PackageNotFoundError(PatchError):
    """The package is not found."""

    def __init__(self, package: str) -> None:
        """Initializes PackageNotFoundError.

        Args:
            package: the package name.
        """
        super().__init__(f"package not found {package}")
        self.package = package


class PackagePatchError(PatchError):
    """Failed to apply patches to the package."""

    def __init__(self, package: str) -> None:
        """Initializes PackagePatchError.

        Args:
            package: the package name.
        """
        super().__init__(f"failed to patch {package}")
        self.package = package


class PatchNotFoundError(PatchError):
    """patch(1) is not available."""

    def __init__(self) -> None:
        """Initializes PatchNotFoundError."""
        super().__init__("patch(1) is not available")


class RemoveFolderError(PatchError):
    """Error removing a folder."""

    def __init__(self, path: pathlib.Path) -> None:
        """Initializes RemoveFolderError.

        Args:
            path: the folder path.
        """
        super().__init__(f"failed to remove the folder {path}")
        self.path = path


class UnlinkError(PatchError):
    """Error removing a file."""

    def __init__(self, file: pathlib.Path) -> None:
        """Initializes UnlinkError.

        Args:
            file: the file path.
        """
        super().__init__(f"failed to unlink the file {file}")
        self.file = file
