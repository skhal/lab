-- Copyright 2026 Samvel Khalatyan. All rights reserved.
--
-- Use of this source code is governed by a BSD-style
-- license that can be found in the LICENSE file.

--# selene: allow(shadowing)
---@diagnostic disable: redefined-local

local related_file = require("python.related_file")

local T = {}
T.__index = T

function T.new(name)
	return setmetatable({ name = name, _tmpdir = nil, failed = false }, T)
end

function T:tmpdir()
	if not self._tmpdir then
		self._tmpdir = vim.fn.tempname()
	end
	return self._tmpdir
end

function T:clean()
	if not self._tmpdir then
		return
	end
	vim.fn.delete(self._tmpdir, "rf")
end

function T:run(name, fn)
	local t = T.new(name:gsub("%W", "_"))

	local ok, err = xpcall(fn, debug.traceback, t)
	if not ok then
		t:error(err)
	end

	if t.failed then
		io.write(("[FAIL] %s\n"):format(t.name))
		self.failed = true
	end

	t:clean()
end

function T:error(msg)
	self.failed = true
	local info = debug.getinfo(2, "Sl")
	io.write(("%s:%d: %s\n"):format(info.short_src, info.currentline, msg))
end

local function touch(tmpdir, relpath)
	local path = vim.fs.joinpath(tmpdir, relpath)
	vim.fn.mkdir(vim.fs.dirname(path), "p")
	vim.fn.writefile({}, path)
end

local suite = {}

function suite.test_related_file_test_of(t)
	t:run("python project", function(t)
		-- Test cases
		local tests = {
			{
				name = "test exists",
				file = "py/src/pkg/a.py",
				want = "py/tests/pkg/a_test.py",
			},
			{
				name = "nonexistent test",
				file = "py/src/pkg/b.py",
				want = "py/tests/pkg/b_test.py",
			},
			{
				name = "nonexistent source",
				file = "py/src/pkg/c.py",
				want = "py/tests/pkg/c_test.py",
			},
			{
				name = "test of test",
				file = "py/tests/pkg/a_test.py",
			},
			{
				name = "source under test",
				file = "py/tests/pkg/z.py",
			},
			{
				name = "source in nested package",
				file = "py/src/pkg/sub/d.py",
				want = "py/tests/pkg/sub/d_test.py",
			},
			{
				name = "source directly under src",
				file = "py/src/top.py",
				want = "py/tests/top_test.py",
			},
			{
				name = "package init",
				file = "py/src/pkg/__init__.py",
			},
			{
				name = "conftest under tests",
				file = "py/tests/conftest.py",
			},
			{
				name = "conftest under src",
				file = "py/src/conftest.py",
			},
			{
				name = "source outside src",
				file = "py/setup.py",
			},
			{
				name = "not a python file",
				file = "py/src/pkg/a.txt",
			},
			{
				name = "no project root",
				file = "loose/a.py",
			},
		}
		for _, tc in ipairs(tests) do
			t:run(tc.name, function(t)
				for _, rel in ipairs({
					"loose/a.py",
					"py/pyproject.toml",
					"py/setup.py",
					"py/src/conftest.py",
					"py/src/pkg/__init__.py",
					"py/src/pkg/a.py",
					"py/src/pkg/a.txt",
					"py/src/pkg/b.py",
					"py/src/pkg/sub/d.py",
					"py/src/top.py",
					"py/tests/conftest.py",
					"py/tests/pkg/a_test.py",
					"py/tests/pkg/z.py",
				}) do
					touch(t:tmpdir(), rel)
				end
				local file = vim.fs.joinpath(t:tmpdir(), tc.file)
				local want = tc.want and vim.fs.joinpath(t:tmpdir(), tc.want)

				local got = related_file.test_of(file)

				if got ~= want then
					t:error(("got %s, want %s"):format(got, want))
				end
			end)
		end
	end) -- python project
end

local function test_main(suite)
	local t = T.new("main")
	local names = vim.tbl_keys(suite)
	table.sort(names)

	for _, name in ipairs(names) do
		if name:find("^test_") then
			t:run(name, suite[name])
		end
	end

	t:clean()
	return t.failed
end

if test_main(suite) then
	os.exit(1)
end
