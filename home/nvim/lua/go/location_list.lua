-- Copyright 2026 Samvel Khalatyan. All rights reserved.
--
-- Use of this source code is governed by a BSD-style
-- license that can be found in the LICENSE file.

-- LocationTree is a hierarchy of location items with structure fields and
-- methods stored in a structure block. It helps group methods by structure
-- type in method declaration order, see [LocationTree.add].
local LocationTree = {}
LocationTree.__index = LocationTree

function LocationTree.new()
	local o = {
		-- items is a list of top-level location items excluding fields and
		-- methods.
		items = {},

		-- structs is a map of struct type name to the fields and methods.
		-- LocationTree uses it to group methods by receiver.
		structs = {},

		-- interfaces is a map of interface type name to the methods.
		-- LocationTree uses it to group interface methods by interface.
		interfaces = {},

		-- last_name is the last structure or interface type name.
		last_name = nil,

		-- pending is a set of structure type names that had a method
		-- declaration but no structure definition yet. The following code is
		-- a valid Go code with a method declared before the receiver type:
		--
		--	func (Foo) MethodA() {} // pending={Foo=true}
		--	...
		--	type Foo struct {}      // pending={}
		--
		-- The receiver type may also be declared in another file of the
		-- package, so it stays pending.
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

-- add introduces an item into the LocationTree. It stores field and method
-- items under structures, in the order of declaration. Everything else goes
-- into the items list.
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

local LocationItemsCollector = {}
LocationItemsCollector.__index = LocationItemsCollector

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

-- flatten returns the items list with every structure expanded with fields
-- and then methods. Any pending structures go to the end of the list.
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

function M.on_list(opts)
	opts.title = "Document symbols"
	opts.items = M.group(opts.items)
	opts.quickfixtextfunc = M.quickfixtextfunc
	vim.fn.setloclist(opts.winid, {}, " ", opts)
	vim.cmd.lopen()
end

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

-- rename replaces the "[Kind]" prefix in the location list items text with
-- abbreviated kind letter from [M.renames.kind].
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

-- quickfixtextfunc shows only item text in the location list window.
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
