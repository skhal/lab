-- Copyright 2026 Samvel Khalatyan. All rights reserved.
--
-- Use of this source code is governed by a BSD-style
-- license that can be found in the LICENSE file.

--# selene: allow(shadowing)
---@diagnostic disable: redefined-local

local testing = require("testing")
local related_file = require("go.related_file")

local function touch(tmpdir, relpath)
	local path = vim.fs.joinpath(tmpdir, relpath)
	vim.fn.mkdir(vim.fs.dirname(path), "p")
	vim.fn.writefile({}, path)
end

local suite = {}

--- Test case of a Go related file function.
---
---@class go.related_file_test.TestCase
---@field name string case name.
---@field files string[] files to create, relative to the temporary folder.
---@field file string file to pass to the function under test.
---@field want string[] expected files, relative to the temporary folder.

--- Run a test case. Create the files under the temporary folder, run the
--- function under test, and verify the result. A single file or nil from
--- the function counts as a list of one or no files.
---
---@param t testing.T test.
---@param tc go.related_file_test.TestCase test case.
---@param fn fun(path: string): string|string[]|nil function under test.
local function run_test_case(t, tc, fn)
	t:log(("test case: %s"):format(vim.inspect(tc)))
	for _, rel in ipairs(tc.files) do
		touch(t:tmpdir(), rel)
	end
	local file = vim.fs.joinpath(t:tmpdir(), tc.file)

	local got = fn(file)

	if type(got) ~= "table" then
		got = { got }
	end
	got = vim.tbl_map(function(path)
		return vim.fs.relpath(t:tmpdir(), path) or path
	end, got)
	if not vim.deep_equal(got, tc.want) then
		t:error(
			("got %s, want %s"):format(vim.inspect(got), vim.inspect(tc.want))
		)
	end
end

function suite.test_doc_of(t)
	---@type go.related_file_test.TestCase[]
	local tests = {
		{
			name = "doc of source",
			files = { "doc.go", "foo.go" },
			file = "foo.go",
			want = { "doc.go" },
		},
		{
			name = "nonexistent doc",
			files = { "foo.go" },
			file = "foo.go",
			want = { "doc.go" },
		},
		{
			name = "doc of test",
			files = { "doc.go", "foo.go", "foo_test.go" },
			file = "foo_test.go",
			want = { "doc.go" },
		},
		{
			name = "doc of doc",
			files = { "doc.go" },
			file = "doc.go",
			want = {},
		},
		{
			name = "source ending with doc",
			files = { "doc.go", "godoc.go" },
			file = "godoc.go",
			want = { "doc.go" },
		},
	}
	for _, tc in ipairs(tests) do
		t:run(tc.name, function(t)
			run_test_case(t, tc, related_file.doc_of)
		end)
	end
end

function suite.test_test_of(t)
	---@type go.related_file_test.TestCase[]
	local tests = {
		{
			name = "test of source",
			files = { "foo.go", "foo_test.go" },
			file = "foo.go",
			want = { "foo_test.go" },
		},
		{
			name = "nonexistent test",
			files = { "foo.go" },
			file = "foo.go",
			want = { "foo_test.go" },
		},
		{
			name = "test of test",
			files = { "foo.go", "foo_test.go" },
			file = "foo_test.go",
			want = {},
		},
		{
			name = "tests of doc",
			files = {
				"bar.go",
				"bar_test.go",
				"doc.go",
				"foo.go",
				"foo_test.go",
			},
			file = "doc.go",
			want = { "bar_test.go", "foo_test.go" },
		},
		{
			name = "doc without tests",
			files = { "doc.go", "foo.go" },
			file = "doc.go",
			want = {},
		},
		{
			name = "tests of doc skip other packages",
			files = { "doc.go", "foo_test.go", "sub/bar_test.go" },
			file = "doc.go",
			want = { "foo_test.go" },
		},
	}
	for _, tc in ipairs(tests) do
		t:run(tc.name, function(t)
			run_test_case(t, tc, related_file.test_of)
		end)
	end
end

function suite.test_source_of(t)
	---@type go.related_file_test.TestCase[]
	local tests = {
		{
			name = "source of test",
			files = { "foo.go", "foo_test.go" },
			file = "foo_test.go",
			want = { "foo.go" },
		},
		{
			name = "nonexistent source",
			files = { "foo_test.go" },
			file = "foo_test.go",
			want = { "foo.go" },
		},
		{
			name = "sources of doc",
			files = {
				"bar.go",
				"doc.go",
				"foo.go",
				"foo_string.go",
				"foo_test.go",
			},
			file = "doc.go",
			want = { "bar.go", "foo.go" },
		},
		{
			name = "other sources of source",
			files = {
				"bar.go",
				"baz.go",
				"doc.go",
				"foo.go",
				"foo_string.go",
				"foo_test.go",
			},
			file = "foo.go",
			want = { "bar.go", "baz.go" },
		},
		{
			name = "only source",
			files = { "doc.go", "foo.go", "foo_test.go" },
			file = "foo.go",
			want = {},
		},
		{
			name = "sources skip folders and other files",
			files = { "doc.go", "foo.go", "README.md", "sub/bar.go" },
			file = "doc.go",
			want = { "foo.go" },
		},
	}
	for _, tc in ipairs(tests) do
		t:run(tc.name, function(t)
			run_test_case(t, tc, related_file.source_of)
		end)
	end
end

testing.main(suite)
