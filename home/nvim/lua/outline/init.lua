-- Copyright 2026 Samvel Khalatyan. All rights reserved.
--
-- Use of this source code is governed by a BSD-style
-- license that can be found in the LICENSE file.

local symbols = require("outline.symbols")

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

--- Show LSP document symbols in the location list.
---
---@param opts? outline.Opts
function M.open(opts)
	local client = vim.lsp.get_clients({
		bufnr = 0,
		method = "textDocument/documentSymbol",
	})[1]

	if not client then
		vim.notify(
			"outline: failed to get LSP client that supports"
				.. " textDocument/documentSymbol.",
			vim.log.levels.ERROR
		)
		return
	end

	-- Capture the window before the request: focus may change while the request
	-- is in flight.
	local winid = vim.api.nvim_get_current_win()

	client:request(
		"textDocument/documentSymbol",
		{ textDocument = vim.lsp.util.make_text_document_params() },
		function(err, res, ctx)
			if err then
				vim.notify(
					"outline: failed to get document symbols -- " .. err.message,
					vim.log.levels.ERROR
				)
				return
			end

			if not res or vim.tbl_isempty(res) then
				vim.notify("outline: no symbols found", vim.log.levels.INFO)
				return
			end

			local qfwhat = {
				title = "Document outline",
				items = symbols.to_entries(
					res,
					ctx.bufnr,
					client.offset_encoding,
					opts
				),
				quickfixtextfunc = quickfixtextfunc,
			}

			vim.fn.setloclist(winid, {}, " ", qfwhat)
			vim.api.nvim_win_call(winid, vim.cmd.lopen)
		end
	)
end

return M
