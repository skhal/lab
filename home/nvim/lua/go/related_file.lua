-- Copyright 2026 Samvel Khalatyan. All rights reserved.
--
-- Use of this source code is governed by a BSD-style
-- license that can be found in the LICENSE file.

local selector = require("file.selector")

local M = {}

local function select_source(file)
	local filter = function(item)
		if item:find("doc%.go$") then
			return false
		end
		if item:find("_test%.go$") then
			return false
		end
		if item:find("_string%.go$") then
			return false
		end
		return true
	end
	selector.select(file, { pattern = "*.go", filter = filter }, vim.cmd.edit)
end

local function select_test(file)
	selector.select(file, { pattern = "*_test.go" }, vim.cmd.edit)
end

--- Open doc.go of the package with the current file.
function M.doc()
	local f = vim.fn.expand("%")
	if f:find("doc.go$") then
		return
	end
	f = vim.fs.joinpath(vim.fs.dirname(f), "doc.go")
	vim.cmd.edit(f)
end

--- Open the source of the current test, or select a source in the package.
function M.source()
	local f = vim.fn.expand("%")
	if f:find("doc%.go$") then
		select_source(f)
		return
	end
	if not f:find("_test%.go$") then
		select_source(f)
		return
	end
	f = f:gsub("_test%.go$", ".go")
	vim.cmd.edit(f)
end

--- Open the test of the current source, or select a test from doc.go.
function M.test()
	local f = vim.fn.expand("%")
	if f:find("doc%.go$") then
		select_test(f)
		return
	end
	if f:find("_test%.go$") then
		return
	end
	f = f:gsub("%.go$", "_test.go")
	vim.cmd.edit(f)
end

return M
