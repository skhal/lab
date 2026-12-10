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

## Roles

A role is an aspect of the host: a function the host serves or a property
it has, like a skill of an AI agent. The `roles` list of a play describes
the host, not the steps to configure it:

```yaml
- name: Configure NUC
  hosts: nuc.lab.net
  roles:
    - role: lab.infra.pki_ca
    - role: lab.zfs.zfs_scrub
```

The play reads: `nuc.lab.net` is a PKI CA and has ZFS scrub. The tasks
inside a role are how the host gets there.

## Role names

Name a role with a noun that completes "the host is a ..." or "the host
has ...":

- *is* names a function: `ldap_server`, `pki_ca`.
- *has* names a property: `ntp`, `timezone`, `zfs_scrub`, `zfs_service`.

Do not name a role with a verb, e.g. `create` or `install`: an action
belongs in a module or a task. Read the name as a statement about the host
in `hosts`: a role that runs on a jail host and creates a jail says what
the jail host has; it does not say that the host is a jail.

A role covers a whole aspect, not one item of it. Keep the name singular,
take the items in a `<role>_spec` map keyed by the item name, and loop over
the map inside the role, e.g. `zfs_dataset` with `zfs_dataset_spec`. The
play stays a list of roles, without `include_role` and `loop`, and the spec
can live in the inventory or in the play. Pass a one-entry map to configure
a single item.

The name must be unique across all `lab.*` collections. Prefix it with its
domain, even when the domain repeats the collection name:
`lab.zfs.zfs_service`, not `lab.zfs.service`.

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
