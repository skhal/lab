# Copyright 2026 Samvel Khalatyan. All rights reserved.
#
# Use of this source code is governed by a BSD-style
# license that can be found in the LICENSE file.

"""Provides Go-style errors."""


class Error:
    """A printable error message.

    Use it to emulate primitive Go style error handling via returns. It lacks
    error wrapping for the sake of simplicity.
    """

    def __init__(self, msg: str) -> None:  # noqa: D107
        self._msg = msg

    def __str__(self) -> str:  # noqa: D105
        return self._msg
