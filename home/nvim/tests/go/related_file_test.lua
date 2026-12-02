-- Copyright 2026 Samvel Khalatyan. All rights reserved.
--
-- Use of this source code is governed by a BSD-style
-- license that can be found in the LICENSE file.

local related_file = require("go.related_file")

-- The package under test, in a temporary folder.
local dir = vim.fn.tempname()
vim.fn.mkdir(dir, "p")
for _, name in ipairs({
	"bar.go",
	"doc.go",
	"foo.go",
	"foo_string.go",
	"foo_test.go",
}) do
	vim.fn.writefile({}, vim.fs.joinpath(dir, name))
end

-- Pick the first item, as if the user accepted the selection prompt.
---@diagnostic disable-next-line:duplicate-set-field
vim.ui.select = function(items, _, on_choice)
	on_choice(items[1])
end

local tests = {
	{
		name = "doc of source",
		fn = related_file.doc,
		from = "foo.go",
		want = "doc.go",
	},
	{
		name = "doc of doc",
		fn = related_file.doc,
		from = "doc.go",
		want = "doc.go",
	},
	{
		name = "test of source",
		fn = related_file.test,
		from = "foo.go",
		want = "foo_test.go",
	},
	{
		name = "test of test",
		fn = related_file.test,
		from = "foo_test.go",
		want = "foo_test.go",
	},
	{
		name = "test of doc",
		fn = related_file.test,
		from = "doc.go",
		want = "foo_test.go",
	},
	{
		name = "source of test",
		fn = related_file.source,
		from = "foo_test.go",
		want = "foo.go",
	},
	{
		name = "source of doc",
		fn = related_file.source,
		from = "doc.go",
		want = "bar.go",
	},
	{
		name = "source of source",
		fn = related_file.source,
		from = "foo.go",
		want = "bar.go",
	},
}

local failed = 0
for _, tc in ipairs(tests) do
	vim.cmd.edit(vim.fn.fnameescape(vim.fs.joinpath(dir, tc.from)))

	tc.fn()

	local got = vim.fs.basename(vim.api.nvim_buf_get_name(0))
	if got ~= tc.want then
		failed = failed + 1
		io.write(("FAIL %s: got %s, want %s\n"):format(tc.name, got, tc.want))
	end
end

vim.fn.delete(dir, "rf")
if failed > 0 then
	os.exit(1)
end
