# Copyright 2026 Samvel Khalatyan. All rights reserved.
#
# Use of this source code is governed by a BSD-style
# license that can be found in the LICENSE file.

"""Lab exceptions for Ansible plugins, modules, etc.

All errors derive from LabError.
"""


class LabError(Exception):
    """Base exception to the Lab errors."""


def error_chain(err: BaseException) -> str:
    """Formats the error followed by the chain of its causes.

    It follows only the explicit causes set with `raise ... from cause`
    (__cause__). It ignores the implicit context of an exception raised while
    handling another one (__context__).

    Args:
        err: the error to format.

    Returns:
        The messages of the error and its causes, one per line.
    """
    lines = []
    cause: BaseException | None = err
    while cause is not None:
        lines.append(str(cause))
        cause = cause.__cause__
    return "\n".join(lines)
