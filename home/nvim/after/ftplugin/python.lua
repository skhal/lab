-- Copyright 2026 Samvel Khalatyan. All rights reserved.
--
-- Use of this source code is governed by a BSD-style
-- license that can be found in the LICENSE file.

--- @brief
--- Switch between Python source and test files. The test of path/a.py is
--- path/a_test.py in a parallel tests/ hierarchy.
---
--- Python project:
---   pyproject.toml
---   src/path/a.py
---   tests/path/a_test.py
---
--- Ansible project:
---   pytest.ini
---   path/a.py
---   tests/path/a_test.py
---
--- Ansible collection:
---   galaxy.yml
---   pytest.ini
---   path/a.py
---   tests/unit/path/a_test.py

local root_markers = { "galaxy.yml", "pytest.ini", "pyproject.toml" }

local skip_source = {
	["conftest.py"] = true,
	["__init__.py"] = true,
}

local function is_file(path)
	local stat = vim.uv.fs_stat(path)
	return stat ~= nil and stat.type == "file"
end

local function is_ansible_collection(path)
	return is_file(vim.fs.joinpath(path, "galaxy.yml"))
end

local function is_ansible_project(path)
	return is_file(vim.fs.joinpath(path, "pytest.ini"))
end

local function get_source_from_test(base, test, test_prefix, src_prefix)
	local relpath = vim.fs.relpath(base, test)
	if not relpath or not vim.startswith(relpath, test_prefix) then
		return nil
	end

	local src = relpath:sub(#test_prefix + 1):gsub("_test%.py$", ".py")
	src = vim.fs.joinpath(base, src_prefix, src)
	if not is_file(src) then
		return nil
	end

	return src
end

local function get_source(base, test)
	if is_ansible_collection(base) then
		return get_source_from_test(base, test, "tests/unit/", "")
	end

	if is_ansible_project(base) then
		return get_source_from_test(base, test, "tests/", "")
	end

	return get_source_from_test(base, test, "tests/", "src/")
end

--- Open the source of the Python test in the current buffer.
local function related_source()
	local test = vim.fn.expand("%")
	if not test:find("tests/.*_test%.py$") then
		return
	end

	local base = vim.fs.root(test, root_markers)
	if not base then
		return
	end

	local src = get_source(base, test)
	if not src then
		return
	end

	vim.cmd.edit(src)
end

--- Get the test of a Python source. The source must be under the source
--- prefix, and files under the test prefix are not sources.
---
--- It does not check that the test exists, so related_test() can open a new
--- one.
local function get_test_from_source(base, src, src_prefix, test_prefix)
	local relpath = vim.fs.relpath(base, src)
	if not relpath or not vim.startswith(relpath, src_prefix) then
		return nil
	end

	if vim.startswith(relpath, test_prefix) then
		-- skip a source file in the tests folder
		return nil
	end

	local test = relpath:sub(#src_prefix + 1):gsub("%.py$", "_test.py")
	return vim.fs.joinpath(base, test_prefix, test)
end

local function get_test(base, src)
	if is_ansible_collection(base) then
		return get_test_from_source(base, src, "", "tests/unit/")
	end

	if is_ansible_project(base) then
		return get_test_from_source(base, src, "", "tests/")
	end

	return get_test_from_source(base, src, "src/", "tests/")
end

--- Open the test of the Python source in the current buffer.
local function related_test()
	local src = vim.fn.expand("%")
	if
		not src:find("%.py$")
		or src:find("_test%.py$")
		or skip_source[vim.fs.basename(src)]
	then
		return
	end

	local base = vim.fs.root(src, root_markers)
	if not base then
		return
	end

	local test = get_test(base, src)
	if not test then
		return
	end

	if not is_file(test) then
		-- prepare folders for the new test
		vim.fn.mkdir(vim.fs.dirname(test), "p")
	end
	vim.cmd.edit(test)
end

vim.keymap.set("n", "<localleader>rs", related_source, { buffer = true })
vim.keymap.set("n", "<localleader>rt", related_test, { buffer = true })
