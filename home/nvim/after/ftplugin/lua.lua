-- Copyright 2026 Samvel Khalatyan. All rights reserved.
--
-- Use of this source code is governed by a BSD-style
-- license that can be found in the LICENSE file.

local outline = require("lua.outline")

-- keep-sorted start
vim.bo.equalprg = "stylua --stdin-filepath=% -"
vim.bo.expandtab = false
-- keep-sorted end

vim.keymap.set("n", "gO", outline.open, { buffer = true })
