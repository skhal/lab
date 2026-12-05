-- Copyright 2026 Samvel Khalatyan. All rights reserved.
--
-- Use of this source code is governed by a BSD-style
-- license that can be found in the LICENSE file.

--- Internal implementation of the go.location_list module.

--- Location item from the LSP with its identifier and kind, see [group].
--- The wrapper leaves the item unchanged.
---
---@class go.location_list.LocationItemWrapper
---@field ident string item text without the "[Kind] " prefix, such as
---  "(*Foo).Bar".
---@field kind string item kind, such as "Method".
---@field item table location item from the LSP.

--- Display parts of a location item, see [label] and [format].
---
---@class go.location_list.Label
---@field item table location item from the LSP.
---@field letter string kind letter, lowercase for unexported names.
---@field name string name without the receiver, such as "Bar".
---@field prefix string indentation, empty for top-level items.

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
---@class go.location_list.LocationTree
---@field items go.location_list.LocationItemWrapper[] top-level items
---  without fields and methods.
---@field structs table<string, {fields: go.location_list.LocationItemWrapper[], methods: go.location_list.LocationItemWrapper[]}>
---  fields and methods by struct type name.
---@field interfaces table<string, {methods: go.location_list.LocationItemWrapper[]}>
---  methods by interface type name.
---@field last_name string? last structure or interface type name.
---@field pending table<string, boolean> set of structure type names with a
---  method but no structure definition yet.
---@field private _adders table item handlers by item kind.
local LocationTree = {}
LocationTree.__index = LocationTree

--- Create an empty LocationTree.
---
---@return go.location_list.LocationTree tree empty tree.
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
---@param item go.location_list.LocationItemWrapper wrapped location item.
function LocationTree:add(item)
	local add = self._adders.kind[item.kind] or self._adders.default
	add(self, item)
end

function LocationTree:_add_item(item)
	table.insert(self.items, item)
end

--- Register a structure to receive fields and methods. The structure may
--- already exist if method declarations precede type declaration.
---
---@param item go.location_list.LocationItemWrapper wrapped location item.
function LocationTree:_add_struct(item)
	table.insert(self.items, item)
	if self.structs[item.ident] then
		self.pending[item.ident] = nil
	else
		self:_register_struct(item.ident)
	end
	self.last_name = item.ident
end

--- Register an interface to receive methods. Store the interface type name in
--- [self.last_name] to add interface methods, which do not have a receiver and
--- come right after the interface type declaration.
---
---@param item go.location_list.LocationItemWrapper wrapped location item.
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

--- Attach a field to the structure.
---
---@param item go.location_list.LocationItemWrapper wrapped location item.
function LocationTree:_add_field(item)
	table.insert(self.structs[self.last_name].fields, item)
end

--- Attach a method to the receiver type. Mark the structure "pending" if a
--- method is declared before the receiver.
---
---@param item go.location_list.LocationItemWrapper wrapped location item.
function LocationTree:_add_method(item)
	local name = item.ident:match("^%(%*?(%w+)%)")
	if name ~= nil then
		self:_add_struct_method(item, name)
	else
		self:_add_interface_method(item)
	end
end

--- Add the method item to the structure type name.
---
---@param item go.location_list.LocationItemWrapper wrapped location item.
---@param name string name of the structure.
function LocationTree:_add_struct_method(item, name)
	local struct = self.structs[name]
	if not struct then
		struct = self:_register_struct(name)
		self.pending[name] = true
	end
	table.insert(struct.methods, item)
end

--- Add a method to the interface type [self.last_name].
---
---@param item go.location_list.LocationItemWrapper wrapped location item.
function LocationTree:_add_interface_method(item)
	local interface = self.interfaces[self.last_name]
	table.insert(interface.methods, item)
end

--- Flattener of a LocationTree into a list of location items.
---
---@class go.location_list.LocationItemsCollector
---@field loctree go.location_list.LocationTree tree to flatten.
---@field items go.location_list.LocationItemWrapper[] collected items.
---@field private _collectors table item handlers by item kind.
local LocationItemsCollector = {}
LocationItemsCollector.__index = LocationItemsCollector

--- Create a collector for a tree.
---
---@param lt go.location_list.LocationTree tree to flatten.
---@return go.location_list.LocationItemsCollector collector new collector.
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
---@return go.location_list.LocationItemWrapper[] items flat list of items.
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
---@return go.location_list.LocationItemWrapper[] items flat list of items.
function LocationTree:flatten()
	return LocationItemsCollector.new(self):collect()
end

local config = {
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

--- Group location items: structure fields and methods under their type, in
--- declaration order. Wrap the items and leave them unchanged.
---
---@param items table[] location items from the LSP.
---@return go.location_list.LocationItemWrapper[] items grouped items.
local function group(items)
	local lt = LocationTree.new()
	for _, item in ipairs(items) do
		lt:add({
			-- keep-sorted start
			ident = (item.text:gsub("^%[%w+%] ", "")),
			item = item,
			kind = item.kind,
			-- keep-sorted end
		})
	end
	return lt:flatten()
end

--- Label a wrapped location item: take the kind letter from
--- [config.renames.kind], lowercase for unexported names, strip the receiver
--- from method names, and indent fields and methods.
---
---@param item go.location_list.LocationItemWrapper wrapped location item.
---@return go.location_list.Label label display parts of the item.
local function label(item)
	local letter = config.renames.kind[item.kind] or item.kind
	local name = item.ident
	if item.kind == "Method" then
		name = name:gsub("^%(%*?(%w+)%)%.", "")
	end
	if not name:match("^%u") then
		letter = letter:lower()
	end
	return {
		-- keep-sorted start
		item = item.item,
		letter = letter,
		name = name,
		prefix = config.indent.kind[item.kind] and config.indentation or "",
		-- keep-sorted end
	}
end

--- Format a label into the "<prefix><letter> <name>" text of a copy of the
--- location item.
---
---@param lbl go.location_list.Label display parts of the item.
---@return table item copy of the location item with the new text.
local function format(lbl)
	local text = ("%s%s %s"):format(lbl.prefix, lbl.letter, lbl.name)
	return vim.tbl_extend("force", lbl.item, { text = text })
end

local M = {}

--- Convert LSP location items to list items: group fields and methods under
--- their type, and label each item as "<prefix><letter> <name>".
---
---@param items table[] location items from the LSP.
---@return table[] items copies of the items with the new text.
function M.items(items)
	return vim.iter(group(items)):map(label):map(format):totable()
end

return M
