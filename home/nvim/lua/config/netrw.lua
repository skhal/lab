-- Copyright 2026 Samvel Khalatyan. All rights reserved.
--
-- Use of this source code is governed by a BSD-style
-- license that can be found in the LICENSE file.

local netrw = require("netrw")

vim.keymap.set("n", "<localleader>fe", netrw.Open)

-- g:netrw_chgwin is a window number set by :Lexplore. It is global but window
-- numbers are per tab, so a stale value breaks opening files from netrw in
-- another tab (E471 in NetrwBrowseChgDir). Keep the value per tab: save it
-- when leaving a tab and restore it when entering.
local group = vim.api.nvim_create_augroup("config-netrw", { clear = true })

vim.api.nvim_create_autocmd("TabLeave", {
	group = group,
	callback = function()
		vim.t.netrw_chgwin = vim.g.netrw_chgwin
		vim.g.netrw_chgwin = -1
	end,
})

vim.api.nvim_create_autocmd("TabEnter", {
	group = group,
	callback = function()
		vim.g.netrw_chgwin = vim.t.netrw_chgwin or -1
	end,
})
