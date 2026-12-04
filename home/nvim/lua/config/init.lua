-- Copyright 2026 Samvel Khalatyan. All rights reserved.
--
-- Use of this source code is governed by a BSD-style
-- license that can be found in the LICENSE file.

-- Install plugins before the rest of the configuration requires them.
require("config.pack")

-- keep-sorted start
require("config.color")
require("config.complete")
require("config.format")
require("config.lab-git")
require("config.lab-skeleton")
require("config.lsp")
require("config.netrw")
require("config.options")
-- keep-sorted end
