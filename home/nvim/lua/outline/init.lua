-- Copyright 2026 Samvel Khalatyan. All rights reserved.
--
-- Use of this source code is governed by a BSD-style
-- license that can be found in the LICENSE file.

local symbols = require("outline.symbols")

---@class (exact) outline.Opts
---@field descend? fun(name: string, kind: string): boolean return true to
---  include children of the symbol in the outline.
---@field exported? fun(name: string): boolean return true if the name is
---  exported.
---@field letter? fun(kind: string): string? return the letter for the
---  SymbolKind name, such as "Method", or nil to use "?Method?".
---@field strip? fun(name: string, kind: string): string clean the name;
---  kind is the SymbolKind name, such as "Method".

local namespace = {
	outline = vim.api.nvim_create_namespace("outline"),
}

vim.api.nvim_set_hl(namespace.outline, "Exported", { link = "Normal" })
vim.api.nvim_set_hl(namespace.outline, "NotExported", { link = "NonText" })

---@class (private) outline.HighlightLine
---@field row integer 0-based buffer row.
---@field exported boolean true if the symbol is exported.

--- Highlight quickfixtextfunc lines.
---
---@param winid integer window identifier.
---@param qfbufnr integer quickfix buffer identifier.
---@param lines outline.HighlightLine[]
local function highlight(winid, qfbufnr, lines)
	if #lines == 0 then
		return
	end
	if
		qfbufnr == 0
		or not vim.api.nvim_buf_is_valid(qfbufnr)
		or not vim.api.nvim_win_is_valid(winid)
	then
		return
	end
	vim.api.nvim_buf_clear_namespace(
		qfbufnr,
		namespace.outline,
		lines[1].row,
		lines[#lines].row + 1
	)
	vim.api.nvim_win_set_hl_ns(winid, namespace.outline)
	for _, line in ipairs(lines) do
		local hl_group = line.exported and "Exported" or "NotExported"
		vim.api.nvim_buf_set_extmark(qfbufnr, namespace.outline, line.row, 0, {
			line_hl_group = hl_group,
		})
	end
end

--- Show only the item text in the location list window, see
--- `:help quickfix-window-function`.
---
---@param opts table location list and the range of items to format.
---@return string[] lines text of the items.
local function quickfixtextfunc(opts)
	local loclist =
		vim.fn.getloclist(opts.winid, { id = opts.id, items = 0, qfbufnr = 1 })
	local lines = {}
	local formatted = {}
	for i = opts.start_idx, opts.end_idx do
		local item = loclist.items[i]
		table.insert(lines, { row = i - 1, exported = item.user_data.exported })
		table.insert(formatted, item.text)
	end
	vim.schedule(function()
		highlight(opts.winid, loclist.qfbufnr, lines)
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

			---@type vim.fn.setqflist.what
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
