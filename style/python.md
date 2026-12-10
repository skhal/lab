<!--
  Copyright 2026 Samvel Khalatyan. All rights reserved.

  Use of this source code is governed by a BSD-style
  license that can be found in the LICENSE file.
-->

# NAME

*python* - Python style guide

# DESCRIPTION

Python code follows the
[Google Python Style Guide](https://google.github.io/styleguide/pyguide.html).
This document lists the repository choices on top of it: where the guide
leaves a choice open, and where the repository deviates. Tools enforce most
of it, see *Tooling*.

## Tooling

The tools run in pre-commit and in CI (`python_lint_ci.yml`). Fix what they
report instead of disabling checks.

- *Format*: `ruff format`, 80 columns, 4 spaces.
- *Lint*: `ruff check` with the rules in the root `pyproject.toml`. Every
  Python project uses this one config.
- *Type check*: `pyrefly check` in each project, see *Projects*.
- *Test*: `pytest` in each package with pytest config.

The root `pyproject.toml` pins `ruff` and `pyrefly` for CI in the optional
`lint` group. Local development uses the system packages (pkg(8), Homebrew).

## Python version

Poetry manages the development environment of each project with Python
3.15. The lowest supported version is in `requires-python`, currently 3.14. Use
the modern syntax it allows: `X | None`, built-in generics (`list[str]`),
`match`. Python 3.14 evaluates annotations lazily, so
`from __future__ import annotations` and quoted forward references are not
needed.

Annotations in a class body can see the class attributes. Do not shadow a
built-in with a method name, or annotate with `builtins.list[str]` when you
must, e.g. a `list()` method.

Exception: code that runs on Ansible managed hosts, see *Ansible*.

## Imports

Use `import` statements for packages and modules only, not for individual
classes, functions, or constants, as the Google guide says. The call site
then shows where a name comes from:

```python
from ansible.module_utils import basic

module = basic.AnsibleModule(argument_spec={})
```

The only exceptions are the typing modules: import names from `typing`,
`collections.abc`, and `typing_extensions` directly.

Ruff sorts the imports.

## Docstrings

Follow the Google docstring convention (`pydocstyle` with
`convention = "google"`):

- Every module, public class, function, and method has a docstring.
- Write the summary line of a function or method in the imperative mood,
  as PEP 257 and most open-source projects do: "Return the jail name", not
  "Returns the jail name", and "Initialize Cloner" in `__init__`. The
  Google guide allows either; Ruff `D401` enforces the imperative mood.
- Document constructor arguments in an `Args:` section of `__init__`, not of
  the class: editors show the `__init__` docstring while you type a call.
- A one-line docstring is fine for a simple function. Otherwise, the
  `Returns:`, `Yields:`, and `Raises:` sections must match the code (Ruff
  `DOC` rules).
- List in `Raises:` every exception a caller may see, including exceptions
  propagated from callees.
- Order the sections as the Google guide lists them: `Args:`, `Returns:` or
  `Yields:`, then `Raises:`. No tool checks the order.

Tests do not need docstrings.

## Errors

Raise exceptions; do not return error values. Each package defines a base
exception, e.g. `LabError`, and specific exceptions derive from it. Name
exceptions with an `Error` suffix.

## Naming

Google naming rules apply. In addition:

- Enum members use `ALL_CAPS`, like other constants.
- Use `functools.cached_property` for lazily computed attributes instead of
  hand-written caching.

## Tests

- Name test files `*_test.py` after the module they test.
- Place tests under the package `tests/` folder and follow the source folder
  hierarchy below it, so the path to a test mirrors the path to its module:
  - `src/poetry_plugin_patch/spec.py` is tested in
    `tests/poetry_plugin_patch/spec_test.py`,
  - `roles/jail_skel/library/zfs_create.py` is tested in
    `tests/roles/jail_skel/library/zfs_create_test.py`.

  Ansible collections use `tests/unit/` as the root, as `ansible-test`
  expects, e.g. `plugins/module_utils/error.py` is tested in
  `tests/unit/plugins/module_utils/error_test.py`.
- Prefer table-driven tests with `pytest.mark.parametrize`.
- Use `pyfakefs` to fake the file system.
- Report coverage with `pytest-cov` in the pytest config of each package:
  `--cov` for each source folder and `--cov-report=term-missing`. The goal
  is 80% per package, like Go. Once a package reaches it, add
  `--cov-fail-under=80` so that pre-commit and CI fail when coverage drops.

## Projects

Each Python project has its own `pyproject.toml` and Poetry environment.
Start a new one from the `pyproject.toml` skeleton (`new_pyproject.toml`). It
has:

- `requires-python` with the lowest supported version,
- a `[tool.pyrefly]` section with `python-version` matching
  `requires-python`; add `project-includes` and `search-path` as needed,
- pytest config, so pre-commit runs the tests,
- no `[tool.ruff]`, so Ruff uses the root config.

`make -C home` bootstraps the environment of every project.

## Ansible

Ansible modules (`library/`) and `module_utils` run on the managed hosts, not
on the controller. The managed hosts, including jails, run FreeBSD's default
`python3` package (`ansible_python_interpreter: /usr/local/bin/python3`),
currently Python 3.12, with Python libraries from packages, e.g.
`py312-cryptography`. Module code targets that version: it keeps
`from __future__ import annotations` and avoids newer language and library
features. Module tests run on the controller and keep the same import for
consistency.

pre-commit and CI enforce the version: Ruff targets it for these files
(`per-file-target-version`), and `check/py-typecheck-hosts` runs pyrefly with
it, in addition to the regular checks with `requires-python`.

Report errors from a module `main()` with `LabError` and `error_chain`.
