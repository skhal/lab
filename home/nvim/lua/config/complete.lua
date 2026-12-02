-- Copyright 2026 Samvel Khalatyan. All rights reserved.
--
-- Use of this source code is governed by a BSD-style
-- license that can be found in the LICENSE file.

-- winborder also sets the border of LSP hover, signature help, and
-- diagnostic floats.
-- keep-sorted start
vim.o.pumborder = "rounded"
vim.o.pumwidth = 50
vim.o.winborder = "rounded"
-- keep-sorted end

vim.opt.completeopt:append({ "menuone", "preinsert" })

-- Let servers watch files changed outside of Neovim, e.g. by git checkout.
-- Neovim turns it off by default on Linux and BSD.
vim.lsp.config("*", {
	capabilities = {
		workspace = {
			didChangeWatchedFiles = {
				dynamicRegistration = true,
			},
		},
	},
})

-- enable_completion turns on LSP completion as you type in the buffer if the
-- client supports completion.
local function enable_completion(client, buf)
	if not client:supports_method("textDocument/completion") then
		return
	end
	vim.lsp.completion.enable(true, client.id, buf, { autotrigger = true })
end

vim.api.nvim_create_autocmd("LspAttach", {
	callback = function(args)
		local client = vim.lsp.get_client_by_id(args.data.client_id)
		if not client then
			return
		end
		enable_completion(client, args.buf)
	end,
})
