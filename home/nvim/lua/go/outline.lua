-- Copyright 2026 Samvel Khalatyan. All rights reserved.
--
-- Use of this source code is governed by a BSD-style
-- license that can be found in the LICENSE file.

--- Document outline for Go files.

local outline = require("outline")

local letter_by_kind = {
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
}

local M = {}

--- Return true if the name is exported, i.e. it starts with a capital letter,
--- else false.
---
---@param name string symbol name.
---@return boolean
function M.exported(name)
	return name:match("^%u") ~= nil
end

--- Return the letter for a symbol kind, or nil if there is none.
---
---@param kind string SymbolKind name, such as "Method".
---@return string?
function M.letter(kind)
	return letter_by_kind[kind]
end

--- Strip the receiver from the method name, such as "(*Foo).Bar" to "Bar".
---
---@param name string symbol name.
---@param kind string SymbolKind name, such as "Method".
---@return string name name without the receiver if the kind is Method, else
---  the unmodified name.
function M.strip_receiver(name, kind)
	if kind == "Method" then
		return (name:gsub("^%(%*?(%w+)%)%.", ""))
	end
	return name
end

--- Show LSP document symbols in the location list, with Go rules for
--- exported names and method receivers.
function M.open()
	outline.open({
		exported = M.exported,
		letter = M.letter,
		strip = M.strip_receiver,
	})
end

return M
