-- Copyright 2026 Samvel Khalatyan. All rights reserved.
--
-- Use of this source code is governed by a BSD-style
-- license that can be found in the LICENSE file.

--# selene: allow(shadowing)
---@diagnostic disable: redefined-local

local testing = require("testing")
local symbols = require("go.outline.symbols")

--- Test case.
---
---@class go.outline.symbols_test.TestCase
---@field name string case name.
---@field symbols table[] LSP document symbols, see symbol().
---@field want string[] list of expected entry texts.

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

--- Create a scratch buffer with lines and a name, and delete it at the end of
--- the test.
---
---@param t testing.T test to clean up after.
---@param lines string[] buffer lines.
---@return integer bufnr buffer number.
local function new_buffer(t, lines)
	local bufnr = vim.api.nvim_create_buf(false, true)
	vim.api.nvim_buf_set_lines(bufnr, 0, -1, false, lines)
	vim.api.nvim_buf_set_name(bufnr, vim.fs.joinpath(t:tmpdir(), "foo.go"))
	t:cleanup(function()
		vim.api.nvim_buf_delete(bufnr, { force = true })
	end)
	return bufnr
end

local suite = {}

function suite.test_to_entries_text(t)
	---@type go.outline.symbols_test.TestCase[]
	local tests = {
		{
			name = "top-level items",
			symbols = {
				symbol("Function", "New"),
				symbol("Constant", "limit"),
			},
			want = { "F New", "d limit" },
		},
		{
			name = "struct with fields",
			symbols = {
				symbol("Struct", "Foo", {
					symbol("Field", "name"),
					symbol("Field", "Size"),
				}),
			},
			want = { "S Foo", "  f name", "  F Size" },
		},
		{
			name = "nested fields",
			symbols = {
				symbol("Struct", "Foo", {
					symbol("Field", "inner", {
						symbol("Field", "x"),
					}),
				}),
			},
			want = { "S Foo", "  f inner", "    f x" },
		},
		{
			name = "interface methods",
			symbols = {
				symbol("Interface", "Reader", {
					symbol("Method", "Read"),
				}),
			},
			want = { "I Reader", "  M Read" },
		},
		{
			name = "methods without receiver",
			symbols = {
				symbol("Method", "(Foo).String"),
				symbol("Method", "(*Foo).set"),
			},
			want = { "M String", "m set" },
		},
		{
			name = "kind without letter",
			symbols = {
				symbol("Package", "main"),
			},
			want = { "package main" },
		},
		{
			name = "symbol information",
			symbols = {
				{
					kind = vim.lsp.protocol.SymbolKind.Function,
					name = "New",
					location = {
						uri = "file:///foo.go",
						range = {
							start = { line = 0, character = 0 },
							["end"] = { line = 0, character = 3 },
						},
					},
				},
			},
			want = { "F New" },
		},
	}
	for _, tc in ipairs(tests) do
		t:run(tc.name, function(t)
			t:log(("test case: %s"):format(vim.inspect(tc)))
			local bufnr = new_buffer(t, { "package foo" })

			local got = symbols.to_entries(tc.symbols, bufnr, "utf-16")

			local texts = vim.tbl_map(function(o)
				return o.text
			end, got)
			if not vim.deep_equal(texts, tc.want) then
				t:error(
					("got {%s}, want {%s}"):format(
						table.concat(texts, ", "),
						table.concat(tc.want, ", ")
					)
				)
			end
		end)
	end
end

function suite.test_to_entries_position(t)
	local bufnr = new_buffer(t, { "package foo", "", "func main() {}" })
	local main = symbol("Function", "main")
	main.selectionRange = {
		start = { line = 2, character = 5 },
		["end"] = { line = 2, character = 9 },
	}

	local got = symbols.to_entries({ main }, bufnr, "utf-16")[1]

	local want = {
		filename = vim.api.nvim_buf_get_name(bufnr),
		text = "f main",
		lnum = 3,
		end_lnum = 3,
		col = 6,
		end_col = 10,
	}
	if not vim.deep_equal(got, want) then
		t:error(("got %s, want %s"):format(vim.inspect(got), vim.inspect(want)))
	end
end

testing.main(suite)
