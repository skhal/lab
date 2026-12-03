-- Copyright 2026 Samvel Khalatyan. All rights reserved.
--
-- Use of this source code is governed by a BSD-style
-- license that can be found in the LICENSE file.

local M = {}

--- Search for files matching the pattern next to the file, optionally
--- filtered by the filter, and call the callback on the selected file.
---
--- It does nothing if no files are found and skips the selection dialog if
--- there is only one file available.
---
---@param file string file with path for which to search for related files.
---@param opts { pattern: string, filter?: function } the file pattern and
---  an optional filter function.
---@param callback function called on the selected file.
function M.select(file, opts, callback)
	local path = vim.fs.dirname(file)
	local opt_nosuf = false
	local opt_list = true
	local files = vim.fn.globpath(path, opts.pattern, opt_nosuf, opt_list)
	files = vim.tbl_filter(function(item)
		if vim.fs.basename(file) == vim.fs.basename(item) then
			return false
		end
		if opts.filter then
			return opts.filter(item)
		end
		return true
	end, files)
	M.pick(files, callback)
end

--- Call the callback on a file picked from the list.
---
--- It does nothing if the list is empty and skips the selection dialog if
--- there is only one file. The dialog shows base names, so the files should
--- share a folder.
---
---@param files string[] files to pick from.
---@param callback fun(file: string) called on the picked file.
function M.pick(files, callback)
	if #files == 0 then
		vim.api.nvim_echo({ { "no files found" } }, true, {})
		return
	end
	if #files == 1 then
		callback(files[1])
		return
	end
	vim.ui.select(files, {
		prompt = "Select file from " .. vim.fs.dirname(files[1]) .. ":",
		format_item = function(item)
			return vim.fs.basename(item)
		end,
	}, function(choice)
		if choice then
			callback(choice)
		end
	end)
end

return M
