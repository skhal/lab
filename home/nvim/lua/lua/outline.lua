-- Copyright 2026 Samvel Khalatyan. All rights reserved.
--
-- Use of this source code is governed by a BSD-style
-- license that can be found in the LICENSE file.

--- Document outline for Lua files.

local outline = require("outline")

local letter_by_kind = {
	-- keep-sorted start
	Array = "D",
	Boolean = "D",
	Function = "F",
	Method = "M",
	Number = "D",
	Object = "O",
	String = "D",
	Variable = "D",
	-- keep-sorted end
}

local skip_descend = {
	-- keep-sorted start
	Array = true,
	Function = true,
	Method = true,
	Object = true,
	-- keep-sorted end
}

local M = {}

--- Return true if the name is exported, i.e. belongs to the module and does not
--- start with an underscore, assuming the module name is M.
---
---@param name string symbol name.
---@return boolean
function M.exported(name)
	return name == "M" or name:match("^M[:%.][^_]") ~= nil
end

--- Return false for functions, methods, arrays, and objects to skip their
--- children, such as local variables, nested functions, array items, and table
--- fields, else true.
---
---@param _ string stripped symbol name.
---@param kind string symbol kind name, such as "Method".
---@return boolean
function M.descend(_, kind)
	return not skip_descend[kind]
end

--- Return the letter for a symbol kind, or nil if there is none.
---
---@param kind string SymbolKind name, such as "Method".
---@return string?
function M.letter(kind)
	return letter_by_kind[kind]
end

--- Show LSP document symbols in the location list, with Lua rules for public
--- names and kind letters. Skip function, method, array, and object children,
--- such as local variables, nested functions, array items, and table fields.
function M.open()
	outline.open({
		-- keep-sorted start
		descend = M.descend,
		exported = M.exported,
		letter = M.letter,
		-- keep-sorted end
	})
end

return M
