-- Copyright 2026 Samvel Khalatyan. All rights reserved.
--
-- Use of this source code is governed by a BSD-style
-- license that can be found in the LICENSE file.

local related_file = require("python.related_file")
local outline = require("python.outline")

local function open_source()
	local file = related_file.source_of(vim.api.nvim_buf_get_name(0))
	if not file then
		return
	end
	vim.cmd.edit(file)
end

local function open_test()
	local file = related_file.test_of(vim.api.nvim_buf_get_name(0))
	if not file then
		return
	end
	vim.fn.mkdir(vim.fs.dirname(file), "p")
	vim.cmd.edit(file)
end

-- keep-sorted start
vim.keymap.set("n", "<localleader>rs", open_source, { buffer = true })
vim.keymap.set("n", "<localleader>rt", open_test, { buffer = true })
vim.keymap.set("n", "gO", outline.open, { buffer = true })
-- keep-sorted end
