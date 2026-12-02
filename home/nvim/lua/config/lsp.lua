-- Copyright 2026 Samvel Khalatyan. All rights reserved.
--
-- Use of this source code is governed by a BSD-style
-- license that can be found in the LICENSE file.

-- keep-sorted start
vim.lsp.enable("ansiblels")
vim.lsp.enable("buf_ls")
vim.lsp.enable("clangd")
vim.lsp.enable("gopls")
vim.lsp.enable("lua_ls")
vim.lsp.enable("pyrefly")
vim.lsp.enable("ruff")
vim.lsp.enable("superhtml")
vim.lsp.enable("tombi")
vim.lsp.enable("typos_lsp")
vim.lsp.enable("vtsls")
-- keep-sorted end

-- Diagnostics do not depend on LSP, so the toggle is global.
vim.keymap.set("n", "gK", function()
	local new_config = not vim.diagnostic.config().virtual_lines
	vim.diagnostic.config({ virtual_lines = new_config })
end, { desc = "Toggle diagnostic virtual_lines" })

-- map_call_hierarchy maps the incoming and outgoing calls in the buffer if
-- the client supports call hierarchy. Both start with the
-- prepareCallHierarchy request.
local function map_call_hierarchy(client, buf)
	if not client:supports_method("textDocument/prepareCallHierarchy") then
		return
	end
	vim.keymap.set("n", "<localleader>csi", vim.lsp.buf.incoming_calls, {
		buffer = buf,
		desc = "Incoming calls",
	})
	vim.keymap.set("n", "<localleader>cso", vim.lsp.buf.outgoing_calls, {
		buffer = buf,
		desc = "Outgoing calls",
	})
end

-- Neovim maps K to hover, insert <C-s> to signature help, and gr* to other
-- LSP functions in buffers with LSP, see :help lsp-defaults. Add the maps it
-- lacks the same way: one function per feature, which checks that the client
-- supports it.
vim.api.nvim_create_autocmd("LspAttach", {
	callback = function(args)
		local client = vim.lsp.get_client_by_id(args.data.client_id)
		if not client then
			return
		end
		map_call_hierarchy(client, args.buf)
	end,
})
