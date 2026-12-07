-- Copyright 2026 Samvel Khalatyan. All rights reserved.
--
-- Use of this source code is governed by a BSD-style
-- license that can be found in the LICENSE file.

--- Document outline for Python files.

local outline = require("outline")

local letter_by_kind = {
	-- keep-sorted start
	Class = "T",
	Constant = "D",
	Constructor = "C",
	Field = "F",
	Function = "F",
	Method = "M",
	Module = "K",
	Property = "P",
	Variable = "V",
	-- keep-sorted end
}

local M = {}

--- Return true if the name is public: a special method, such as __init__, or
--- a name that does not start with an underscore, else false.
---
---@param name string symbol name.
---@return boolean
function M.exported(name)
	return name:match("^__.+__$") ~= nil or not vim.startswith(name, "_")
end

--- Return the letter for a symbol kind, or nil if there is none.
---
---@param kind string SymbolKind name, such as "Method".
---@return string?
function M.letter(kind)
	return letter_by_kind[kind]
end

--- Show LSP document symbols in the location list, with Python rules for
--- public names and kind letters.
function M.open()
	outline.open({ exported = M.exported, letter = M.letter })
end

return M
