-- Copyright 2026 Samvel Khalatyan. All rights reserved.
--
-- Use of this source code is governed by a BSD-style
-- license that can be found in the LICENSE file.

-- keep-sorted start
local loclist = require("outline._loclist")
local symbols = require("outline._symbols")
-- keep-sorted end

---@class (exact) outline.Opts
---
--- Return true to include children of the symbol in the outline.
---@field descend? fun(name: string, kind: string): boolean
---
--- Return true if the name is exported.
---@field exported? fun(name: string): boolean
---
--- Return the letter for the SymbolKind name, such as "Method", or nil to use
--- "?Method?".
---@field letter? fun(kind: string): string?
---
--- Clean the name; kind is the SymbolKind name, such as "Method".
---@field strip? fun(name: string, kind: string): string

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
				quickfixtextfunc = loclist.quickfixtextfunc,
			}

			vim.fn.setloclist(winid, {}, " ", qfwhat)
			loclist.watch_diagnostics(
				winid,
				ctx.bufnr,
				vim.fn.getloclist(winid, { id = 0 }).id
			)

			vim.api.nvim_win_call(winid, function()
				vim.cmd.lopen({
					count = 25,
					mods = { split = "topleft", vertical = true },
				})
			end)
		end
	)
end

return M
