-- Copyright 2026 Samvel Khalatyan. All rights reserved.
--
-- Use of this source code is governed by a BSD-style
-- license that can be found in the LICENSE file.

--# selene: allow(shadowing)
---@diagnostic disable: redefined-local

local testing = require("testing")
local symbols = require("outline._symbols")

--- Test case.
---
---@class outline._symbols_test.TestCase
---@field name string case name.
---@field symbols table[] LSP document symbols, see symbol().
---@field opts? outline.Opts options to pass to to_entries().
---@field want string[] list of expected entry texts.

--- Test case for the exported flag in the entry user data.
---
---@class outline._symbols_test.ExportedTestCase
---@field name string case name.
---@field symbols table[] LSP document symbols, see symbol().
---@field opts? outline.Opts options to pass to to_entries().
---@field want boolean[] list of expected exported flags.

--- Test case for the symbol range in the entry user data.
---
---@class outline._symbols_test.BodyTestCase
---@field name string case name.
---@field symbol lsp.DocumentSymbol|lsp.SymbolInformation LSP symbol.
---
--- Expected rows after a round trip through a location list.
---@field want outline._symbols.Body

--- Letters for the symbol kinds in the tests.
local letter_by_kind = {
	-- keep-sorted start
	Constant = "D",
	Field = "F",
	Function = "F",
	Interface = "I",
	Method = "M",
	Struct = "S",
	-- keep-sorted end
}

--- Convert symbol kind to a letter.
---
---@param kind string SymbolKind name, such as "Method".
---@return string? letter letter of the kind, or nil if there is none.
local function letter(kind)
	return letter_by_kind[kind]
end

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

--- Create a scratch buffer with lines, and delete it at the end of the test.
---
---@param t testing.T test to clean up after.
---@param lines string[] buffer lines.
---@return integer bufnr buffer number.
local function new_buffer(t, lines)
	local bufnr = vim.api.nvim_create_buf(false, true)
	vim.api.nvim_buf_set_lines(bufnr, 0, -1, false, lines)
	t:cleanup(function()
		vim.api.nvim_buf_delete(bufnr, { force = true })
	end)
	return bufnr
end

local suite = {}

function suite.test_to_entries_text(t)
	---@type outline._symbols_test.TestCase[]
	local tests = {
		{
			name = "top-level items",
			symbols = {
				symbol("Function", "New"),
				symbol("Constant", "limit"),
			},
			opts = { letter = letter },
			want = { "F New", "D limit" },
		},
		{
			name = "struct with fields",
			symbols = {
				symbol("Struct", "Foo", {
					symbol("Field", "name"),
					symbol("Field", "Size"),
				}),
			},
			opts = { letter = letter },
			want = { "S Foo", "  F name", "  F Size" },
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
			opts = { letter = letter },
			want = { "S Foo", "  F inner", "    F x" },
		},
		{
			name = "interface methods",
			symbols = {
				symbol("Interface", "Reader", {
					symbol("Method", "Read"),
				}),
			},
			opts = { letter = letter },
			want = { "I Reader", "  M Read" },
		},
		{
			name = "kind without letter",
			symbols = {
				symbol("Package", "main"),
			},
			opts = { letter = letter },
			want = { "?Package? main" },
		},
		{
			name = "kind without letter unexported",
			symbols = {
				symbol("Package", "main"),
			},
			opts = {
				exported = function()
					return false
				end,
				letter = letter,
			},
			want = { "?package? main" },
		},
		{
			name = "default letter",
			symbols = {
				symbol("Function", "New"),
			},
			want = { "?Function? New" },
		},
		{
			name = "opts exported",
			symbols = {
				symbol("Function", "public"),
				symbol("Function", "_private"),
			},
			opts = {
				exported = function(name)
					return not vim.startswith(name, "_")
				end,
				letter = letter,
			},
			want = { "F public", "f _private" },
		},
		{
			name = "opts strip with kind",
			symbols = {
				symbol("Function", "x.foo"),
				symbol("Method", "x.bar"),
			},
			opts = {
				letter = letter,
				strip = function(name, kind)
					if kind == "Method" then
						return (name:gsub("^x%.", ""))
					end
					return name
				end,
			},
			want = { "F x.foo", "M bar" },
		},
		{
			name = "opts exported after strip",
			symbols = {
				symbol("Method", "Foo.bar"),
			},
			opts = {
				exported = function(name)
					return name:match("^%u") ~= nil
				end,
				letter = letter,
				strip = function(name)
					return (name:gsub("^Foo%.", ""))
				end,
			},
			want = { "m bar" },
		},
		{
			name = "opts descend by kind",
			symbols = {
				symbol("Function", "New", {
					symbol("Constant", "size"),
				}),
				symbol("Struct", "Foo", {
					symbol("Field", "name"),
				}),
			},
			opts = {
				descend = function(_, kind)
					return kind ~= "Function"
				end,
				letter = letter,
			},
			want = { "F New", "S Foo", "  F name" },
		},
		{
			name = "opts descend skips nested children",
			symbols = {
				symbol("Struct", "Foo", {
					symbol("Function", "inner", {
						symbol("Field", "x"),
					}),
				}),
			},
			opts = {
				descend = function(_, kind)
					return kind ~= "Function"
				end,
				letter = letter,
			},
			want = { "S Foo", "  F inner" },
		},
		{
			name = "opts descend after strip",
			symbols = {
				symbol("Struct", "x.Foo", {
					symbol("Field", "name"),
				}),
				symbol("Struct", "x.Bar", {
					symbol("Field", "size"),
				}),
			},
			opts = {
				descend = function(name)
					return name ~= "Foo"
				end,
				letter = letter,
				strip = function(name)
					return (name:gsub("^x%.", ""))
				end,
			},
			want = { "S Foo", "S Bar", "  F size" },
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
			opts = { letter = letter },
			want = { "F New" },
		},
	}
	for _, tc in ipairs(tests) do
		t:run(tc.name, function(t)
			t:log(("test case: %s"):format(vim.inspect(tc)))
			local bufnr = new_buffer(t, { "package foo" })

			local got = symbols.to_entries(tc.symbols, bufnr, "utf-16", tc.opts)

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
	main.range = {
		start = { line = 2, character = 0 },
		["end"] = { line = 2, character = 14 },
	}
	main.selectionRange = {
		start = { line = 2, character = 5 },
		["end"] = { line = 2, character = 9 },
	}

	local got =
		symbols.to_entries({ main }, bufnr, "utf-16", { letter = letter })[1]

	local want = {
		bufnr = bufnr,
		text = "F main",
		lnum = 3,
		end_lnum = 3,
		col = 6,
		end_col = 10,
		user_data = {
			exported = true,
			body = { start_row = 2, end_row = 2 },
		},
	}
	if not vim.deep_equal(got, want) then
		t:error(("got %s, want %s"):format(vim.inspect(got), vim.inspect(want)))
	end
end

function suite.test_to_entries_body(t)
	---@type outline._symbols_test.BodyTestCase[]
	local tests = {
		{
			name = "document symbol",
			symbol = {
				kind = vim.lsp.protocol.SymbolKind.Function,
				name = "main",
				range = {
					start = { line = 0, character = 0 },
					["end"] = { line = 2, character = 1 },
				},
				selectionRange = {
					start = { line = 0, character = 5 },
					["end"] = { line = 0, character = 9 },
				},
			},
			want = { start_row = 0, end_row = 2 },
		},
		{
			name = "symbol information",
			symbol = {
				kind = vim.lsp.protocol.SymbolKind.Function,
				name = "main",
				location = {
					uri = "file:///main.go",
					range = {
						start = { line = 1, character = 0 },
						["end"] = { line = 3, character = 1 },
					},
				},
			},
			want = { start_row = 1, end_row = 3 },
		},
	}
	for _, tc in ipairs(tests) do
		t:run(tc.name, function(t)
			t:log(("test case: %s"):format(vim.inspect(tc)))
			local bufnr = new_buffer(t, { "func main() {", "", "}", "" })
			t:cleanup(function()
				vim.fn.setloclist(0, {}, "f")
			end)

			local entries = symbols.to_entries({ tc.symbol }, bufnr, "utf-16")
			vim.fn.setloclist(0, {}, " ", { items = entries })

			local got =
				vim.fn.getloclist(0, { items = 0 }).items[1].user_data.body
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

function suite.test_to_entries_exported(t)
	---@type outline._symbols_test.ExportedTestCase[]
	local tests = {
		{
			name = "default opts",
			symbols = {
				symbol("Function", "New"),
				symbol("Function", "_new"),
			},
			want = { true, true },
		},
		{
			name = "opts exported",
			symbols = {
				symbol("Function", "public"),
				symbol("Function", "_private"),
			},
			opts = {
				exported = function(name)
					return not vim.startswith(name, "_")
				end,
			},
			want = { true, false },
		},
		{
			name = "nested items",
			symbols = {
				symbol("Struct", "Foo", {
					symbol("Field", "Size"),
					symbol("Field", "name"),
				}),
			},
			opts = {
				exported = function(name)
					return name:match("^%u") ~= nil
				end,
			},
			want = { true, true, false },
		},
		{
			name = "opts exported after strip",
			symbols = {
				symbol("Method", "(*Foo).Bar"),
				symbol("Method", "(*Foo).bar"),
			},
			opts = {
				exported = function(name)
					return name:match("^%u") ~= nil
				end,
				strip = function(name)
					return (name:gsub("^%(%*?%w+%)%.", ""))
				end,
			},
			want = { true, false },
		},
	}
	for _, tc in ipairs(tests) do
		t:run(tc.name, function(t)
			t:log(("test case: %s"):format(vim.inspect(tc)))
			local bufnr = new_buffer(t, { "package foo" })

			local got = symbols.to_entries(tc.symbols, bufnr, "utf-16", tc.opts)

			local exported = vim.tbl_map(function(o)
				return o.user_data.exported
			end, got)
			if not vim.deep_equal(exported, tc.want) then
				t:error(
					("got %s, want %s"):format(
						vim.inspect(exported),
						vim.inspect(tc.want)
					)
				)
			end
		end)
	end
end

testing.main(suite)
