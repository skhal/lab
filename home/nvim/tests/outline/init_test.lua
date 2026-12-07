-- Copyright 2026 Samvel Khalatyan. All rights reserved.
--
-- Use of this source code is governed by a BSD-style
-- license that can be found in the LICENSE file.

--# selene: allow(shadowing)
---@diagnostic disable: redefined-local

local testing = require("testing")
local outline = require("outline")

local nsid = vim.api.nvim_create_namespace("outline")

--- Wait timeout in milliseconds.
local timeout_ms = 1000

--- Create a document symbol at the start of the first line.
---
---@param kind string symbol kind name, such as "Function".
---@param name string symbol name.
---@param children table[]? child symbols.
---@return lsp.DocumentSymbol symbol document symbol.
local function symbol(kind, name, children)
	local range = {
		start = { line = 0, character = 0 },
		["end"] = { line = 0, character = #name },
	}
	return {
		kind = vim.lsp.protocol.SymbolKind[kind],
		name = name,
		range = range,
		selectionRange = range,
		children = children,
	}
end

--- Create a fake in-process LSP server command that replies with symbols to
--- textDocument/documentSymbol requests.
---
---@param symbols table[] document symbols to reply with.
---@return fun(dispatchers: vim.lsp.rpc.Dispatchers): vim.lsp.rpc.PublicClient
local function fake_server(symbols)
	return function()
		local closing = false
		local next_id = 0
		local results = {
			initialize = {
				capabilities = { documentSymbolProvider = true },
			},
			["textDocument/documentSymbol"] = symbols,
		}
		return {
			request = function(method, _, callback)
				next_id = next_id + 1
				vim.schedule(function()
					callback(nil, results[method])
				end)
				return true, next_id
			end,
			notify = function()
				return true
			end,
			is_closing = function()
				return closing
			end,
			terminate = function()
				closing = true
			end,
		}
	end
end

--- Open a Lua buffer in a new tab, attach a fake LSP server that replies with
--- symbols, and close both at the end of the test.
---
---@param t testing.T test to clean up after.
---@param symbols table[] document symbols to reply with.
local function setup(t, symbols)
	vim.cmd.tabnew(vim.fs.joinpath(t:tmpdir(), "test.lua"))
	local bufnr = vim.api.nvim_get_current_buf()
	local client_id = vim.lsp.start({
		name = "fake",
		cmd = fake_server(symbols),
	}, { bufnr = bufnr })
	assert(client_id, "failed to start fake LSP client")
	vim.wait(timeout_ms, function()
		local client = vim.lsp.get_client_by_id(client_id)
		return client ~= nil and client.initialized == true
	end)
	t:cleanup(function()
		local client = vim.lsp.get_client_by_id(client_id)
		if client then
			client:stop(true)
		end
		vim.cmd.tabclose()
		vim.api.nvim_buf_delete(bufnr, { force = true })
	end)
end

--- Open the outline and wait for the location list window.
---
---@param opts? outline.Opts options to pass to outline.open().
---@return integer? qfbufnr location list buffer, or nil on timeout.
local function open(opts)
	local winid = vim.api.nvim_get_current_win()
	outline.open(opts)
	local qfbufnr
	vim.wait(timeout_ms, function()
		qfbufnr = vim.fn.getloclist(winid, { qfbufnr = 1 }).qfbufnr
		return qfbufnr ~= 0 and vim.fn.bufwinid(qfbufnr) ~= -1
	end)
	if qfbufnr == 0 then
		return nil
	end
	return qfbufnr
end

--- Get the line highlight groups of the location list buffer, or nil for lines
--- without one.
---
---@param qfbufnr integer location list buffer.
---@return (string|vim.NIL)[] groups highlight group by line.
local function line_highlights(qfbufnr)
	local groups = {}
	for i = 1, vim.api.nvim_buf_line_count(qfbufnr) do
		groups[i] = vim.NIL
	end
	local marks =
		vim.api.nvim_buf_get_extmarks(qfbufnr, nsid, 0, -1, { details = true })
	for _, mark in ipairs(marks) do
		groups[mark[2] + 1] = mark[4].line_hl_group or vim.NIL
	end
	return groups
end

local suite = {}

--- Test that the location list window shows only the item text.
---
---@param t testing.T
function suite.test_open_text(t)
	setup(t, {
		symbol("Struct", "Foo", {
			symbol("Field", "name"),
		}),
		symbol("Function", "New"),
	})
	local want = { "S Foo", "  F name", "F New" }

	local qfbufnr = open({
		letter = function(kind)
			return kind:sub(1, 1)
		end,
	})

	if not qfbufnr then
		t:error("location list window did not open")
		return
	end
	local got = vim.api.nvim_buf_get_lines(qfbufnr, 0, -1, false)
	if not vim.deep_equal(got, want) then
		t:error(("got %s, want %s"):format(vim.inspect(got), vim.inspect(want)))
	end
end

--- Test that the location list window highlights lines by the exported flag.
---
---@param t testing.T
function suite.test_open_highlight(t)
	setup(t, {
		symbol("Function", "New"),
		symbol("Function", "helper"),
		symbol("Constant", "Limit"),
	})
	local want = { "Exported", "NotExported", "Exported" }

	local qfbufnr = open({
		exported = function(name)
			return name:match("^%u") ~= nil
		end,
	})

	if not qfbufnr then
		t:error("location list window did not open")
		return
	end
	local got
	vim.wait(timeout_ms, function()
		got = line_highlights(qfbufnr)
		return not vim.list_contains(got, vim.NIL)
	end)
	if not vim.deep_equal(got, want) then
		t:error(("got %s, want %s"):format(vim.inspect(got), vim.inspect(want)))
	end
end

testing.main(suite)
