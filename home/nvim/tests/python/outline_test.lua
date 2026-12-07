-- Copyright 2026 Samvel Khalatyan. All rights reserved.
--
-- Use of this source code is governed by a BSD-style
-- license that can be found in the LICENSE file.

--# selene: allow(shadowing)
---@diagnostic disable: redefined-local

local testing = require("testing")
local outline = require("python.outline")

local suite = {}

function suite.test_exported(t)
	local tests = {
		{ name = "public", symbol = "foo", want = true },
		{ name = "public capitalized", symbol = "Foo", want = true },
		{ name = "private", symbol = "_foo", want = false },
		{ name = "name mangled", symbol = "__foo", want = false },
		{ name = "trailing underscores", symbol = "foo__", want = true },
		{ name = "special method", symbol = "__init__", want = true },
		{ name = "double underscore", symbol = "__", want = false },
		{ name = "quadruple underscore", symbol = "____", want = false },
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

function suite.test_descend(t)
	local tests = {
		{ name = "class", kind = "Class", want = true },
		{ name = "function", kind = "Function", want = false },
		{ name = "method", kind = "Method", want = false },
		{ name = "module", kind = "Module", want = true },
	}
	for _, tc in ipairs(tests) do
		t:run(tc.name, function(t)
			t:log(("test case: %s"):format(vim.inspect(tc)))

			local got = outline.descend("foo", tc.kind)

			if got ~= tc.want then
				t:error(("got %s, want %s"):format(got, tc.want))
			end
		end)
	end
end

function suite.test_letter(t)
	local tests = {
		{ name = "class", kind = "Class", want = "T" },
		{ name = "constructor", kind = "Constructor", want = "C" },
		{ name = "method", kind = "Method", want = "M" },
		{ name = "module", kind = "Module", want = "K" },
		{ name = "property", kind = "Property", want = "P" },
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

testing.main(suite)
