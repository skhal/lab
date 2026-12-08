-- Copyright 2026 Samvel Khalatyan. All rights reserved.
--
-- Use of this source code is governed by a BSD-style
-- license that can be found in the LICENSE file.

--# selene: allow(shadowing)
---@diagnostic disable: redefined-local

local loclist = require("outline._loclist")
local testing = require("testing")

local nsid = vim.api.nvim_create_namespace("outline")
local nsid_diag = vim.api.nvim_create_namespace("outline.diagnostic")

--- Namespace of the test diagnostics in the source buffer.
local nsid_test = vim.api.nvim_create_namespace("outline._loclist_test")

--- Wait timeout in milliseconds.
local timeout_ms = 1000

--- Create location list items with the text and the exported flag.
---
---@param texts string[] item texts.
---@param exported boolean[] exported flag by item.
---@return vim.quickfix.entry[] items location list items.
local function items(texts, exported)
	local list = {}
	for i, text in ipairs(texts) do
		table.insert(
			list,
			{ text = text, user_data = { exported = exported[i] } }
		)
	end
	return list
end

--- Open a new tab, set the outline location list of its window, and close the
--- tab at the end of the test.
---
---@param t testing.T test to clean up after.
---@param list vim.quickfix.entry[] location list items.
---@return integer win window that owns the location list.
local function setup(t, list)
	vim.cmd.tabnew()
	local tab = vim.api.nvim_get_current_tabpage()
	local win = vim.api.nvim_get_current_win()
	vim.fn.setloclist(win, {}, " ", {
		items = list,
		quickfixtextfunc = loclist.quickfixtextfunc,
	})
	vim.v.errmsg = ""
	t:cleanup(function()
		if vim.api.nvim_tabpage_is_valid(tab) then
			vim.cmd.tabclose(vim.api.nvim_tabpage_get_number(tab))
		end
	end)
	return win
end

--- Wait for the callbacks that vim.schedule() queued before this call to run.
local function drain()
	local done = false
	vim.schedule(function()
		done = true
	end)
	vim.wait(timeout_ms, function()
		return done
	end)
end

--- Get the line highlight groups of the location list buffer by 1-based line.
--- Return an empty table if the buffer does not exist.
---
---@param buf integer location list buffer.
---@param ns integer namespace of the extmarks.
---@return table<integer, string> groups highlight group by line.
local function line_highlights(buf, ns)
	local groups = {}
	if not vim.api.nvim_buf_is_valid(buf) then
		return groups
	end
	local marks =
		vim.api.nvim_buf_get_extmarks(buf, ns, 0, -1, { details = true })
	for _, mark in ipairs(marks) do
		groups[mark[2] + 1] = mark[4].line_hl_group
	end
	return groups
end

local suite = {}

--- Test that the location list window shows only the item text.
---
---@param t testing.T
function suite.test_quickfixtextfunc_text(t)
	local win = setup(t, items({ "S Foo", "  F name" }, { true, false }))
	local want = { "S Foo", "  F name" }

	vim.cmd.lopen()

	local buf = vim.fn.getloclist(win, { qfbufnr = 0 }).qfbufnr
	local got = vim.api.nvim_buf_get_lines(buf, 0, -1, false)
	if not vim.deep_equal(got, want) then
		t:error(("got %s, want %s"):format(vim.inspect(got), vim.inspect(want)))
	end
end

---@class outline._loclist_test.HighlightTestCase
---@field name string test case name.
---
--- Change the location list state after it renders and before the highlight
--- runs.
---@field change? fun(t: testing.T, win: integer, buf: integer)
---@field want table<integer, string> highlight group by 1-based line.

--- Test that the location list window highlights lines by the exported flag,
--- and skips the highlight if the location list changes before it runs.
---
---@param t testing.T
function suite.test_quickfixtextfunc_highlight(t)
	---@type outline._loclist_test.HighlightTestCase[]
	local tests = {
		{
			name = "open",
			want = { "Exported", "NotExported" },
		},
		{
			name = "append",
			change = function(_, win)
				vim.fn.setloclist(win, {}, "a", {
					items = items({ "c" }, { true }),
				})
			end,
			want = { "Exported", "NotExported", "Exported" },
		},
		{
			name = "newer list",
			change = function(_, win)
				vim.fn.setloclist(win, {}, " ", {
					items = items({ "c" }, { true }),
				})
			end,
			want = {},
		},
		{
			name = "closed window",
			change = function()
				vim.cmd.lclose()
			end,
			want = {},
		},
		{
			name = "other tab page",
			change = function(t)
				vim.cmd.tabnew()
				local tab = vim.api.nvim_get_current_tabpage()
				t:cleanup(function()
					vim.cmd.tabclose(vim.api.nvim_tabpage_get_number(tab))
				end)
			end,
			want = {},
		},
		{
			name = "wiped buffer",
			change = function(_, _, buf)
				vim.api.nvim_buf_delete(buf, { force = true })
			end,
			want = {},
		},
	}
	for _, tc in ipairs(tests) do
		t:run(tc.name, function(t)
			t:log(("test case: %s"):format(vim.inspect(tc)))
			local win = setup(t, items({ "a", "b" }, { true, false }))

			vim.cmd.lopen()
			local buf = vim.fn.getloclist(win, { qfbufnr = 0 }).qfbufnr
			if tc.change then
				tc.change(t, win, buf)
			end
			drain()

			if vim.v.errmsg ~= "" then
				t:error(("got error %q, want none"):format(vim.v.errmsg))
			end
			local got = line_highlights(buf, nsid)
			if not vim.deep_equal(got, tc.want) then
				t:error(
					("got %s, want %s"):format(
						vim.inspect(got),
						vim.inspect(tc.want)
					)
				)
			end
		end)
	end
end

---@class outline._loclist_test.DiagnosticTestCase
---@field name string test case name.
---@field diagnostics vim.Diagnostic.Set[] diagnostics in the source buffer.
---@field want table<integer, string> highlight group by 1-based line.

--- Test that the location list window highlights each line by the most severe
--- diagnostic inside its symbol.
---
---@param t testing.T
function suite.test_quickfixtextfunc_diagnostic(t)
	local severity = vim.diagnostic.severity
	---@type outline._loclist_test.DiagnosticTestCase[]
	local tests = {
		{
			name = "no diagnostics",
			diagnostics = {},
			want = {},
		},
		{
			name = "inside body",
			diagnostics = {
				{ lnum = 7, col = 0, severity = severity.ERROR, message = "e" },
			},
			want = { [3] = "DiagnosticError" },
		},
		{
			name = "outside symbols",
			diagnostics = {
				{ lnum = 5, col = 0, severity = severity.ERROR, message = "e" },
			},
			want = {},
		},
		{
			name = "parent only",
			diagnostics = {
				{ lnum = 3, col = 0, severity = severity.HINT, message = "h" },
			},
			want = { [1] = "DiagnosticHint" },
		},
		{
			name = "narrowest symbol",
			diagnostics = {
				{ lnum = 1, col = 0, severity = severity.WARN, message = "w" },
			},
			want = { [2] = "DiagnosticWarn" },
		},
		{
			name = "same span picks child",
			diagnostics = {
				{ lnum = 10, col = 0, severity = severity.INFO, message = "i" },
			},
			want = { [5] = "DiagnosticInfo" },
		},
		{
			name = "most severe",
			diagnostics = {
				{ lnum = 7, col = 0, severity = severity.WARN, message = "w" },
				{ lnum = 8, col = 0, severity = severity.ERROR, message = "e" },
				{ lnum = 6, col = 0, severity = severity.HINT, message = "h" },
			},
			want = { [3] = "DiagnosticError" },
		},
	}
	for _, tc in ipairs(tests) do
		t:run(tc.name, function(t)
			t:log(("test case: %s"):format(vim.inspect(tc)))
			local src = vim.api.nvim_create_buf(false, true)
			vim.api.nvim_buf_set_lines(
				src,
				0,
				-1,
				false,
				vim.split(("x\n"):rep(11), "\n")
			)
			t:cleanup(function()
				vim.api.nvim_buf_delete(src, { force = true })
			end)
			vim.diagnostic.set(nsid_test, src, tc.diagnostics)
			local function item(text, start_row, end_row)
				return {
					bufnr = src,
					lnum = start_row + 1,
					text = text,
					user_data = {
						body = { start_row = start_row, end_row = end_row },
						exported = true,
					},
				}
			end
			local win = setup(t, {
				item("S Foo", 0, 4),
				item("  F name", 1, 1),
				item("F New", 6, 8),
				item("S Bar", 10, 10),
				item("  F id", 10, 10),
			})

			vim.cmd.lopen()
			local buf = vim.fn.getloclist(win, { qfbufnr = 0 }).qfbufnr
			drain()

			if vim.v.errmsg ~= "" then
				t:error(("got error %q, want none"):format(vim.v.errmsg))
			end
			local got = line_highlights(buf, nsid_diag)
			if not vim.deep_equal(got, tc.want) then
				t:error(
					("got %s, want %s"):format(
						vim.inspect(got),
						vim.inspect(tc.want)
					)
				)
			end
		end)
	end
end

testing.main(suite)
