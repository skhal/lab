-- Copyright 2026 Samvel Khalatyan. All rights reserved.
--
-- Use of this source code is governed by a BSD-style
-- license that can be found in the LICENSE file.

local location_list = require("go.location_list")

local function item(kind, ident)
	return { kind = kind, text = ("[%s] %s"):format(kind, ident) }
end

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

local failed = 0
for _, tc in ipairs(tests) do
	local items = vim.deepcopy(tc.items)

	local got = location_list.group(items)

	local texts = vim.tbl_map(function(o)
		return o.text
	end, got)
	if not vim.deep_equal(texts, tc.want) then
		failed = failed + 1
		io.write(
			("FAIL %s: got {%s}, want {%s}\n"):format(
				tc.name,
				table.concat(texts, ", "),
				table.concat(tc.want, ", ")
			)
		)
	end
end

if failed > 0 then
	os.exit(1)
end
