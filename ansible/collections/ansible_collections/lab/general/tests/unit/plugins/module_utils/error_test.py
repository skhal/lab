# Copyright 2026 Samvel Khalatyan. All rights reserved.
#
# Use of this source code is governed by a BSD-style
# license that can be found in the LICENSE file.

from __future__ import annotations

from ansible_collections.lab.general.plugins.module_utils import error


def test_error_chain_single_error():
    err = error.LabError("top")

    assert error.error_chain(err) == "top"


def test_error_chain_follows_cause():
    try:
        try:
            raise OSError("root")
        except OSError as root:
            raise ValueError("middle") from root
    except ValueError as middle:
        err = error.LabError("top")
        err.__cause__ = middle

    assert error.error_chain(err) == "top\nmiddle\nroot"


def test_error_chain_ignores_context():
    try:
        try:
            raise OSError("context")
        except OSError:
            raise error.LabError("top")  # noqa: B904
    except error.LabError as top:
        err = top

    assert err.__context__ is not None
    assert error.error_chain(err) == "top"
