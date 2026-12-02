-- Copyright 2026 Samvel Khalatyan. All rights reserved.
--
-- Use of this source code is governed by a BSD-style
-- license that can be found in the LICENSE file.

vim.bo.equalprg = "clang-format21 -assume-filename=%"

local selector = require("file.selector")

local function select_proto()
	local file = vim.fn.expand("%")
	selector.select(file, { pattern = "*.proto" }, vim.cmd.edit)
end

vim.keymap.set("n", "<localleader>rs", select_proto, { buffer = true })

local generate = require("go.generate")

vim.keymap.set("n", "<localleader>gen", generate.run_package, { buffer = true })
