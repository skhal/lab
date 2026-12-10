<!--
  Copyright 2026 Samvel Khalatyan. All rights reserved.

  Use of this source code is governed by a BSD-style
  license that can be found in the LICENSE file.
-->

# NAME

*ansible* - Ansible style guide

# DESCRIPTION

Ansible code lives under `ansible/`: projects, such as `ansible/lab/`, and
the `lab.*` collections under `ansible/collections/`. This document lists
the repository conventions. `ansible-lint` enforces most of the rest.

## Role names

Name a role after its domain and its job, e.g. `pki_ca`, `zfs_scrub`,
`zfs_service`. The name must be unique across all `lab.*` collections, even
when the domain repeats the collection name: `lab.zfs.zfs_service`, not
`lab.zfs.service`.

The role name is also the prefix of its variables: `zfs_service_*`, as
ansible-lint `var-naming[no-role-prefix]` requires. Ansible does not scope
variables by collection. Role defaults and vars share the play's namespace,
so two roles named `service` in different collections would both use the
`service_` prefix, and their variables would collide in a play that runs
both. A unique role name keeps the prefix unique.

- Use full words that the domain uses, e.g. `service` as in `service(8)`,
  not `svc`. Keep established abbreviations, e.g. `pkg`, `pki`, `dns`.
- Do not name a role after the domain alone, e.g. `lab.zfs.zfs`. Its
  `zfs_` prefix would cover the prefixes of the other roles in the domain:
  `zfs_scrub_x` could belong to `zfs` or to `zfs_scrub`.
- Do not skip `var-naming[no-role-prefix]` to keep a short role name: the
  collision comes back.
