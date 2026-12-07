-- Copyright 2026 Samvel Khalatyan. All rights reserved.
--
-- Use of this source code is governed by a BSD-style
-- license that can be found in the LICENSE file.

--- Internal implementation of the outline module.

---@class outline.Opts
---@field exported? fun(name: string): boolean return true if the name is
---  exported.
---@field letter? fun(kind: string): string? return the letter for the
---  SymbolKind name, such as "Method", or nil to use "?Method?".
---@field strip? fun(name: string, kind: string): string clean the name;
---  kind is the SymbolKind name, such as "Method".

---@class (private) outline.symbols.Item
---@field bufnr integer buffer number.
---@field name string document symbol name.
---@field kind integer document symbol kind.
---@field range vim.Range document symbol selection range.
---@field depth integer depth of the symbol, top-level is 0.

---@class (private) outline.symbols.Label
---@field item outline.symbols.Item
---@field letter string kind letter, lowercase for unexported names.
---@field name string name after opts.strip.
---@field prefix string indentation, empty for top-level items.

---@class (private) outline.symbols.Line
---@field text string formatted label.
---@field item outline.symbols.Item

local indentation = "  "

local default_opts = {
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

--- Convert a document symbol to an item.
---
---@param symbol lsp.DocumentSymbol|lsp.SymbolInformation
---@param bufnr integer
---@param encoding string
---@param depth integer
---@return outline.symbols.Item
local function new_item(symbol, bufnr, encoding, depth)
	local sym_range = symbol.selectionRange or symbol.location.range
	local range = vim.range.lsp(bufnr, sym_range, encoding)
	return {
		bufnr = bufnr,
		name = symbol.name,
		kind = symbol.kind,
		range = range,
		depth = depth,
	}
end

--- Convert hierarchical document symbols into a list of items.
---
---@param symbols lsp.DocumentSymbol[]|lsp.SymbolInformation[]
---@param bufnr integer
---@param encoding string
---@param depth integer
---@return outline.symbols.Item[]
local function flatten(symbols, bufnr, encoding, depth)
	local items = {}
	for _, symbol in ipairs(symbols) do
		table.insert(items, new_item(symbol, bufnr, encoding, depth))
		if symbol.children then
			vim.list_extend(
				items,
				flatten(symbol.children, bufnr, encoding, depth + 1)
			)
		end
	end
	return items
end

--- Label an item: take the kind letter, lowercase if opts.exported returns
--- false, clean the name with opts.strip, and indent by depth.
---
---@param item outline.symbols.Item
---@param opts outline.Opts
---@return outline.symbols.Label label display parts of the item.
local function to_label(item, opts)
	local kind = vim.lsp.protocol.SymbolKind[item.kind] or "?"
	local name = opts.strip(item.name, kind)
	local letter = opts.letter(kind) or default_opts.letter(kind)
	if not opts.exported(name) then
		letter = letter:lower()
	end
	return {
		-- keep-sorted start
		item = item,
		letter = letter,
		name = name,
		prefix = indentation:rep(item.depth),
		-- keep-sorted end
	}
end

--- Format a label into the "<prefix><letter> <name>" line.
---
---@param label outline.symbols.Label display parts of the item.
---@return outline.symbols.Line
local function format(label)
	local text = ("%s%s %s"):format(label.prefix, label.letter, label.name)
	return {
		item = label.item,
		text = text,
	}
end

--- Render a line to a quickfix entry.
---
---@param line outline.symbols.Line
---@return vim.quickfix.entry
local function render(line)
	local filename = vim.api.nvim_buf_get_name(line.item.bufnr)
	local entry = {
		filename = filename,
		text = line.text,

		lnum = line.item.range.start_row + 1,
		end_lnum = line.item.range.end_row + 1,
		col = line.item.range.start_col + 1,
		end_col = line.item.range.end_col + 1,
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
	local items = flatten(symbols, bufnr, encoding, 0)
	local function label(item)
		return to_label(item, opts)
	end
	return vim.iter(items):map(label):map(format):map(render):totable()
end

return M
