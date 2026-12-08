-- Copyright 2026 Samvel Khalatyan. All rights reserved.
--
-- Use of this source code is governed by a BSD-style
-- license that can be found in the LICENSE file.

--- Internal implementation of the outline module.

local indentation = "  "

local default_opts = {
	descend = function()
		return true
	end,
	exported = function()
		return true
	end,
	letter = function(kind)
		return ("?%s?"):format(kind)
	end,
	strip = function(name)
		return name
	end,
}

---@class (private) outline._symbols.Item
---@field bufnr integer buffer number.
---@field name string document symbol name after opts.strip.
---@field kind string SymbolKind name, such as "Method", or "?" if unknown.
---@field range vim.Range document symbol selection range.
---@field body vim.Range document symbol range, including its body.
---@field depth integer depth of the symbol, top-level is 0.
---@field exported boolean true if opts.exported returns true for the name.

--- Rows of the symbol range in the entry user data.
---@class (exact, private) outline._symbols.Body
---@field start_row integer 0-based first row of the symbol range.
---@field end_row integer 0-based last row of the symbol range.

--- Convert a document symbol to an item: clean the name with opts.strip, and
--- check whether the clean name is exported with opts.exported.
---
---@param symbol lsp.DocumentSymbol|lsp.SymbolInformation
---@param bufnr integer
---@param encoding string
---@param depth integer
---@param opts outline.Opts
---@return outline._symbols.Item
local function new_item(symbol, bufnr, encoding, depth, opts)
	local range = vim.range.lsp(
		bufnr,
		symbol.selectionRange or symbol.location.range,
		encoding
	)
	local body =
		vim.range.lsp(bufnr, symbol.range or symbol.location.range, encoding)
	local kind = vim.lsp.protocol.SymbolKind[symbol.kind] or "?"
	local name = opts.strip(symbol.name, kind)
	return {
		bufnr = bufnr,
		name = name,
		kind = kind,
		range = range,
		body = body,
		depth = depth,
		exported = opts.exported(name),
	}
end

--- Convert hierarchical document symbols into a list of items.
---
---@param symbols lsp.DocumentSymbol[]|lsp.SymbolInformation[]
---@param bufnr integer
---@param encoding string
---@param depth integer
---@param opts outline.Opts
---@return outline._symbols.Item[]
local function flatten(symbols, bufnr, encoding, depth, opts)
	local items = {}
	for _, symbol in ipairs(symbols) do
		local item = new_item(symbol, bufnr, encoding, depth, opts)
		table.insert(items, item)
		if symbol.children and opts.descend(item.name, item.kind) then
			vim.list_extend(
				items,
				flatten(symbol.children, bufnr, encoding, depth + 1, opts)
			)
		end
	end
	return items
end

---@class (private) outline._symbols.Label
---@field item outline._symbols.Item
---@field letter string kind letter, lowercase for unexported names.
---@field name string item name.
---@field prefix string indentation, empty for top-level items.

--- Label an item: take the kind letter, lowercase for unexported items, and
--- indent by depth.
---
---@param item outline._symbols.Item
---@param opts outline.Opts
---@return outline._symbols.Label label display parts of the item.
local function to_label(item, opts)
	local letter = opts.letter(item.kind) or default_opts.letter(item.kind)
	if not item.exported then
		letter = letter:lower()
	end
	return {
		-- keep-sorted start
		item = item,
		letter = letter,
		name = item.name,
		prefix = indentation:rep(item.depth),
		-- keep-sorted end
	}
end

---@class (private) outline._symbols.Line
---@field text string formatted label.
---@field item outline._symbols.Item

--- Format a label into the "<prefix><letter> <name>" line.
---
---@param label outline._symbols.Label display parts of the item.
---@return outline._symbols.Line
local function format(label)
	local text = ("%s%s %s"):format(label.prefix, label.letter, label.name)
	return {
		item = label.item,
		text = text,
	}
end

--- Render a line to a quickfix entry. See [setqflist-what] for the structure of
--- the entry.
---
---@param line outline._symbols.Line
---@return vim.quickfix.entry
local function render(line)
	-- vim.Range loses its fields in the getloclist() round trip, so store
	-- plain rows.
	---@type outline._symbols.Body
	local body = {
		start_row = line.item.body.start_row,
		end_row = line.item.body.end_row,
	}
	local entry = {
		bufnr = line.item.bufnr,
		text = line.text,

		lnum = line.item.range.start_row + 1,
		end_lnum = line.item.range.end_row + 1,
		col = line.item.range.start_col + 1,
		end_col = line.item.range.end_col + 1,

		user_data = {
			exported = line.item.exported,
			body = body,
		},
	}
	return entry
end

local M = {}

--- Parse document symbols, generate labels, format the text, and render to
--- quickfix format.
---
---@param symbols lsp.DocumentSymbol[]|lsp.SymbolInformation[]
---@param bufnr integer buffer number.
---@param encoding 'utf-8'|'utf-16'|'utf-32'
---@param opts? outline.Opts
---@return vim.quickfix.entry[]
function M.to_entries(symbols, bufnr, encoding, opts)
	opts = vim.tbl_extend("keep", opts or {}, default_opts)
	local items = flatten(symbols, bufnr, encoding, 0, opts)
	local function label(item)
		return to_label(item, opts)
	end
	return vim.iter(items):map(label):map(format):map(render):totable()
end

return M
