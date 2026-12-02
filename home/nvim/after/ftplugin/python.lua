-- Copyright 2026 Samvel Khalatyan. All rights reserved.
--
-- Use of this source code is governed by a BSD-style
-- license that can be found in the LICENSE file.

--- Switch between Python source and test files. The test of path/a.py is
--- path/a_test.py in a parallel tests/ hierarchy:
---
---		<root>/src/path/a.py
---		<root>/tests/path/a_test.py

--- Open to the source of the Python test in the current buffer.
local function source()
	local f = vim.fn.expand("%")
	if f:find("tests/.*_test%.py$") then
		f = f:gsub("tests/(.*)_test%.py$", "src/%1.py")
	else
		return
	end
	vim.cmd.edit(f)
end

--- Open to the test of the Python source in the current buffer.
local function test()
	local f = vim.fn.expand("%")
	if f:find("src/.*%.py$") then
		f = f:gsub("src/(.*)%.py$", "tests/%1_test.py")
	else
		return
	end
	vim.cmd.edit(f)
end

vim.keymap.set("n", "<localleader>rs", source, { buffer = true })
vim.keymap.set("n", "<localleader>rt", test, { buffer = true })
