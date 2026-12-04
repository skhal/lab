-- Copyright 2026 Samvel Khalatyan. All rights reserved.
--
-- Use of this source code is governed by a BSD-style
-- license that can be found in the LICENSE file.

--# selene: allow(shadowing)
---@diagnostic disable: redefined-local

local testing = require("testing")
local location_list = require("go.location_list")

--- Test case.
---
---@class go.location_list_test.TestCase
---@field name string case name.
---@field items table[] LSP location items, see item().
---@field want string[] list of expected items.

local function item(kind, ident)
	return { kind = kind, text = ("[%s] %s"):format(kind, ident) }
end

local suite = {}

function suite.test_location_list(t)
	---@type go.location_list_test.TestCase[]
	local tests = {
		{
			name = "top-level items",
			items = {
				item("Function", "New"),
				item("Constant", "limit"),
			},
			want = { "F New", "d limit" },
		},
		{
			name = "struct with fields and methods",
			items = {
				item("Struct", "Foo"),
				item("Field", "name"),
				item("Method", "(Foo).String"),
				item("Method", "(*Foo).set"),
			},
			want = { "S Foo", "  f name", "  M String", "  m set" },
		},
		{
			name = "method before struct",
			items = {
				item("Method", "(*Foo).Late"),
				item("Struct", "Foo"),
				item("Field", "name"),
			},
			want = { "S Foo", "  f name", "  M Late" },
		},
		{
			name = "interface methods",
			items = {
				item("Interface", "Reader"),
				item("Method", "Read"),
			},
			want = { "I Reader", "  M Read" },
		},
		{
			name = "method of undeclared receiver",
			items = {
				item("Function", "New"),
				item("Method", "(*Bar).Orphan"),
			},
			want = { "F New", "  M Orphan" },
		},
		{
			name = "undeclared receivers sorted by name",
			items = {
				item("Method", "(*Zed).A"),
				item("Method", "(*Bar).B"),
			},
			want = { "  M B", "  M A" },
		},
	}
	for _, tc in ipairs(tests) do
		t:run(tc.name, function(t)
			t:log(("test case: %s"):format(vim.inspect(tc)))
			local items = vim.deepcopy(tc.items)

			local got = vim.iter(location_list.group(items))
				:map(location_list.rename)
				:totable()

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

testing.main(suite)
