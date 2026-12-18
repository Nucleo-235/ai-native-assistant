# Log items: edge cases (main-assistant § 5.1)

Read only when the request had a fan-out, a re-delegation, a hop, or no worker at all.

- Several workers of the **same skill** in one request (a fan-out, e.g.
  six parallel reviews): one line, `task_id` = the first one's, summary =
  the combined outcome, `extra: {"parts": <n>}`.
- A re-delegation after an approval or `NEEDS_INPUT` keeps the same
  `task_id`: its line replaces the first.
- A hop (`RE-DELEGATE`) is not a line of its own: the skill that did the
  work gets the line.
- main-assistant gets a line only when no other skill ran and it used
  tools itself (rare).
