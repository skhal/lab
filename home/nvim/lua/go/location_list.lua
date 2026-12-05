-- Copyright 2026 Samvel Khalatyan. All rights reserved.
--
-- Use of this source code is governed by a BSD-style
-- license that can be found in the LICENSE file.

local tree = require("go.location_list.tree")

local namespace = vim.api.nvim_create_namespace("go-loclist")

--- Highlight exported and unexported names in the location list buffer.
---
---@param bufnr integer location list buffer.
local function highlight(bufnr)
	vim.api.nvim_buf_call(bufnr, function()
		vim.cmd([[
			syn clear

			syn match		qfTop			/^\w \l\w*$/
			syn match		qfTopExp	/^\w \u\w*$/

			syn match		qfSub			/^\s\+\w \l\w*$/
			syn match		qfSubExp	/^\s\+\w \u\w*$/

			hi def link qfUnexported NonText
			hi def link qfExported Normal

			hi def link qfTop	qfUnexported
			hi def link qfSub	qfUnexported

			hi def link qfTopExp qfExported
			hi def link qfSubExp qfExported
		]])
	end)
end

--- Show only the item text in the location list window, see
--- `:help quickfix-window-function`.
---
---@param opts table location list and the range of items to format.
---@return string[] lines text of the items.
local function quickfixtextfunc(opts)
	local loclist =
		vim.fn.getloclist(opts.winid, { id = opts.id, items = 0, qfbufnr = 1 })
	if opts.start_idx == 1 then
		vim.api.nvim_buf_clear_namespace(loclist.qfbufnr, namespace, 0, -1)
	end
	local formatted = {}
	for i = opts.start_idx, opts.end_idx do
		local item = loclist.items[i]
		table.insert(formatted, item.text)
	end
	vim.schedule(function()
		highlight(loclist.qfbufnr)
	end)
	return formatted
end

local M = {}

--- Show LSP document symbols in the location list, grouped by type. Use it
--- as the `on_list` handler of `vim.lsp.buf.document_symbol()`.
---
---@param opts table list of symbols from the LSP, see
---  `:help vim.lsp.LocationOpts.OnList`.
function M.on_list(opts)
	opts.title = "Document symbols"

	local items = tree.group(opts.items)
	opts.items = vim.iter(items):map(tree.label):map(tree.format):totable()

	opts.quickfixtextfunc = quickfixtextfunc

	vim.fn.setloclist(opts.winid, {}, " ", opts)
	vim.cmd.lopen()
end

return M
