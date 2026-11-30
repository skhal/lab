# Copyright 2026 Samvel Khalatyan. All rights reserved.
#
# Use of this source code is governed by a BSD-style
# license that can be found in the LICENSE file.

"""Lab exceptions for Ansible plugins, modules, etc.

All errors derive from LabError.
"""


class LabError(Exception):
    """Base exception to the Lab errors."""
