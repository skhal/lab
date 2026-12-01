# Copyright 2026 Samvel Khalatyan. All rights reserved.
#
# Use of this source code is governed by a BSD-style
# license that can be found in the LICENSE file.

from __future__ import annotations

from ansible_collections.lab.general.plugins.module_utils.error import (
    LabError,
    error_chain,
)


def test_error_chain_single_error():
    err = LabError("top")

    assert error_chain(err) == "top"


def test_error_chain_follows_cause():
    try:
        try:
            raise OSError("root")
        except OSError as root:
            raise ValueError("middle") from root
    except ValueError as middle:
        err = LabError("top")
        err.__cause__ = middle

    assert error_chain(err) == "top\nmiddle\nroot"


def test_error_chain_ignores_context():
    try:
        try:
            raise OSError("context")
        except OSError:
            raise LabError("top")  # noqa: B904
    except LabError as top:
        err = top

    assert err.__context__ is not None
    assert error_chain(err) == "top"
