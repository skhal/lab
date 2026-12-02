-- Copyright 2026 Samvel Khalatyan. All rights reserved.
--
-- Use of this source code is governed by a BSD-style
-- license that can be found in the LICENSE file.

--- Hierarchy of location items with structure fields and methods stored in
--- a structure block. It groups methods by structure type in method
--- declaration order, see [LocationTree.add].
---
--- A method may come before its receiver type, which is valid Go:
---
--- ```go
--- func (Foo) MethodA() {} // pending={Foo=true}
--- ...
--- type Foo struct {}      // pending={}
--- ```
---
--- The receiver type may also be declared in another file of the package, so
--- it stays pending.
---
---@class LocationTree
---@field items table[] top-level location items without fields and methods.
---@field structs table<string, {fields: table[], methods: table[]}> fields
---  and methods by struct type name.
---@field interfaces table<string, {methods: table[]}> methods by interface
---  type name.
---@field last_name string? last structure or interface type name.
---@field pending table<string, boolean> set of structure type names with a
---  method but no structure definition yet.
---@field private _adders table item handlers by item kind.
local LocationTree = {}
LocationTree.__index = LocationTree

--- Create an empty LocationTree.
---
---@return LocationTree tree empty tree.
function LocationTree.new()
	local o = {
		items = {},
		structs = {},
		interfaces = {},
		last_name = nil,
		pending = {},

		_adders = {
			default = LocationTree._add_item,
			kind = {
				-- keep-sorted start
				Class = LocationTree._add_struct,
				Field = LocationTree._add_field,
				Interface = LocationTree._add_interface,
				Method = LocationTree._add_method,
				Struct = LocationTree._add_struct,
				-- keep-sorted end
			},
		},
	}
	return setmetatable(o, LocationTree)
end

--- Add an item to the tree. Store field and method items under their
--- structure, in declaration order, and everything else in the items list.
---
---@param item table location item with `kind` and `ident`.
function LocationTree:add(item)
	local add = self._adders.kind[item.kind] or self._adders.default
	add(self, item)
end

function LocationTree:_add_item(item)
	table.insert(self.items, item)
end

-- _add_struct registers a structure to receive fields and methods. Keep in
-- mind that the structure may already exist if method declarations precede
-- type declaration.
function LocationTree:_add_struct(item)
	table.insert(self.items, item)
	if self.structs[item.ident] then
		self.pending[item.ident] = nil
	else
		self:_register_struct(item.ident)
	end
	self.last_name = item.ident
end

-- _add_interface registers an interface to receive methods. It stores the
-- interface type name in [self.last_name] to add interface methods, which do
-- not have a receiver and come right after the interface type declaration.
function LocationTree:_add_interface(item)
	table.insert(self.items, item)
	self.interfaces[item.ident] = {
		methods = {},
	}
	self.last_name = item.ident
end

function LocationTree:_register_struct(name)
	local struct = {
		fields = {},
		methods = {},
	}
	self.structs[name] = struct
	return struct
end

-- _add_field attaches a field to the structure.
function LocationTree:_add_field(item)
	table.insert(self.structs[self.last_name].fields, item)
end

-- _add_method attaches a method to the receiver type. Keep in mind that a
-- method can be declared before the receiver. If so, _add_method marks the
-- structure "pending".
function LocationTree:_add_method(item)
	local name = item.ident:match("^%(%*?(%w+)%)")
	if name ~= nil then
		self:_add_struct_method(item, name)
	else
		self:_add_interface_method(item)
	end
end

-- _add_struct_method adds a method item to the structure type name.
function LocationTree:_add_struct_method(item, name)
	local struct = self.structs[name]
	if not struct then
		struct = self:_register_struct(name)
		self.pending[name] = true
	end
	table.insert(struct.methods, item)
end

-- _add_interface_method adds a method to the interface type
-- [self.last_name].
function LocationTree:_add_interface_method(item)
	local interface = self.interfaces[self.last_name]
	table.insert(interface.methods, item)
end

--- Flattener of a LocationTree into a list of location items.
---
---@class LocationItemsCollector
---@field loctree LocationTree tree to flatten.
---@field items table[] collected location items.
---@field private _collectors table item handlers by item kind.
local LocationItemsCollector = {}
LocationItemsCollector.__index = LocationItemsCollector

--- Create a collector for a tree.
---
---@param lt LocationTree tree to flatten.
---@return LocationItemsCollector collector new collector.
function LocationItemsCollector.new(lt)
	local o = {
		loctree = lt,
		items = {},

		_collectors = {
			default = LocationItemsCollector._collect_item,
			kind = {
				-- keep-sorted start
				Class = LocationItemsCollector._collect_struct,
				Interface = LocationItemsCollector._collect_interface,
				Struct = LocationItemsCollector._collect_struct,
				-- keep-sorted end
			},
		},
	}
	return setmetatable(o, LocationItemsCollector)
end

--- Collect the tree items: every structure followed by its fields and
--- methods, then the methods of pending structures.
---
---@return table[] items flat list of location items.
function LocationItemsCollector:collect()
	self.items = {}
	for _, item in ipairs(self.loctree.items) do
		local c = self._collectors.kind[item.kind] or self._collectors.default
		c(self, item)
	end
	self:_collect_pending()
	return self.items
end

function LocationItemsCollector:_collect_item(item)
	table.insert(self.items, item)
end

function LocationItemsCollector:_collect_struct(item)
	table.insert(self.items, item)
	local struct = self.loctree.structs[item.ident]
	for _, f in ipairs(struct.fields) do
		table.insert(self.items, f)
	end
	for _, m in ipairs(struct.methods) do
		table.insert(self.items, m)
	end
end

function LocationItemsCollector:_collect_interface(item)
	table.insert(self.items, item)
	local interface = self.loctree.interfaces[item.ident]
	for _, m in ipairs(interface.methods) do
		table.insert(self.items, m)
	end
end

-- _collect_pending adds methods of the pending structures, sorted by the
-- structure type name to keep the order stable.
function LocationItemsCollector:_collect_pending()
	local names = vim.tbl_keys(self.loctree.pending)
	table.sort(names)
	for _, name in ipairs(names) do
		local struct = self.loctree.structs[name]
		for _, m in ipairs(struct.methods) do
			table.insert(self.items, m)
		end
	end
end

--- Flatten the tree into a list of items: every structure followed by its
--- fields and methods. Methods of pending structures go to the end.
---
---@return table[] items flat list of location items.
function LocationTree:flatten()
	return LocationItemsCollector.new(self):collect()
end

local M = {
	namespace = vim.api.nvim_create_namespace("go-loclist"),
	indentation = "  ",
	indent = {
		kind = {
			-- keep-sorted start
			Field = true,
			Method = true,
			-- keep-sorted end
		},
	},
	renames = {
		kind = {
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
	},
}

--- Show LSP document symbols in the location list, grouped by type. Use it
--- as the `on_list` handler of `vim.lsp.buf.document_symbol()`.
---
---@param opts table list of symbols from the LSP, see
---  `:help vim.lsp.LocationOpts.OnList`.
function M.on_list(opts)
	opts.title = "Document symbols"
	opts.items = M.group(opts.items)
	opts.quickfixtextfunc = M.quickfixtextfunc
	vim.fn.setloclist(opts.winid, {}, " ", opts)
	vim.cmd.lopen()
end

--- Group location items: structure fields and methods under their type, in
--- declaration order, and shorten the item text, see [M.rename].
---
---@param items table[] location items from the LSP.
---@return table[] items grouped location items.
function M.group(items)
	local lt = LocationTree.new()
	for _, item in ipairs(items) do
		item.ident = item.text:gsub("^%[%w+%] ", "")
		lt:add(item)
	end
	return vim.iter(lt:flatten())
		:map(function(o)
			return M.rename(o)
		end)
		:totable()
end

--- Replace the "[Kind]" prefix in the text of a location item with the kind
--- letter from [M.renames.kind]. Use a lowercase letter for unexported names
--- and indent fields and methods.
---
---@param opt table location item with `kind` and `ident`.
---@return table opt the same item with the new text.
function M.rename(opt)
	local kind = M.renames.kind[opt.kind] or opt.kind
	local name = opt.ident
	if opt.kind == "Method" then
		name = name:gsub("^%(%*?(%w+)%)%.", "")
	end
	if not name:match("^%u") then
		kind = kind:lower()
	end
	opt.text = ("%s %s"):format(kind, name)
	if M.indent.kind[opt.kind] then
		opt.text = M.indentation .. opt.text
	end
	return opt
end

--- Show only the item text in the location list window, see
--- `:help quickfix-window-function`.
---
---@param opts table location list and the range of items to format.
---@return string[] lines text of the items.
function M.quickfixtextfunc(opts)
	local loclist =
		vim.fn.getloclist(opts.winid, { id = opts.id, items = 0, qfbufnr = 1 })
	if opts.start_idx == 1 then
		vim.api.nvim_buf_clear_namespace(loclist.qfbufnr, M.namespace, 0, -1)
	end
	local formatted = {}
	for i = opts.start_idx, opts.end_idx do
		local item = loclist.items[i]
		table.insert(formatted, item.text)
	end
	vim.schedule(function()
		M.highlight(loclist.qfbufnr)
	end)
	return formatted
end

--- Highlight exported and unexported names in the location list buffer.
---
---@param bufnr integer location list buffer.
function M.highlight(bufnr)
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

return M
