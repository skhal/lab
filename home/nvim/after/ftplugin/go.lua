-- Copyright 2026 Samvel Khalatyan. All rights reserved.
--
-- Use of this source code is governed by a BSD-style
-- license that can be found in the LICENSE file.

-- keep-sorted start
local generate = require("go.generate")
local location_list = require("go.location_list")
local related_file = require("go.related_file")
local selector = require("file.selector")
-- keep-sorted end

-- keep-sorted start
vim.bo.equalprg = "goimports"
vim.bo.expandtab = false
-- keep-sorted end

local function open_doc()
	local file = related_file.doc_of(vim.api.nvim_buf_get_name(0))
	if not file then
		return
	end
	vim.cmd.edit(file)
end

local function open_source()
	selector.pick(
		related_file.source_of(vim.api.nvim_buf_get_name(0)),
		vim.cmd.edit
	)
end

local function open_test()
	selector.pick(
		related_file.test_of(vim.api.nvim_buf_get_name(0)),
		vim.cmd.edit
	)
end

vim.keymap.set("n", "<localleader>rd", open_doc, { buffer = true })
vim.keymap.set("n", "<localleader>rs", open_source, { buffer = true })
vim.keymap.set("n", "<localleader>rt", open_test, { buffer = true })

vim.keymap.set("n", "<localleader>gen", generate.run_file, { buffer = true })

vim.api.nvim_create_autocmd("LspAttach", {
	callback = function(_)
		vim.keymap.set("n", "gO", function()
			vim.lsp.buf.document_symbol({
				on_list = location_list.on_list,
				loclist = true,
			})
		end, { buffer = true })
	end,
})
