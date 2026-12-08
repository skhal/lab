-- Copyright 2026 Samvel Khalatyan. All rights reserved.
--
-- Use of this source code is governed by a BSD-style
-- license that can be found in the LICENSE file.

local symbols = require("outline._symbols")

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

--- Return true if the location list window is open in the current tab page.
--- The window may be closed, or open in another tab page, where getloclist()
--- reports it as 0.
---
---@param win integer location list window.
---@return boolean
local function is_loclist_win_open(win)
	return win ~= 0 and vim.api.nvim_win_is_valid(win)
end

--- Return true if the location list buffer exists. The location list buffer
--- may not exist when the location list was never displayed or the buffer was
--- wiped out.
---
---@param buf integer rendered location list buffer.
---@return boolean
local function is_loclist_buf_valid(buf)
	return buf ~= 0 and vim.api.nvim_buf_is_valid(buf)
end

---@class (exact, private) outline.Loclist
---@field win integer the location list window.
---@field buf integer rendered location list buffer.

--- Find the active location list window and the rendered location list buffer
--- for a given window and location list id. Return nil when the location list
--- window is not open, the location list is not rendered, or the active
--- location list window shows a different location list.
---
---@param win integer either the location list window or the window that owns
---  the location list.
---@param id integer location list identifier.
---@return outline.Loclist?
local function loclist_if_open(win, id)
	if not vim.api.nvim_win_is_valid(win) then
		return nil
	end
	local loclist = vim.fn.getloclist(win, { id = 0, winid = 0, qfbufnr = 0 })
	if loclist.id ~= id then
		-- the window shows another location list now, e.g. after :lolder or a
		-- newer list.
		return nil
	end
	if not is_loclist_win_open(loclist.winid) then
		return nil
	end
	if not is_loclist_buf_valid(loclist.qfbufnr) then
		return nil
	end
	return { win = loclist.winid, buf = loclist.qfbufnr }
end

---@class (private) outline.HighlightLine
---@field row integer 0-based buffer row.
---@field exported boolean true if the symbol is exported.

--- Highlight the outline location list.
---
---@param win integer either the location list window or the window that owns
---  the location list.
---@param id integer location list identifier.
---@param lines outline.HighlightLine[]
local function highlight(win, id, lines)
	if #lines == 0 then
		return
	end
	local loclist = loclist_if_open(win, id)
	if loclist == nil then
		return
	end
	vim.api.nvim_buf_clear_namespace(
		loclist.buf,
		namespace.outline,
		lines[1].row,
		lines[#lines].row + 1
	)
	vim.api.nvim_win_set_hl_ns(loclist.win, namespace.outline)
	for _, line in ipairs(lines) do
		local hl_group = line.exported and "Exported" or "NotExported"
		vim.api.nvim_buf_set_extmark(
			loclist.buf,
			namespace.outline,
			line.row,
			0,
			{ line_hl_group = hl_group }
		)
	end
end

---@class (private) outline.QuickfixTextFuncInfo
---  see [quickfix-window-function].
---@field quickfix integer set to 1 when called for a quickfix list and 0 when
---  called for a location list.
---@field winid integer for a location list, set to the id of the window with
---  the location list. For a quickfix list, set to 0. Can be used in
---  getloclist() to get the location list entry.
---@field id integer quickfix or location list identifier.
---@field start_idx integer index of the first entry for which text should be
---  returned.
---@field end_idx integer index of the last entry for which text should be
---  returned.

--- Show only the item text in the location list window, see
--- `:help quickfix-window-function`.
---
---@param opts outline.QuickfixTextFuncInfo location list and the range of
---  items to format.
---@return string[] lines text of the items.
local function quickfixtextfunc(opts)
	local loclist = vim.fn.getloclist(opts.winid, { id = opts.id, items = 0 })
	local lines = {}
	local formatted = {}
	for i = opts.start_idx, opts.end_idx do
		local item = loclist.items[i]
		table.insert(lines, { row = i - 1, exported = item.user_data.exported })
		table.insert(formatted, item.text)
	end
	vim.schedule(function()
		highlight(opts.winid, opts.id, lines)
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
