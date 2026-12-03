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

--- Test case.
---
---@class TestCase
---@field name string case name.
---@field files string[] files to create, relative to the temporary folder.
---@field file string file to pass to the function under test.
---@field want? string expected file, nil if none.

--- Run a test case. Create files under temporary folder, run the function under
--- test, and verify expectations.
---
---@param t table test.
---@param tc TestCase test case.
---@param fn fun(path: string): string? function under test
local function run_test_case(t, tc, fn)
	for _, rel in ipairs(tc.files) do
		touch(t:tmpdir(), rel)
	end
	local file = vim.fs.joinpath(t:tmpdir(), tc.file)
	local want = tc.want and vim.fs.joinpath(t:tmpdir(), tc.want)

	local got = fn(file)

	if got ~= want then
		t:error(
			("got %s, want %s\n%s"):format(
				got and vim.fs.relpath(t:tmpdir(), got) or got,
				want and vim.fs.relpath(t:tmpdir(), want) or want,
				vim.inspect(tc)
			)
		)
	end
end

local function test_python_project_test_of(t)
	---@type TestCase[]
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
			run_test_case(t, tc, related_file.test_of)
		end)
	end
end

local function test_python_project_source_of(t)
	local tests = {
		{
			name = "source exists",
			files = {
				"pyproject.toml",
				"src/pkg/a.py",
				"tests/pkg/a_test.py",
			},
			file = "tests/pkg/a_test.py",
			want = "src/pkg/a.py",
		},
		{
			name = "nonexistent test",
			files = { "pyproject.toml", "src/pkg/a.py" },
			file = "tests/pkg/a_test.py",
			want = "src/pkg/a.py",
		},
		{
			name = "nonexistent source",
			files = { "pyproject.toml", "tests/pkg/a_test.py" },
			file = "tests/pkg/a_test.py",
		},
		{
			name = "source of source",
			files = {
				"pyproject.toml",
				"src/pkg/a.py",
				"tests/pkg/a_test.py",
			},
			file = "src/pkg/a.py",
		},
		{
			name = "test in nested package",
			files = {
				"pyproject.toml",
				"src/pkg/sub/a.py",
				"tests/pkg/sub/a_test.py",
			},
			file = "tests/pkg/sub/a_test.py",
			want = "src/pkg/sub/a.py",
		},
		{
			name = "test directly under tests",
			files = { "pyproject.toml", "src/a.py", "tests/a_test.py" },
			file = "tests/a_test.py",
			want = "src/a.py",
		},
		{
			name = "test outside tests",
			files = { "pyproject.toml", "src/pkg/a.py", "src/pkg/a_test.py" },
			file = "src/pkg/a_test.py",
		},
		{
			name = "test under folder ending with tests",
			files = {
				"pyproject.toml",
				"src/pkg/a.py",
				"mytests/pkg/a_test.py",
			},
			file = "mytests/pkg/a_test.py",
		},
		{
			name = "source outside src",
			files = { "pyproject.toml", "pkg/a.py", "tests/pkg/a_test.py" },
			file = "tests/pkg/a_test.py",
		},
		{
			name = "conftest",
			files = { "pyproject.toml", "tests/conftest.py" },
			file = "tests/conftest.py",
		},
		{
			name = "test helper",
			files = { "pyproject.toml", "src/pkg/a.py", "tests/pkg/a.py" },
			file = "tests/pkg/a.py",
		},
		{
			name = "no project root",
			files = { "src/pkg/a.py", "tests/pkg/a_test.py" },
			file = "tests/pkg/a_test.py",
		},
	}
	for _, tc in ipairs(tests) do
		t:run(tc.name, function(t)
			run_test_case(t, tc, related_file.source_of)
		end)
	end
end

local function test_ansible_project_test_of(t)
	---@type TestCase[]
	local tests = {
		{
			name = "test exists",
			files = {
				"pytest.ini",
				"plugins/filter/a.py",
				"tests/plugins/filter/a_test.py",
			},
			file = "plugins/filter/a.py",
			want = "tests/plugins/filter/a_test.py",
		},
		{
			name = "nonexistent test",
			files = { "pytest.ini", "plugins/filter/a.py" },
			file = "plugins/filter/a.py",
			want = "tests/plugins/filter/a_test.py",
		},
		{
			name = "source directly under root",
			files = { "pytest.ini", "a.py" },
			file = "a.py",
			want = "tests/a_test.py",
		},
		{
			name = "source under src",
			files = { "pytest.ini", "src/a.py" },
			file = "src/a.py",
			want = "tests/src/a_test.py",
		},
		{
			name = "test of test",
			files = {
				"pytest.ini",
				"plugins/filter/a.py",
				"tests/plugins/filter/a_test.py",
			},
			file = "tests/plugins/filter/a_test.py",
		},
		{
			name = "source under tests",
			files = { "pytest.ini", "tests/plugins/filter/a.py" },
			file = "tests/plugins/filter/a.py",
		},
		{
			name = "package init",
			files = { "pytest.ini", "plugins/__init__.py" },
			file = "plugins/__init__.py",
		},
		{
			name = "conftest under tests",
			files = { "pytest.ini", "tests/conftest.py" },
			file = "tests/conftest.py",
		},
		{
			name = "project in python project",
			files = {
				"pyproject.toml",
				"lab/pytest.ini",
				"lab/plugins/filter/a.py",
			},
			file = "lab/plugins/filter/a.py",
			want = "lab/tests/plugins/filter/a_test.py",
		},
	}
	for _, tc in ipairs(tests) do
		t:run(tc.name, function(t)
			run_test_case(t, tc, related_file.test_of)
		end)
	end
end

local function test_ansible_project_source_of(t)
	---@type TestCase[]
	local tests = {
		{
			name = "source exists",
			files = {
				"pytest.ini",
				"plugins/filter/a.py",
				"tests/plugins/filter/a_test.py",
			},
			file = "tests/plugins/filter/a_test.py",
			want = "plugins/filter/a.py",
		},
		{
			name = "nonexistent test",
			files = { "pytest.ini", "plugins/filter/a.py" },
			file = "tests/plugins/filter/a_test.py",
			want = "plugins/filter/a.py",
		},
		{
			name = "nonexistent source",
			files = { "pytest.ini", "tests/plugins/filter/a_test.py" },
			file = "tests/plugins/filter/a_test.py",
		},
		{
			name = "test directly under tests",
			files = { "pytest.ini", "a.py", "tests/a_test.py" },
			file = "tests/a_test.py",
			want = "a.py",
		},
		{
			name = "source of source",
			files = {
				"pytest.ini",
				"plugins/filter/a.py",
				"tests/plugins/filter/a_test.py",
			},
			file = "plugins/filter/a.py",
		},
		{
			name = "test outside tests",
			files = {
				"pytest.ini",
				"plugins/filter/a.py",
				"plugins/filter/a_test.py",
			},
			file = "plugins/filter/a_test.py",
		},
		{
			name = "test under tests unit",
			files = {
				"pytest.ini",
				"plugins/filter/a.py",
				"tests/unit/plugins/filter/a_test.py",
			},
			file = "tests/unit/plugins/filter/a_test.py",
		},
		{
			name = "conftest",
			files = { "pytest.ini", "tests/conftest.py" },
			file = "tests/conftest.py",
		},
		{
			name = "project in python project",
			files = {
				"pyproject.toml",
				"lab/pytest.ini",
				"lab/plugins/filter/a.py",
				"lab/tests/plugins/filter/a_test.py",
			},
			file = "lab/tests/plugins/filter/a_test.py",
			want = "lab/plugins/filter/a.py",
		},
	}
	for _, tc in ipairs(tests) do
		t:run(tc.name, function(t)
			run_test_case(t, tc, related_file.source_of)
		end)
	end
end

local function test_ansible_collection_test_of(t)
	---@type TestCase[]
	local tests = {
		{
			name = "test exists",
			files = {
				"galaxy.yml",
				"pytest.ini",
				"plugins/filter/a.py",
				"tests/unit/plugins/filter/a_test.py",
			},
			file = "plugins/filter/a.py",
			want = "tests/unit/plugins/filter/a_test.py",
		},
		{
			name = "nonexistent test",
			files = { "galaxy.yml", "pytest.ini", "plugins/filter/a.py" },
			file = "plugins/filter/a.py",
			want = "tests/unit/plugins/filter/a_test.py",
		},
		{
			name = "collection without pytest.ini",
			files = { "galaxy.yml", "plugins/filter/a.py" },
			file = "plugins/filter/a.py",
			want = "tests/unit/plugins/filter/a_test.py",
		},
		{
			name = "test of test",
			files = {
				"galaxy.yml",
				"pytest.ini",
				"plugins/filter/a.py",
				"tests/unit/plugins/filter/a_test.py",
			},
			file = "tests/unit/plugins/filter/a_test.py",
		},
		{
			name = "source under tests unit",
			files = {
				"galaxy.yml",
				"pytest.ini",
				"tests/unit/plugins/filter/a.py",
			},
			file = "tests/unit/plugins/filter/a.py",
		},
		{
			name = "source under tests integration",
			files = { "galaxy.yml", "pytest.ini", "tests/integration/a.py" },
			file = "tests/integration/a.py",
		},
		{
			name = "package init",
			files = { "galaxy.yml", "pytest.ini", "plugins/__init__.py" },
			file = "plugins/__init__.py",
		},
		{
			name = "conftest under tests unit",
			files = { "galaxy.yml", "pytest.ini", "tests/unit/conftest.py" },
			file = "tests/unit/conftest.py",
		},
		{
			name = "collection in python project",
			files = {
				"pyproject.toml",
				"collections/lab/x/galaxy.yml",
				"collections/lab/x/pytest.ini",
				"collections/lab/x/plugins/filter/a.py",
			},
			file = "collections/lab/x/plugins/filter/a.py",
			want = "collections/lab/x/tests/unit/plugins/filter/a_test.py",
		},
	}
	for _, tc in ipairs(tests) do
		t:run(tc.name, function(t)
			run_test_case(t, tc, related_file.test_of)
		end)
	end
end

local function test_ansible_collection_source_of(t)
	---@type TestCase[]
	local tests = {
		{
			name = "source exists",
			files = {
				"galaxy.yml",
				"pytest.ini",
				"plugins/filter/a.py",
				"tests/unit/plugins/filter/a_test.py",
			},
			file = "tests/unit/plugins/filter/a_test.py",
			want = "plugins/filter/a.py",
		},
		{
			name = "nonexistent test",
			files = { "galaxy.yml", "pytest.ini", "plugins/filter/a.py" },
			file = "tests/unit/plugins/filter/a_test.py",
			want = "plugins/filter/a.py",
		},
		{
			name = "nonexistent source",
			files = {
				"galaxy.yml",
				"pytest.ini",
				"tests/unit/plugins/filter/a_test.py",
			},
			file = "tests/unit/plugins/filter/a_test.py",
		},
		{
			name = "source of source",
			files = {
				"galaxy.yml",
				"pytest.ini",
				"plugins/filter/a.py",
				"tests/unit/plugins/filter/a_test.py",
			},
			file = "plugins/filter/a.py",
		},
		{
			name = "test outside tests unit",
			files = {
				"galaxy.yml",
				"pytest.ini",
				"plugins/filter/a.py",
				"tests/plugins/filter/a_test.py",
			},
			file = "tests/plugins/filter/a_test.py",
		},
		{
			name = "test under tests integration",
			files = {
				"galaxy.yml",
				"pytest.ini",
				"plugins/filter/a.py",
				"tests/integration/plugins/filter/a_test.py",
			},
			file = "tests/integration/plugins/filter/a_test.py",
		},
		{
			name = "conftest",
			files = { "galaxy.yml", "pytest.ini", "tests/unit/conftest.py" },
			file = "tests/unit/conftest.py",
		},
		{
			name = "collection in python project",
			files = {
				"pyproject.toml",
				"collections/lab/x/galaxy.yml",
				"collections/lab/x/pytest.ini",
				"collections/lab/x/plugins/filter/a.py",
				"collections/lab/x/tests/unit/plugins/filter/a_test.py",
			},
			file = "collections/lab/x/tests/unit/plugins/filter/a_test.py",
			want = "collections/lab/x/plugins/filter/a.py",
		},
	}
	for _, tc in ipairs(tests) do
		t:run(tc.name, function(t)
			run_test_case(t, tc, related_file.source_of)
		end)
	end
end

function suite.test_related_file(t)
	t:run("python project test of", test_python_project_test_of)
	t:run("python project source of", test_python_project_source_of)
	t:run("ansible project test of", test_ansible_project_test_of)
	t:run("ansible project source of", test_ansible_project_source_of)
	t:run("ansible collection test of", test_ansible_collection_test_of)
	t:run("ansible collection source of", test_ansible_collection_source_of)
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
