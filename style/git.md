<!--
  Copyright 2026 Samvel Khalatyan. All rights reserved.

  Use of this source code is governed by a BSD-style
  license that can be found in the LICENSE file.
-->

# NAME

*git* - git commit style guide

# DESCRIPTION

A commit message explains why the change exists and points to its issue.
The diff already shows what changed line by line.

## Format

```
area: subject

body

Tested locally:

  % command
  result

Issue #N
```

Wrap every line at 80 characters.

## Subject

- Start with the *area*: the shortest path or name that locates the change,
  such as `ansible/lab`, `roles/jail`, `poetry/plugin/patch`, `ci`, or
  `python` for a change across Python projects.
- Write the subject in the imperative mood, lowercase, without a trailing
  period: `roles/jail: update jail config params`, not
  `roles/jail: Updated jail config params.`

The subject completes the sentence "this commit will ...".

## Body

Explain why in one or two sentences, then what changed. Keep it short and
leave out what the diff makes obvious.

## Tested locally

Show how the change was tested: the command, kept simple, and its short
result. Indent both by 2 spaces and prefix the command with a `% ` prompt:

```
Tested locally:

  % cd ansible/lab && poetry run pytest
  57 passed
```

Leave the section out when there is nothing to run, e.g. a typo fix in docs.

## Issue

Every commit references an issue on its own line. The `check-issue` hook
rejects a message without one.

- `Fix #N` closes the issue when the commit reaches `main`. Use `Fix`, not
  `Fixes`.
- `Issue #N` references an issue that stays open, e.g. one commit of
  several.
- `NO_ISSUE` marks a change without an issue. Add a reason after a colon
  when it helps: `NO_ISSUE: fix typo`.

## Example

```
python: enforce imperative mood in docstrings

Most open-source Python projects and PEP 257 write the docstring summary
in the imperative mood. Enable Ruff D401, which the google convention
turns off, convert the existing docstrings, and document the rule in
style/python.md.

Tested locally:

  % pre-commit run --files $(git diff --cached --name-only)
  Python lint...............................................Passed
  Python test...............................................Passed

Fix #758
```

## Workflow

- Stage files explicitly; do not use `git add -A`.
- If a hook fails, fix the cause and commit again. Never use
  `--no-verify`.
