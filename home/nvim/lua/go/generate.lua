-- Copyright 2026 Samvel Khalatyan. All rights reserved.
--
-- Use of this source code is governed by a BSD-style
-- license that can be found in the LICENSE file.

-- generate runs go-generate for the current buffer.
local M = {}

local function run(path)
	local cmd = { "go", "generate", path }
	local obj = vim.system(cmd, { text = true }):wait()
	if obj.code ~= 0 then
		error(("go generate %s error: %s"):format(path, obj.stderr))
	end
	vim.notify(("go generate %s done"):format(path))
end

--- Run go-generate on the current buffer. It reports an error if the tool
--- fails.
function M.run_file()
	local f = vim.fn.expand("%")
	run(f)
end

--- Run go-generate on the package holding the current buffer. It reports an
--- error if the tool fails.
function M.run_package()
	local f = vim.fn.expand("%:p")
	local d = vim.fs.dirname(f)
	run(d)
end

return M
