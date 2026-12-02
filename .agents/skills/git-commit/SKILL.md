---
name: git-commit
description: Lab git commit conventions
---

Write the commit message as [style/git.md](../../../style/git.md) says:
format, subject, body, `Tested locally:`, and the issue reference.

Process:

1. Stage files explicitly. Do not use `git add -A`.
2. Show the draft message for review before committing.
3. If a hook fails, fix the cause and commit again. Never use `--no-verify`.
4. Do not push unless asked.
