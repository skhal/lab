---
name: grammar
description: Review English grammar and style of the prose in changes, like a pre-commit check. Use when asked to check grammar, or with /grammar [paths|commit].
---

Review the prose of a change for English mistakes. The author is not a
native speaker and hates false positives: report only real mistakes.

Target:

- With arguments, review those paths (`git diff` and `git diff --cached` for
  them, or the whole file if it is new) or that commit (`git show`).
- Without arguments, review the staged diff, `git diff --cached`. If nothing
  is staged, review `git diff`.
- Review only added and changed lines, with enough context to read the
  sentence.

Check the prose:

- comments and docstrings in code,
- Markdown and other docs,
- commit messages and issue text, if given.

Skip code, identifiers, code samples inside comments, URLs, and names.

Report:

- Grammar: missing or wrong articles, subject–verb agreement, verb forms and
  tense, plurals, prepositions, word order.
- Wrong words and sentences that say something other than what the code
  does.
- The repository style rules for docs: the imperative mood in summaries of
  functions and methods ([style/python.md](../../../style/python.md),
  [style/lua.md](../../../style/lua.md)), no leading "The" or "A" in
  parameter descriptions, and the active voice.

Do not report style preferences, rewording of correct sentences, or spelling
that `typos` checks. If unsure whether something is a mistake, leave it out.

Output, grouped by file, one finding per item:

```
path:line: "quoted text" -> "fixed text" (short reason)
```

Say "No grammar issues found." if there are none. Do not edit files unless
asked.
