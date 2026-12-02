<!--
  Copyright 2026 Samvel Khalatyan. All rights reserved.

  Use of this source code is governed by a BSD-style
  license that can be found in the LICENSE file.
-->

# NAME

**home** - user environment: dotfiles, Neovim, and development tools.

# DESCRIPTION

`home` installs the user environment into `$HOME`:

- dotfiles: `~/.tcshrc`, `~/.tmux.conf`, `~/.gitconfig`, and `~/.tcshrc.d`,
- Neovim configuration and plugins in `~/.config/nvim`,
- Go, Rust, and Node.js tools listed in `go/bin`, `rust`, and `npm`,
- Poetry and the environments of the Python projects, and the Ansible
  collections,
- Homebrew packages from `brew/Brewfile` on macOS.

Ansible installs the system packages on FreeBSD, see
[`dev.yml`](../ansible/lab/playbooks/vars/dev.yml).

## Install

The Makefiles use bmake(1). Run it from the repository root:

```console
% make install
```

On macOS, `make` is GNU make. Install bmake with Homebrew first and run it
instead:

```console
% brew install bmake
% bmake install
```

`make install` installs only what is missing: a second run does nothing. It
does not update installed tools, plugins, or environments.

# SEE ALSO

- [FreeBSD development setup](../infra/doc/dev/freebsd.md)
