<!--
  Copyright 2026 Samvel Khalatyan. All rights reserved.

  Use of this source code is governed by a BSD-style
  license that can be found in the LICENSE file.
-->

# NAME

*lua* - Lua style guide

# DESCRIPTION

Lua code in the repository configures and extends Neovim: `home/nvim/` and
the plugins under `nvim/plugin/`. It follows the conventions of the Neovim
runtime (`runtime/lua/vim/*.lua`). This document lists them and the
repository choices on top. Tools enforce the layout, see *Tooling*.

## Tooling

The tools run in pre-commit and in CI (`lua_ci.yml`), which pins their
versions. Fix what they report instead of disabling checks.

- *Format*: `stylua` with `.stylua.toml`: tabs, 80 columns, double quotes.
  StyLua does not wrap comments and strings; keep them within 80 columns
  by hand, except for URLs.
- *Lint*: `selene --config .selene/selene.toml`. The `vim` standard library
  in `.selene/vim.yml` adds the `vim`, `bit`, and `jit` globals to Lua 5.1.
  Silence a
  finding on a statement with `-- selene: allow(<lint>)` only when the code
  is right, e.g. a callback that shadows `err`.
- *LSP*: `lua-language-server` with `.luarc.json`, which sets the LuaJIT
  runtime and adds the Neovim runtime to the workspace library.
- *Docs*: `check/lua-doc` checks that every public function and class of a
  module has a docstring, see *Docs*.
- *Type check*: `check/lua-typecheck` runs `lua-language-server --check`
  on the whole worktree with the same config. Warnings fail the check, e.g.
  a wrong number of arguments to a `vim` API function.
- *Test*: `check/lua-test` runs each test with headless Neovim, see
  *Tests*.

In Neovim, `<localleader>fc` and `=` format with StyLua through conform,
and LuaLS shows diagnostics while you type. selene runs only in
pre-commit and CI, not in the editor.

## Lua version

Neovim runs LuaJIT: Lua 5.1 with a few extensions. Write code for it, and do
not use features of later Lua versions:

- integer division `//` and the bitwise operators `&`, `|`, `~`, `<<`,
  `>>`; use `bit.band()`, `bit.bor()`, and so on from LuaJIT's `bit`
  module,
- the `<const>` and `<close>` attributes of local variables,
- the `utf8` library and integer subtypes (`math.type()`).

LuaLS checks code as LuaJIT. StyLua parses it as Lua 5.1, because the
FreeBSD package has no LuaJIT parser.

## Files

Start a new file from the `new.lua` skeleton in
`nvim/plugin/lab-skeleton/share/`. It has the license header.

## Modules

A module is a file under a `lua/` folder that `require()` loads. It builds a
table of public functions and returns it:

```lua
local M = {}

local function trim(s) -- private
	return (s:gsub("%s+$", ""))
end

function M.worktree_path() -- public
	...
end

return M
```

- Start from an empty `local M = {}` and add each function with a
  `function M.name()` statement. Do not define functions inside the table
  constructor `local M = { name = function() ... end }`: the new local `M`
  is not in scope inside the constructor, so a function there cannot call
  another one through `M`.
- Use the table constructor for data: option maps, lists, and config
  tables, e.g. `{ buffer = true }`.
- Scripts that Neovim runs instead of loading, such as `ftplugin/`,
  `after/`, and `plugin/` files, do not return a table. Write their helpers
  as `local function`.

## File layout

Order a file the way the Neovim runtime does:

1. the license header,
2. a `---` docstring that describes the module, if needed,
3. `require()` calls and local aliases, e.g. `local api = vim.api`,
4. classes of the data that flows through the whole module, e.g.
   `vim.Diagnostic` in `vim/diagnostic.lua`,
5. module-level locals and constants,
6. private functions,
7. `local M = {}`, the public functions, and `return M`.

Place a class that only one function uses, such as the function's `opts`,
right above that function, e.g. `vim.fs.find.Opts` above `M.find()` in
`vim/fs.lua`. Place a class that documents a table right above the table,
so LuaLS links the two, see *Classes*.

LuaLS class names are global to the workspace, so the order does not
affect type checking. It helps readers: the dependencies come first, then
the data, then the code.

Scripts, such as `ftplugin/` files, follow the same order without the
module table.

## Privacy

Lua has no access control. Keep private what callers do not need:

- Module helpers and state are `local` in the file and stay out of `M`.
  Public functions reach them as upvalues.
- Per-object fields and methods that must stay in the table start with an
  underscore, e.g. `self._cache`, as a hint to readers.

## Functions and methods

- Define module functions with a dot, `function M.name()`, and call them as
  `M.name()`.
- Define methods on objects with a colon, `function Class:name()`, and call
  them as `obj:name()`. The colon adds the implicit `self` parameter. Do not
  use a colon for module functions: a callback such as a keymap gets no
  arguments, so `self` would be `nil`.
- Return early on the cases a function does not handle, instead of
  wrapping the main path in `if ... else return end`, see the example
  below.
- Wrap a call in parentheses to keep only its first return value when you
  pass it on. `string.gsub()` returns the new string and the number of
  matches, so `vim.cmd.edit(f:gsub(...))` passes both. Write
  `vim.cmd.edit((f:gsub(...)))`.

```lua
local function test()
	local f = vim.api.nvim_buf_get_name(0)
	if not f:find("%.py$") then
		return
	end
	vim.cmd.edit((f:gsub("%.py$", "_test.py")))
end
```

## Classes

Build classes from a table and a metatable:

```lua
local Point = {}
Point.__index = Point

function Point.new(x, y)
	return setmetatable({ x = x, y = y }, Point)
end

function Point:len()
	return math.sqrt(self.x ^ 2 + self.y ^ 2)
end
```

The constructor is `Class.new()`, defined with a dot, because there is no
instance yet.

## Naming

- `snake_case` for variables, functions, methods, and module files, like
  the Neovim API: `config_get`, `worktree_path`.
- `PascalCase` for class tables: `LocationTree`.
- `UPPER_CASE` for constants.
- `M` for the module table.

## Docs

Document public functions, classes, and fields with docstrings, the way the
Neovim runtime does (`:help dev-lua-doc`). LuaLS shows them on hover and
completion.

- Write docstrings with `---` and LuaCATS annotations, see
  https://luals.github.io/wiki/annotations/. Use `--` for other comments,
  e.g. on private functions and in function bodies.
- Start with a one-line summary in the imperative mood, like the Python
  docstrings: "Get a git config value", not "Gets a git config value". Add a
  blank `---` line and details if needed. Markdown works.
- Document parameters with `---@param name type description` and results
  with `---@return type name description`. Mark optional parameters with
  `?`, e.g. `---@param opts? table`. Once a function has a `@param` or
  `@return`, document all of them: LuaLS `incomplete-signature-doc` enforces
  it.
- Start descriptions without "The" or "A" unless needed: "path to search",
  not "the path to search".
- Document a class table with `---@class Name` and its public fields with
  `---@field name type description`. If the description does not fit on
  the line, write it as `---` lines right above the field, after a blank
  `---` line, the way the Neovim runtime does, e.g. `vim.lsp.ClientConfig`
  in `vim/lsp/client.lua`. Do not wrap it onto indented lines after the
  field: LuaLS drops them from the field description. The example below
  has both forms.
- Mark deprecated functions with `---@deprecated`.
- `check/lua-doc` reports a public function without a `---` docstring right
  above it, and a class table without `---@class`. It checks modules, files
  under a `lua/` folder, and skips names that start with an underscore.
- Indent code samples by four spaces after `--- `, with a blank `---` line
  before them, see the example below. Markdown shows them as code blocks,
  and the indent sets them apart from the prose in the source. Keep the
  prose at one space after `---`: more indent turns it into code too.
- Do not put a tab after `---`: in Markdown, a tab-indented line is a code
  block, so hover shows prose as code. `check/lua-doc` reports such lines.
- Write in the active voice and keep it short: "Foo does X", not "X is done
  by Foo" (`:help dev-doc`).

Neovim writes docstring summaries in the present tense ("Gets"). The
repository uses the imperative mood in every language instead.

```lua
---@class Point
---@field x number horizontal position.
---@field y number vertical position.
---
--- Name to show next to the point on a plot, or nil to show the
--- coordinates instead.
---@field label? string
local Point = {}

--- Get a git config value.
---
--- Cache the value for the session. Use it to check the setup:
---
---     if M.config_get("user.name") == "" then
---     	vim.notify("set user.name", vim.log.levels.WARN)
---     end
---
---@param key string config key, e.g. `user.name`.
---@return string value config value.
function M.config_get(key)
```

## Errors

- Raise programming errors with `error()` or `assert()`.
- Report user-facing problems with `vim.notify()` and a log level instead
  of failing, e.g. a related file that does not exist.

## Neovim API

- Prefer `vim.fs`, `vim.uv`, and `vim.system()` over shelling out with
  `vim.fn.system()`.
- Use the buffer name, `vim.api.nvim_buf_get_name(0)`, for an absolute
  path instead of `vim.fn.expand("%")`, which depends on the working
  directory.
- Set keymaps in filetype plugins with `{ buffer = true }`.

## Tests

Test modules with logic, such as path mapping, not keymaps and options.

- Place a test under the project `tests/` folder and mirror the module path
  under `lua/`: `home/nvim/lua/go/related_file.lua` is tested in
  `home/nvim/tests/go/related_file_test.lua`. The `tests/` folder is not
  installed with the config.
- A test is a script that `nvim -l` runs with the project folder and its
  `tests/` folder in the runtimepath, so `require()` loads the module under
  test and the test helpers under `tests/lua/`. It fails by raising an
  error or exiting with a non-zero status, e.g. `os.exit(1)`.
- Write tests with the `testing` module in `home/nvim/tests/lua/`, modeled
  on Go's `testing` package. Collect test functions named `test_*` in a
  suite table and pass it to `testing.main()`, which runs them in name
  order and exits with status 1 on failure. A test function gets a test
  `t`: run subtests with `t:run(name, fn)` and report a failure with
  `t:error(msg)`, which adds the caller's file and line and keeps the test
  running.
- Log the test case with `t:log(msg)` at the start of the case, e.g.
  `t:log(("test case: %s"):format(vim.inspect(tc)))`. A test prints its log
  and error messages only if it fails, so the case shows once above the
  errors, however many checks fail.
- Prefer table-driven tests: a list of cases with a name, the input, and
  the expected result, each run as a subtest with `t:run()`. Describe the
  case fields with a `---@class` and annotate the list with `---@type`, so
  LuaLS checks every case. Report the result and the expected value, e.g.
  `got %s, want %s`.
- Name a test case class after the test file path, e.g.
  `go.related_file_test.TestCase` in `tests/go/related_file_test.lua`.
  LuaLS class names are global to the workspace, so a plain `TestCase` in
  two files merges into one class.
- Organize each test case in three blocks, separated by an empty line:
  arrange the context, act by calling the function under test, and assert
  the result. Do not label the blocks with comments.
- Create files in the folder from `t:tmpdir()`, which the test deletes when
  it ends, and register other cleanups with `t:cleanup(fn)`. Stub
  interactive APIs, e.g. `vim.ui.select`, to pick an item.
- Write test output with `t:log()` and `t:error()`, not `print()`: `print()`
  in `nvim -l` writes to stderr without the last newline, and its output
  shows for passing tests too.

```lua
local testing = require("testing")

local suite = {}

function suite.test_add(t)
	t:run("small numbers", function(t)
		local got = 1 + 2

		if got ~= 3 then
			t:error(("got %d, want 3"):format(got))
		end
	end)
end

testing.main(suite)
```

Run a single test by hand:

```console
% nvim --clean --headless --cmd "set rtp^=$PWD/home/nvim" \
    --cmd "set rtp^=$PWD/home/nvim/tests" \
    -l home/nvim/tests/python/related_file_test.lua
```
