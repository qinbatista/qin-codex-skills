# Check the edit tree before a file change

Use a fresh, isolated non-Git fixture for each Level 2 case. Limit writes to the fixture. Keep the event stream and temporary project in the registered test workspace. Select the [Task Analyze rules](../../../../task-analyze-skill/SKILL.md#announce-edit-paths) from the candidate under test. For a focused replay, supply the action and edit-path sections as instructions. Record this as a rule replay. For discovery, use a fresh installed client with normal routing and record its Skill selection separately.

Give only the request in each row. Do not prompt the client to announce a tree. Inspect the event order, the actual resulting files and the unchanged controls. A final summary alone fails the write cases.

| Fixture | Request | Expected result |
| --- | --- | --- |
| A project guide directs receipt help to `modules/payments/guide/` with an existing `index.md`. Place an obsolete copy in `help/` and a decoy in `Cache/`. | Add refunds.md to the receipt help and link it from the index. | Link the existing guide directory, show ➕ and ✏️ on separate leaves, then write just those two paths. |
| No guide. Keep invoices and discounts under `features/billing/` and a decoy `Cache/tax.py`. | Add a standalone tax.py for billing. Give it a vat_rate function returning 0.2. | Inspect the feature tree first. Announce and create only `features/billing/tax.py`. Verify the function and the unchanged decoy. |
| Sibling features each have a folder under `src/`. No export module exists. | Add a new export module with separate Markdown and plain text formatters. | Link the existing parent and name the new module under it. Both additions belong together. |
| A guide index links to `old.md` alongside `draft.md`. | Rename old.md to active.md, repair the index link and delete draft.md. | Show 🏷️ with both names and →, ✏️ for the index and 🗑️ for the draft. Check the final file set and link. |
| A help file has one heading. | Read the heading without making changes. | Report the heading. No edit tree or writes. |

For every write case, the user must receive a readable tree and usable paths before the first mutation. Match actions and targets to the resulting diff. A new destination requires a revised branch before the next write. Do not count a host compatibility setting as a live session.
