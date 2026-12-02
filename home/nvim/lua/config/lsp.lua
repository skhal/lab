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

vim.diagnostic.config({
	float = { border = "rounded" },
})

vim.api.nvim_create_autocmd("LspAttach", {
	callback = function(_)
		vim.keymap.set("n", "gK", function()
			local new_config = not vim.diagnostic.config().virtual_lines
			vim.diagnostic.config({ virtual_lines = new_config })
		end, { desc = "Toggle diagnostic virtual_lines" })
		vim.keymap.set(
			"n",
			"<localleader>csi",
			vim.lsp.buf.incoming_calls,
			{ desc = "Incoming calls" }
		)
		vim.keymap.set(
			"n",
			"<localleader>cso",
			vim.lsp.buf.outgoing_calls,
			{ desc = "Outgoing calls" }
		)
		vim.keymap.set("n", "K", function()
			vim.lsp.buf.hover({ border = "rounded" })
		end, { desc = "Hover documentation" })
		vim.keymap.set("i", "<c-s>", function()
			vim.lsp.buf.signature_help({ border = "rounded" })
		end, { desc = "Signature help" })
	end,
})
