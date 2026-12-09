# Copyright 2026 Samvel Khalatyan. All rights reserved.
#
# Use of this source code is governed by a BSD-style
# license that can be found in the LICENSE file.

import pytest

from poetry_plugin_patch import _error


def _chain() -> Exception:
    try:
        try:
            raise ValueError("inner")
        except ValueError as err:
            raise RuntimeError("outer") from err
    except RuntimeError as err:
        return err


@pytest.mark.parametrize(
    "err, want",
    [
        pytest.param(None, "", id="none"),
        pytest.param(ValueError("test error"), "test error", id="single"),
        pytest.param(_chain(), "outer\ninner", id="chain"),
    ],
)
def test_format_exc(err: BaseException | None, want: str) -> None:
    got = _error.format_exc(err)

    assert got == want
