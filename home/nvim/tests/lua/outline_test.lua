-- Copyright 2026 Samvel Khalatyan. All rights reserved.
--
-- Use of this source code is governed by a BSD-style
-- license that can be found in the LICENSE file.

--# selene: allow(shadowing)
---@diagnostic disable: redefined-local

local testing = require("testing")
local outline = require("lua.outline")

local suite = {}

--- Test that only the module table and its public fields are exported.
---
---@param t testing.T
function suite.test_exported(t)
	local tests = {
		{ name = "module", symbol = "M", want = true },
		{ name = "module function", symbol = "M.foo", want = true },
		{ name = "module method", symbol = "M:foo", want = true },
		{ name = "module nested", symbol = "M.foo.bar", want = true },
		{ name = "module private function", symbol = "M._foo", want = false },
		{ name = "module private method", symbol = "M:_foo", want = false },
		{ name = "local", symbol = "foo", want = false },
		{ name = "local capitalized", symbol = "Foo", want = false },
		{ name = "local with module prefix", symbol = "Mfoo", want = false },
		{ name = "other table", symbol = "T.foo", want = false },
		{ name = "module without field", symbol = "M.", want = false },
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

--- Test that functions, methods, arrays, and objects hide their children.
---
---@param t testing.T
function suite.test_descend(t)
	local tests = {
		{ name = "array", kind = "Array", want = false },
		{ name = "function", kind = "Function", want = false },
		{ name = "method", kind = "Method", want = false },
		{ name = "object", kind = "Object", want = false },
		{ name = "variable", kind = "Variable", want = true },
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

--- Test the letters for symbol kinds.
---
---@param t testing.T
function suite.test_letter(t)
	local tests = {
		{ name = "array", kind = "Array", want = "D" },
		{ name = "boolean", kind = "Boolean", want = "D" },
		{ name = "function", kind = "Function", want = "F" },
		{ name = "method", kind = "Method", want = "M" },
		{ name = "number", kind = "Number", want = "D" },
		{ name = "object", kind = "Object", want = "O" },
		{ name = "string", kind = "String", want = "D" },
		{ name = "variable", kind = "Variable", want = "D" },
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
