<!--
  Copyright 2026 Samvel Khalatyan. All rights reserved.

  Use of this source code is governed by a BSD-style
  license that can be found in the LICENSE file.
-->

# NAME

*ansible* - Ansible style guide

# DESCRIPTION

Ansible code lives under `ansible/`. `lab.*` collections reside under
`ansible/collections/`, and projects in the other folders, e.g. `ansible/lab/`.

This document lists the repository conventions, and `ansible-lint` enforces
most of the rest.

## Role

A role is an aspect of the host. It is a function the host serves or a property
it has, e.g. `lab.general.pf` or `lab.zfs.zfs_scrub`.

**Noun**: name a role with a *noun* to complete one of the two sentences:

- *the host is a ...*: name a function - `ldap_server`, `pki_ca`.

- *the host has ...*: name a property - `ntp`, `timezone`, `zfs_scrub`.

Read it as a statement about the host:

- the host is an LDAP server.
- the host has ZFS scrub enabled.
- the host has a jail (not the host creates a jail).

Do not name a role with a verb such as `create`, `install`, etc. The host has a
jail; it does not create a jail.

The action belongs in a task or a module. These are steps to bring the host to
a desired state.

**Singular**: a role covers a whole aspect, not a single item. Keep the name
singular.

**Unique**: a role name must be unique across all `lab.*` collections. Prefix
it with its domain because Ansible does not scope variables by collection:
`lab.zfs.zfs_service`, not `lab.zfs.service`. The latter would cause a variable
collision with `lab.jail.service`.

Tips:

- Use full words that the domain uses, e.g. `service` as in `service(8)`,
  not `svc`. Keep established abbreviations, e.g. `pkg`, `pki`, `dns`.

- Do not name a role after the domain alone, e.g. `lab.zfs.zfs`. Its
  `zfs_` prefix would cover the prefixes of the other roles in the domain:
  `zfs_scrub_x` could belong to `zfs` or to `zfs_scrub`.

- Do not skip `var-naming[no-role-prefix]` to keep a short role name: the
  collision comes back.

## Composite role

A composite role brings a group of roles to the host. It only imports component
roles. It may have fixed variables on its `import_role` tasks, but has no
variables, handlers, or meta dependencies of its own.

Name composite roles with the `profile_` prefix instead of the domain name
prefix to visually separate the composite and component roles:
`lab.general.profile_base` instead of `lab.general.general_base`.

```console
% ls ./roles
moused
ntp
profile_base
```

## Play

A play describes the host, the properties it has or what it serves:

```yaml
- name: Configure NUC
  hosts: nuc.lab.net
  roles:
    - role: lab.infra.pki_ca
    - role: lab.zfs.zfs_scrub
```

It reads: `nuc.lab.net` is a PKI CA and has ZFS scrub.

The play lists the roles, without `loop` and `include_role`.

## Playbooks

The top-level playbook is `site.yml`. It configures the project's hosts by
importing individual playbooks from the `playbooks/` folder.

Every playbook describes what the host "is" or "has". Name it with a noun, e.g.
`playbooks/dns.yml` or `playbooks/pkg_cache.yml`. Use underscores to separate the
parts of the name.

Ad hoc playbooks are designed to be run manually to complete specific tasks.
Include the verb in these and keep them in a separate folder:
`playbooks/x/<verb>_<name>.yml`, e.g. `playbooks/x/upgrade_pkg.yml`.

## Tag

Tag imported playbooks with the playbook name:

```yaml
# file: site.yml
- name: Configure package caching server
  tags: pkg_cache
  ansible.builtin.import_playbook: playbooks/pkg_cache.yml
```

If a playbook has more than one play, tag each play `<playbook>-<play>`:

```yaml
# file: playbooks/pkg_cache.yml
- name: Generate certificate
  hosts: pkg.lab.net
  tags: pkg_cache-cert
  roles:
    - role: lab.infra.pki_cert
```

## Variables

Variables belong to roles. Tasks and templates use them.

List all variables in the role's `defaults/` with a short description in the
attached comment. Give variables meaningful default values if possible.

Define or override variables in the inventory or in the play.

**Prefix**: prefix variable names with the role name `<role>_`.

**Spec**: to make the role singular, place the items in `<role>_spec` and loop
over it in the tasks to process each item.

Use empty collections as default values.

**Undef**: use `role_var: "{{ undef(hint='...') }}"` to mark required variables,
such as `resolver_ip` (the `resolver` role must set a nameserver).

## Dependencies

Use `import_role` tasks instead of `meta/main.yml` dependencies.

```yaml
# roles/pf/tasks/main.yml
- name: Enable routing gateway
  ansible.builtin.import_role:
    name: lab.general.routing
  vars:
    routing_gateway_enable: true

- name: Enable PF log
  ansible.builtin.import_role:
    name: lab.general.pflog
  vars:
    pflog_enable: true
```

`meta/` is another flow, parallel to `tasks/`, and is easy to skip when
reviewing the role.

`import_role` shows where in the role's tasks the dependency runs.

Ansible also silently skips a repeated meta dependency if it has the same
parameters, whereas explicit imports don't.

## Handler

Component roles change configuration and other files in tasks, and use
handlers to restart services or reload the configuration.

If the change only takes effect at boot, leave the marker file
`/var/run/reboot-required` in a handler. Do not reboot the host in the role.

A playbook checks for the marker in a separate last play and reboots the host
when present. The marker automatically goes away because the system clears
`/var/run` at boot.

Roles that change the network, firewall, or privilege escalation can cut off
Ansible access to the host. Flush the handlers and check that Ansible still
connects with `wait_for_connection`, or escalates privileges with `ping` and
`become: true`. A failed check stops the play on that host, close to the change
that caused it.
