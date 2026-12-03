-- Copyright 2026 Samvel Khalatyan. All rights reserved.
--
-- Use of this source code is governed by a BSD-style
-- license that can be found in the LICENSE file.

--- @brief
--- Find files related to a Go file in the same package: doc.go, the tests,
--- and the sources. A source is a Go file that is not doc.go, a test, or a
--- generated `_string.go` file.

local function is_doc(file)
	return vim.fs.basename(file) == "doc.go"
end

local function is_test(file)
	return file:find("_test%.go$") ~= nil
end

local function is_source(file)
	return not is_doc(file)
		and not is_test(file)
		and not file:find("_string%.go$")
end

-- list_go returns the sorted Go files in the folder of file that match the
-- filter, except file itself.
local function list_go(file, filter)
	local dir = vim.fs.dirname(file)
	local files = {}
	for name, type in vim.fs.dir(dir) do
		local path = vim.fs.joinpath(dir, name)
		if
			type == "file"
			and name:find("%.go$")
			and path ~= file
			and filter(path)
		then
			table.insert(files, path)
		end
	end
	table.sort(files)
	return files
end

local M = {}

--- Get doc.go of the package of a Go file. The doc may not exist yet.
---
---@param file string absolute path to the Go file.
---@return string? doc path to doc.go, nil for doc.go itself.
function M.doc_of(file)
	if is_doc(file) then
		return nil
	end
	return vim.fs.joinpath(vim.fs.dirname(file), "doc.go")
end

--- Get the sources related to a Go file: the source of a test, or the other
--- sources in the package of doc.go or a source.
---
--- The source of a test may not exist yet.
---
---@param file string absolute path to the Go file.
---@return string[] sources sorted paths to the sources.
function M.source_of(file)
	if is_test(file) then
		return { (file:gsub("_test%.go$", ".go")) }
	end
	return list_go(file, is_source)
end

--- Get the tests related to a Go file: the test of a source, or the tests in
--- the package of doc.go. A test has no related tests.
---
--- The test of a source may not exist yet.
---
---@param file string absolute path to the Go file.
---@return string[] tests sorted paths to the tests.
function M.test_of(file)
	if is_test(file) then
		return {}
	end
	if is_doc(file) then
		return list_go(file, is_test)
	end
	return { (file:gsub("%.go$", "_test.go")) }
end

return M
