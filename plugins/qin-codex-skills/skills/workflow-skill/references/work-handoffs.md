# Hand off independent work

Handle a small, obvious change directly. Keep product choices, API design and acceptance with the person or agent integrating the result. Resolve open choices from the project's conventions and nearest working example before splitting implementation.

## Define one assignment

Delegate only when authorized and useful. A separate chat, outside service or publication needs its own authority. Work locally when delegation is unavailable. Give each assignment enough context to start without the preceding conversation.

- Identify the project, starting revision or input, exact paths and the user-visible result.
- Name allowed edits, exclusions and shared resources. Give each writable file or generated output one owner. Keep integration, Git delivery and cleanup coordinated.
- Supply the reproduction, command or action, expected observation and relevant failure case. Preserve the user's thresholds and delivery boundary.
- Ask for changed paths, observed results and unresolved dependencies. Finish at the assigned result. Leave subsequent work with the coordinator.

For example, when a CSV export drops zero totals, the exporter owner can fix serialization while a second authorized worker adds a regression in a separate test file. Both use the same zero, blank and positive rows. The integrator runs the public export command and reads the output with the receiving importer.

## Check the combined result

Inspect the actual changes and [verify reported findings](../../verify-skill/SKILL.md#review-a-reported-finding). Replay the original request against the integrated result. If two parts pass in isolation but fail together, trace the first disagreement at their boundary.

If a check cannot pass, investigate and retry after a relevant correction. Preserve the original check. Report the exact input, expected and actual result, last confirmed step and missing prerequisite. Continue other authorized work. A worker's accurate blocker report leaves that acceptance check open.
