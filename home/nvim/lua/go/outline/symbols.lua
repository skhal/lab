-- Copyright 2026 Samvel Khalatyan. All rights reserved.
--
-- Use of this source code is governed by a BSD-style
-- license that can be found in the LICENSE file.

--- Internal implementation of the go.outline module.

---@class (private) go.outline.symbols.Item
---@field bufnr integer buffer number.
---@field name string document symbol name.
---@field kind integer document symbol kind.
---@field range vim.Range document symbol selection range.
---@field depth integer depth of the symbol, top-level is 0.

---@class (private) go.outline.symbols.Label
---@field item go.outline.symbols.Item
---@field letter string kind letter, lowercase for unexported names.
---@field name string name without the receiver, such as "Bar".
---@field prefix string indentation, empty for top-level items.

---@class (private) go.outline.symbols.Line
---@field text string formatted label.
---@field item go.outline.symbols.Item

--- Convert a document symbol to an item.
---
---@param symbol lsp.DocumentSymbol|lsp.SymbolInformation
---@param bufnr integer
---@param encoding string
---@param depth integer
---@return go.outline.symbols.Item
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
---@return go.outline.symbols.Item[]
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

local config = {
	indentation = "  ",
	letter = {
		-- keep-sorted start
		Class = "T",
		Constant = "D",
		Field = "F",
		Function = "F",
		Interface = "I",
		Method = "M",
		Struct = "S",
		Variable = "V",
		-- keep-sorted end
	},
}

--- Remove the receiver from the method name.
---
---@param name string method name.
---@return string name method name without the receiver.
local function strip_receiver(name)
	return (name:gsub("^%(%*?(%w+)%)%.", ""))
end

--- Return true if the name is exported, else false. A name is exported in Go
--- if it starts with a capital letter.
---
---@param name string
---@return boolean
local function is_exported(name)
	return name:match("^%u") ~= nil
end

--- Label an item: take the kind letter, lowercase for unexported names, strip
--- the receiver from method names, and indent by depth.
---
---@param item go.outline.symbols.Item
---@return go.outline.symbols.Label label display parts of the item.
local function to_label(item)
	local kind = vim.lsp.protocol.SymbolKind[item.kind] or "?"
	local name = item.name
	if kind == "Method" then
		name = strip_receiver(name)
	end
	local letter = config.letter[kind] or kind
	if not is_exported(name) then
		letter = letter:lower()
	end
	return {
		-- keep-sorted start
		item = item,
		letter = letter,
		name = name,
		prefix = config.indentation:rep(item.depth),
		-- keep-sorted end
	}
end

--- Format a label into the "<prefix><letter> <name>" line.
---
---@param label go.outline.symbols.Label display parts of the item.
---@return go.outline.symbols.Line
local function format(label)
	local text = ("%s%s %s"):format(label.prefix, label.letter, label.name)
	return {
		item = label.item,
		text = text,
	}
end

--- Render a line to a quickfix entry.
---
---@param line go.outline.symbols.Line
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
---@return vim.quickfix.entry[]
function M.to_entries(symbols, bufnr, encoding)
	local items = flatten(symbols, bufnr, encoding, 0)
	return vim.iter(items):map(to_label):map(format):map(render):totable()
end

return M
