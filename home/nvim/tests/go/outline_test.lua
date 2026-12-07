-- Copyright 2026 Samvel Khalatyan. All rights reserved.
--
-- Use of this source code is governed by a BSD-style
-- license that can be found in the LICENSE file.

--# selene: allow(shadowing)
---@diagnostic disable: redefined-local

local testing = require("testing")
local outline = require("go.outline")

local suite = {}

function suite.test_exported(t)
	local tests = {
		{ name = "exported", symbol = "Foo", want = true },
		{ name = "unexported", symbol = "foo", want = false },
		{ name = "underscore", symbol = "_Foo", want = false },
	}
	for _, tc in ipairs(tests) do
		t:run(tc.name, function(t)
			t:log(("test case: %s"):format(vim.inspect(tc)))

			local got = outline.exported(tc.symbol)

			if got ~= tc.want then
				t:error(("got %s, want %s"):format(got, tc.want))
			end
		end)
	end
end

function suite.test_letter(t)
	local tests = {
		{ name = "function", kind = "Function", want = "F" },
		{ name = "method", kind = "Method", want = "M" },
		{ name = "struct", kind = "Struct", want = "S" },
		{ name = "kind without letter", kind = "Package", want = nil },
	}
	for _, tc in ipairs(tests) do
		t:run(tc.name, function(t)
			t:log(("test case: %s"):format(vim.inspect(tc)))

			local got = outline.letter(tc.kind)

			if got ~= tc.want then
				t:error(("got %s, want %s"):format(got, tc.want))
			end
		end)
	end
end

function suite.test_strip_receiver(t)
	local tests = {
		{
			name = "value receiver",
			symbol = "(Foo).String",
			kind = "Method",
			want = "String",
		},
		{
			name = "pointer receiver",
			symbol = "(*Foo).set",
			kind = "Method",
			want = "set",
		},
		{
			name = "method without receiver",
			symbol = "Read",
			kind = "Method",
			want = "Read",
		},
		{
			name = "not a method",
			symbol = "(Foo).String",
			kind = "Function",
			want = "(Foo).String",
		},
	}
	for _, tc in ipairs(tests) do
		t:run(tc.name, function(t)
			t:log(("test case: %s"):format(vim.inspect(tc)))

			local got = outline.strip_receiver(tc.symbol, tc.kind)

			if got ~= tc.want then
				t:error(("got %q, want %q"):format(got, tc.want))
			end
		end)
	end
end

testing.main(suite)
