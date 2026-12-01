# Copyright 2026 Samvel Khalatyan. All rights reserved.
#
# Use of this source code is governed by a BSD-style
# license that can be found in the LICENSE file.

"""Pytest configuration for the lab.general collection."""

import pathlib
import sys

# Ansible resolves ansible_collections.* from collections_path (see
# ansible.cfg). Mirror that for pytest: add the folder that holds
# ansible_collections/lab/general.
sys.path.insert(0, str(pathlib.Path(__file__).parents[3]))
