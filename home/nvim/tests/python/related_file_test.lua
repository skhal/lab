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
	return setmetatable(
		{ name = name, failed = false, _tmpdir = nil, _cleanups = {} },
		T
	)
end

function T:tmpdir()
	if not self._tmpdir then
		self._tmpdir = vim.fn.tempname()
		self:cleanup(function()
			vim.fn.delete(self._tmpdir, "rf")
		end)
	end
	return self._tmpdir
end

function T:cleanup(fn)
	table.insert(self._cleanups, fn)
end

local function run_cleanups(t)
	for i = #t._cleanups, 1, -1 do
		pcall(t._cleanups[i])
	end
	t._cleanups = {}
end

function T:run(name, fn)
	-- Second parentheses keep only the string. Gsub's count leaks without them as
	-- a second argument.
	local t = T.new((name:gsub("%W", "_")))

	local ok, err = xpcall(fn, debug.traceback, t)
	if not ok then
		-- Do not use T:error() because err already includes the location.
		t.failed = true
		io.write(err, "\n")
	end

	if t.failed then
		self.failed = true
		io.write(("[FAIL] %s\n"):format(t.name))
	end

	run_cleanups(t)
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
				files = {
					"pyproject.toml",
					"src/pkg/a.py",
					"tests/pkg/a_test.py",
				},
				file = "src/pkg/a.py",
				want = "tests/pkg/a_test.py",
			},
			{
				name = "nonexistent test",
				files = { "pyproject.toml", "src/pkg/a.py" },
				file = "src/pkg/a.py",
				want = "tests/pkg/a_test.py",
			},
			{
				name = "nonexistent source",
				files = { "pyproject.toml" },
				file = "src/pkg/a.py",
				want = "tests/pkg/a_test.py",
			},
			{
				name = "test of test",
				files = {
					"pyproject.toml",
					"src/pkg/a.py",
					"tests/pkg/a_test.py",
				},
				file = "tests/pkg/a_test.py",
			},
			{
				name = "source under test",
				files = { "pyproject.toml", "tests/pkg/a.py" },
				file = "tests/pkg/a.py",
			},
			{
				name = "source in nested package",
				files = { "pyproject.toml", "src/pkg/sub/a.py" },
				file = "src/pkg/sub/a.py",
				want = "tests/pkg/sub/a_test.py",
			},
			{
				name = "source directly under src",
				files = { "pyproject.toml", "src/a.py" },
				file = "src/a.py",
				want = "tests/a_test.py",
			},
			{
				name = "package init",
				files = { "pyproject.toml", "src/pkg/__init__.py" },
				file = "src/pkg/__init__.py",
			},
			{
				name = "conftest under tests",
				files = { "pyproject.toml", "tests/conftest.py" },
				file = "tests/conftest.py",
			},
			{
				name = "conftest under src",
				files = { "pyproject.toml", "src/conftest.py" },
				file = "src/conftest.py",
			},
			{
				name = "source outside src",
				files = { "pyproject.toml", "setup.py" },
				file = "setup.py",
			},
			{
				name = "not a python file",
				files = { "pyproject.toml", "src/pkg/a.txt" },
				file = "src/pkg/a.txt",
			},
			{
				name = "no project root",
				files = { "src/pkg/a.py" },
				file = "src/pkg/a.py",
			},
		}
		for _, tc in ipairs(tests) do
			t:run(tc.name, function(t)
				for _, rel in ipairs(tc.files) do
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

	run_cleanups(t)

	if t.failed then
		os.exit(1)
	end
end

test_main(suite)
