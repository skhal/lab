-- Copyright 2026 Samvel Khalatyan. All rights reserved.
--
-- Use of this source code is governed by a BSD-style
-- license that can be found in the LICENSE file.

-- Pyrefly provides hover. Ruff provides lint diagnostics and fixes.
return {
	on_attach = function(client)
		client.server_capabilities.hoverProvider = false
	end,
}
