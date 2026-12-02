-- Copyright 2026 Samvel Khalatyan. All rights reserved.
--
-- Use of this source code is governed by a BSD-style
-- license that can be found in the LICENSE file.

--- Switch between the source and test Python files.
---
--- It assumes that the test file is *_test.py and located in a folder hierarchy
--- that is parallel to the source. Supported hierarchies are:
---
---		<root>/
---			src/path/a.py
---			tests/path/a_test.py
local RelatedFiles = {}
RelatedFiles.__index = RelatedFiles

--- Switch to the source file if the current buffer has Python test file open.
function RelatedFiles.source()
	local f = vim.fn.expand("%")
	if f:find("tests/.*_test%.py$") then
		f = f:gsub("tests/(.*)_test%.py$", "src/%1.py")
	else
		return
	end
	vim.cmd.edit(f)
end

--- Switch to the test file if the current buffer has Python source file open.
function RelatedFiles.test()
	local f = vim.fn.expand("%")
	if f:find("src/.*%.py$") then
		f = f:gsub("src/(.*)%.py$", "tests/%1_test.py")
	else
		return
	end
	vim.cmd.edit(f)
end

vim.keymap.set("n", "<localleader>rs", RelatedFiles.source, { buffer = true })
vim.keymap.set("n", "<localleader>rt", RelatedFiles.test, { buffer = true })
