-- Copyright 2026 Samvel Khalatyan. All rights reserved.
--
-- Use of this source code is governed by a BSD-style
-- license that can be found in the LICENSE file.

-- Apply the project config to every module Pyrefly loads, including
-- third-party dependencies, the way `pyrefly check` does for a project.
return {
	on_init = function(client)
		if not client.root_dir then
			return
		end
		local pyproject = vim.fs.joinpath(client.root_dir, "pyproject.toml")
		if not vim.uv.fs_stat(pyproject) then
			return
		end
		client.settings = vim.tbl_deep_extend("force", client.settings or {}, {
			python = { pyrefly = { configPath = pyproject } },
		})
		client:notify("workspace/didChangeConfiguration", {
			settings = client.settings,
		})
	end,
}
