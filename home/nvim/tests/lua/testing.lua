-- Copyright 2026 Samvel Khalatyan. All rights reserved.
--
-- Use of this source code is governed by a BSD-style
-- license that can be found in the LICENSE file.

--- Helper to manage the test state.
---
--- Every test case has a corresponding T object, passed to the test case
--- function:
---
---     local function test_example(t)
---     	-- use t to manage the state
---     end
---
--- Test cases can report errors when validation fails:
---
---     t:error(("got %s, want %s"):format(got, want))
---
--- A call to T:error() marks the test failed.
---
--- Test cases can also access a temporary folder that is unique for the test
--- case:
---
---     local tmpdir = t:tmpdir()
---
--- T uses lazy initialization of the temporary folder, i.e. it is only
--- created if the test case accesses it. T removes the folder at the end of
--- the run.
---
--- Test cases can also schedule cleanup functions, which are run in the
--- reverse order:
---
---     t:cleanup(function() ... end) -- A
---     t:cleanup(function() ... end) -- B
---
--- The order of cleanups would be: B then A.
---
---@class testing.T
---@field name string test name, with non-word characters replaced by _.
---@field failed boolean true if the test or one of its sub-tests failed.
---@field private _tmpdir string? temporary folder, nil until requested.
---@field package _cleanups fun()[] cleanup functions in scheduling order.
local T = {}
T.__index = T

--- Create a T helper.
---
---@param name string test name.
---@return testing.T t new test.
function T.new(name)
	return setmetatable({
		-- Parentheses keep only the string, not the gsub() count.
		name = (name:gsub("[^%w/]", "_")),
		failed = false,
		_tmpdir = nil,
		_cleanups = {},
	}, T)
end

--- Get the temporary folder of the test.
---
--- Create the temporary folder on the first call and schedule a cleanup to
--- remove it. Return the same path if called more than once.
---
---@return string tmpdir temporary folder.
function T:tmpdir()
	if not self._tmpdir then
		self._tmpdir = vim.fn.tempname()
		self:cleanup(function()
			vim.fn.delete(self._tmpdir, "rf")
		end)
	end
	return self._tmpdir
end

--- Schedule a cleanup function to run at the end of the test.
---
---@param fn fun() cleanup function to run.
function T:cleanup(fn)
	table.insert(self._cleanups, fn)
end

--- Run cleanup functions in reverse order of scheduling:
---
---     t:cleanup(function() print("a") end)
---     t:cleanup(function() print("b") end)
---     run_cleanups(t)
---
--- It prints:
---
---     b
---     a
---
---@param t testing.T test with cleanup functions.
local function run_cleanups(t)
	for i = #t._cleanups, 1, -1 do
		pcall(t._cleanups[i])
	end
	t._cleanups = {}
end

--- Run fn as a sub-test named name, then cleanup functions, and print test
--- status if the sub-test failed. Mark this test failed too if the sub-test
--- failed.
---
---@param name string test name.
---@param fn fun(t: testing.T) test function.
function T:run(name, fn)
	local t =
		T.new(#self.name > 0 and ("%s/%s"):format(self.name, name) or name)

	local ok, err = xpcall(fn, debug.traceback, t)
	if not ok then
		-- Do not use T:error() because err already includes the location.
		t.failed = true
		io.write(err, "\n")
	end

	run_cleanups(t)

	if t.failed then
		self.failed = true
		io.write(("[FAIL] %s\n"):format(t.name))
	end
end

--- Mark the test failed and print error message msg with the file and line of
--- the caller. Continue to run the test.
---
---@param msg string error message.
function T:error(msg)
	self.failed = true
	local info = debug.getinfo(2, "Sl")
	io.write(("%s:%d: %s\n"):format(info.short_src, info.currentline, msg))
end

local M = {}

--- Drive the suite by running functions that have `test_` prefix and have
--- fun(t: testing.T) signature.
---
--- Exit with status 1 if any of the tests fail.
---
---@param suite table<string, fun(t: testing.T)> test functions by name.
function M.main(suite)
	local t = T.new("")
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

return M
