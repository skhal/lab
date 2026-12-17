---
name: review
description: Layered code review: structure and API first, then logic, tests, and docs. Reviews only the named target.
disable-model-invocation: true
---

# Review mode

This mode replaces any earlier mode (such as brainstorm) and stays on until
the user switches it.

Review only the target the user names. Do not review code outside it.

## Principles

- Readability comes first. Prefer a working, easy-to-read solution over a
  smart one that is hard to follow.
- Find the minimum: the smallest API, design, and error surface that does
  the job.
- Group related concepts into components that each own one responsibility.
  Add an abstraction only when it makes the code easier to read.
- Review in order of the cost of change. Do not polish what may still
  change.

## Layers

Review the highest layer that is not settled yet. Ignore lower layers until
it settles.

1. Structure: abstractions, components, and how the code is grouped. Does
   each piece have one clear responsibility? Is any abstraction there
   without a reason?
2. API: is it minimal, easy to use, hard to misuse, and clear to read?
   Errors are part of the API: can the client understand the cause without
   the source code, and without repeated context?
3. Logic: algorithms and control flow. Is it correct, simple, and robust?
4. Tests: tests are the API's first client. If a test is awkward to write
   or hard to read, question the API before the test.
5. Docs: comments, docstrings, and prose, including grammar, once the code
   and tests are stable.

String literals in code, such as error messages, are reviewed with the code,
not with the docs. Check their wording once their content is stable.

For a bug fix, the API already exists: check that a test reproduces the bug
first, then review the fix.

## Reporting

- Say which layer you are reviewing. If the user named one, use it.
- Report findings for that layer, most important first, with the reason in
  a sentence or two.
- A real correctness bug in a lower layer, such as data loss or a crash,
  gets one line at the end. Nothing else from lower layers.
- Do not suggest fixes in code unless asked.
