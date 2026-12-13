# Copyright 2026 Samvel Khalatyan. All rights reserved.
#
# Use of this source code is governed by a BSD-style
# license that can be found in the LICENSE file.

"""Lab exceptions for Ansible plugins, modules, etc.

All errors derive from LabError.
"""


class LabError(Exception):
    """Base exception to the Lab errors.

    It has an optional result that can be attached to the module's error:

        try:
            ...
        except LabError as err:
            module.fail_json(msg=error_chain(err), **(err.result or {}))
    """

    def __init__(self, *args: object, result: dict | None = None) -> None:
        """Initialize LabError.

        Args:
            args: positional arguments for Exception.
            result: result for AnsibleModule.fail_json().
        """
        if result:
            _validate_result(result)

        super().__init__(*args)
        self._result = result

    @property
    def result(self) -> dict | None:
        """Return the attached result."""
        return self._result

    def set_result(self, result: dict) -> None:
        """Attach the result to the error.

        Args:
            result: result dictionary for AnsibleModule.fail_json().

        Raises:
            RuntimeError: attempt to overwrite the attached result.
            ValueError: the result has reserved keys.
        """
        if self._result is not None:
            raise RuntimeError(
                f"attempt to rewrite the result with {sorted(result)}"
            ) from self

        _validate_result(result, self)

        self._result = result


# Keys that fail_json() already takes as arguments in the modules' error
# reporting, e.g.:
#   module.fail_json(msg=error_chain(err), **(err.result or {}))
_RESERVED_KEYS = {"exception", "msg"}


def _validate_result(result: dict, cause: BaseException | None = None) -> None:
    """Ensure the result does not have reserved keys.

    Args:
        result: result to validate.
        cause: cause to chain the raised exception to.

    Raises:
        ValueError: the result includes reserved keys.
    """
    keys = _RESERVED_KEYS & result.keys()
    if keys:
        err = ValueError(f"result includes invalid keys {sorted(keys)}")
        if cause is not None:
            raise err from cause
        raise err


def error_chain(err: BaseException) -> str:
    """Format the error followed by the chain of its causes.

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
