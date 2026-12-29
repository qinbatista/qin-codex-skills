# Automatic project AI index

This global function maintains the current task project's navigation and stable rules. Run it at that project's task start/resume and before completion. Every task that changes the current project must also update its project-local AI index to reflect the actual changes. It is part of the agent's workflow, not an OS watcher or scheduled job. Existing indexes receive automatic maintenance; first creation requires the startup consent below.

The always-loaded global `AGENTS.md` must carry the startup gate; a discoverable Skill body alone cannot enforce entry. Management's explicit `install-global-agents --startup-only` installs that block with a recoverable backup while preserving other instructions. Ordinary deployment reports activation gaps, including a global override. Verify a fresh session and the actual target project; a previously running session or a successful helper test alone does not prove that the question appeared.

## Contents

- [Current project scope](#current-project-scope) and [index ownership](#one-project-owner)
- [AI Index Compression](#ai-index-compression) and [Cache management](#current-cache-management)
- [Start, change and finish](#start-change-and-finish)
- [Feature routes and checks](#maintain-feature-routes)
- [Code navigation](#code-navigation) and [when to consider a redesign](#unrelated-context-and-redesign)
- [Helper commands](#portable-helper)

## Current project scope

Choose the current project from the user's main work scope before any index check. Reading, searching, comparing or consulting another project, dependency or shared source is reference work and does not switch the current project. Continue that authorized lookup without AI-index prompts, first-bootstrap consent, creation, repair or maintenance in the reference project. This applies even when consulted source instructions request their own gate, and during finish or Ending. Only an explicit change of the main work project selects a new current project; a projectless conversation has no index to create.

The helper accepts `--project-scope current|reference` on every command, defaulting to `current` for existing callers. Classify the project before invoking it; never infer a change from the helper's root argument alone. Reference scope returns exit 0 with `status: skipped`, `blocks_project_work: false` and `read_scope: none` before index presence checks, plan reads, discovery, artifact allocation or writes. Python callers use `project_scope="reference"` with `check_project`, `route_module` or `apply_plan`. Current scope retains the consent and maintenance behavior below. If the helper is unavailable, reference work still proceeds without presence checks or questions.

## One project owner

Each current editable project owns one project-local AI index at `skills/ai-index/SKILL.md` by default. Use another location only when the user explicitly requests it. For an existing `.agents/skills/ai-index`, preserve its contents and consumers, and migrate it to `skills/ai-index` within the authorized current-project scope: update project-relative routes, Markdown links, ignore exceptions and references; verify the new owner and consumers before removing the old one. Preserve active edits and report collisions or unsupported consumers rather than overwriting or silently duplicating either index. Until a safe migration is complete, recognize the legacy index without treating the project as unindexed. When both exist, the visible index is authoritative, including when partial; reconcile distinct legacy content before removing it. Respect explicit read-only boundaries and user holds.

With neither directory present, preserve an existing root `AI-INDEX.md` in place. The helper returns `review_markdown_index` for manual link, ownership and feature review. Keep any shared workflow with its actual owner. Never create a second index for this case. With no index in any of these locations, retain the first-bootstrap consent gate. After consent, create the index at the visible default. This is a project Skill, never a global installation or plugin Skill. Existing domain/plugin Skills remain their own authorities; the index links to them. Resolve the user's current main work project first, even when the chat's working directory is another repository; consulted projects remain references. A fixture, snapshot or isolated test copy cannot satisfy maintenance of that live target. Report an unavailable index instead of writing elsewhere. A projectless conversation has no index to create.

In a Git-managed project, the AI index is shared project source: track and commit its stable instructions, routes, metadata, and Cache owner rules even when the index lives under `.agents/`. Make narrow ignore exceptions when necessary, and include index updates in the project's normal Git delivery. Keep machine-specific operational inventories, temporary files, secrets and private data out of Git; `cache/current.json` remains ignored. Verify the intended files are tracked and the delivered remote ref contains them. Never create an index solely to satisfy this rule or override the first-bootstrap consent boundary.

Keep root `AGENTS.md` a concise project contract: purpose, overall structure, critical boundaries and conventions, definition of done, and one link to the project index. Put detailed module rules in the index's focused documents or their existing authoritative references. Avoid adding nested `AGENTS.md` files as navigation. Preserve existing nested scopes and tool-required files; consolidate only when their rules, precedence and consumers can be preserved. Never silently delete or flatten them.

Apply the [mandatory English authoring rule](../SKILL.md#authoring-rules) to every new or revised passage in root and nested `AGENTS.md` and AI-index guidance, regardless of the project's or contributors' language. Review Markdown and human-readable metadata, including titles, summaries, route descriptions, dependency reasons, and Cache owner rules, during bootstrap, repair, compression, and delivery. Translate legacy prose within the authorized migration scope while preserving route keys, paths, symbols, link targets, and exact quoted evidence. Recheck routes after changing prose used as anchors.

The project index contains:

- `SKILL.md`: frontmatter `name: ai-index`, when/how to select a route through the compact module menu, and a link to `index.json` for maintained metadata rather than routine full-manifest reading.
- `index.json`: the single route map, with project-relative paths. `rules` declares `repository`, `structure` and `verification` documents. `modules` declares each `id`, short `summary`, `document`, `sources`, and `dependencies` with a module ID and reason. Optional `code_targets` locate reviewed methods and key-line anchors. [Features](#maintain-feature-routes) group those targets into actions with observable outcomes, checks and proven failure prevention.
- Focused Markdown documents for repository/asset ownership, code placement, verification, and each meaningful module. Use a folder/sub-index only when a module needs it; do not create a document for every function.
- `cache/README.md`: the project's maintained Cache ownership and cleanup entry. Link it from `SKILL.md`. Keep project-specific canonical assets/runtime/configuration, real remote synchronization routes, task output and local debugging/review boundaries explicit. Optional `cache/owners.json` supplies those same bounded owner mappings to the helper. `cache/current.json` is an ignored, replaceable current operational view; it is the narrow exception for changing Cache state, not project memory or history.

Repository/asset rules cover Git and publication boundaries, canonical inputs/assets, runtime data, generated artifacts, secrets and disposable support. Structure rules state responsibilities and where new code belongs. Each module document names its entry files/symbols, contracts, exclusions, justified dependencies and relevant test owner. Link existing rules instead of copying whole Skills, prompts or source files. Store task history, failures and results in their existing memory/resource owners. Keep only the bounded current Cache operations view below in the index; never append dated cleanup logs or create one document per task.

## AI Index Compression

On current-project `inspect` at start/resume and before delivery, and after applying index changes, read `compression`. When `status: due`, run the following review in the same task for every reported target. Explicit read-only work reports the targets without changing guidance or memory. Reference projects and missing indexes never trigger compression. A `pending` result means structural validation could not check the whole active index; resolve that boundary through ordinary index maintenance and inspect again.

| Managed file | Review when over | Working target after review |
| --- | --- | --- |
| Root `AGENTS.md` | 60 lines or 6,400 non-whitespace characters | About 40 lines |
| Active index `SKILL.md` | 40 lines or 4,000 non-whitespace characters | About 30 lines |
| Linked or registered index Markdown, including Cache rules | 60 lines or 9,600 non-whitespace characters | About 45 lines |
| Active `index.json` | 800 physical or canonical two-space JSON lines | Below 800 when redundant metadata can be removed |

These are review thresholds, not truncation limits. In 27 repository snapshots with an index, the root and entry reached 19 and 22 lines, focused Markdown had a 9-line median and a 37-line maximum, and the machine route map grew from 172 to 746 lines. The defaults give working headroom without routinely reading every module. Physical lines include blank lines; character limits catch dense prose in any language, and canonical JSON line counts catch minification. Nested `AGENTS.md`, unrelated files, and the replaceable `cache/current.json` are outside this check.

1. Read each flagged file and the authoritative source or Git history needed to classify every claim into: restates code/types (delete), mechanically enforceable (move into types, lints, CI checks, or tests first, verify enforcement, then delete the prose), or irreducible judgment call (keep concisely only if still binding). Preserve active precedence, ownership, exceptions, links and route targets. Move reusable detail to its existing focused owner, merge equivalent instructions, and route empirical context-window pruning of non-trivial prose to [Optimization's blinded ablation workflow](../../optimization-skill/references/agent-text-ablation.md). Preserve meaningful distinct metadata and report any remaining overage that still earns its place. Never hard-wrap or minify to claim compression.
2. Use [Project Memory's compression procedure](../../project-memory-skill/references/project-knowledge.md#ai-index-triggered-synthesis) for the same project's corresponding scopes. Confirm useful historical facts have a verified memory owner before removing their only copy from guidance. If memory is missing, stale or ambiguous, leave affected transfers pending and continue safe guidance cleanup independently.
3. Apply reviewed guidance through the existing preimage-checked plan (or ordinary scoped Git edits), then rerun `inspect` and check the surviving rules and routes. Read back the exact Obsidian owner separately. Report the actual reductions, retained overages and pending memory. Keep plans and temporary evidence in task Cache; do not write a permanent compression log or suppress future checks.

## Current Cache management

For each current editable project with an existing index, startup reads its Cache rules and current inventory, executes Workflow's [cleanup checkpoint](../../workflow-skill/references/cache-cleanup.md#local-index-and-executable-checkpoints), then runs `project_ai_index.py cache --project-root ROOT --apply`. This sequence is mandatory in the always-loaded AI-index startup block before implementation or new task allocation; inventory refresh alone is not cleanup. Establish a missing Cache sub-index with `cache --apply` before reading it, without bypassing first-index consent. Refresh again at finish and after allocation, retention changes or deletion. Startup/finish `inspect` remains read-only and returns `cache_management.required_action: refresh_cache_index` when this view is absent or stale; explicit read-only work reports that need without writing. Reference scope skips before index/Cache inspection or writes. The command never creates the project's first index and never deletes Cache payloads or native registry records.

The helper creates missing `cache/README.md` and `cache/.gitignore`, preserving authored rules. It replaces `cache/current.json` from immediate Cache children and bounded Workflow task records, dropping vanished paths. It never traverses remote payloads, follows links or scans Codex/iCloud storage. Details cap at 512 rows, registry reads at 4096 bounded records, with omitted totals and read errors explicit. The existing Workflow registry remains authoritative for complete task identities, heartbeats, retention, consumer probes and deletion proofs. Do not commit `current.json`, pending writes, native task records or changing inventories. Stable README, ignore rules and owner mappings are versioned source.

Optional `owners.json` has `schema_version: 1` and an `owners` list. Each owner has `path` (an immediate `Cache/<name>` child, or terminal `Cache/temp-*` / `Cache/remote-*` pattern), `kind` (`task`, `durable`, `remote`), `consumer` and `cleanup`. A declared `remote` also names its native `sync` route. Exact paths override patterns. The shallow inventory lists remote candidates as `remote_requires_review`, including candidates with owner metadata. Verify the Git-tracked contract, allowed payload, lasting consumer and actual synchronization through [Workflow](../../workflow-skill/references/project-cache-artifact-policy.md). Unclear new Cache output defaults to `temp-*`. Canonical assets, configuration and service/runtime data keep their actual native owners even while idle.

Task rules must state the user's actual endpoint: release unused copied projects, exports, packages and intermediates immediately after verified output/upload handoff; require Workflow's pre-work cleanup plan and keep only exact necessary active/recovery inputs or explicit user holds with consumers and ending conditions. Final results belong outside scratch; report the verified result and immediately clean that unit, even while the same chat continues. Shared pools, convenience backups and speculative review/reuse are not retention reasons; 24 hours is only an abandoned-run fallback. An interrupted or failed run with no further activity becomes due after 24 hours, measured from heartbeat and descendant changes and checked through native guards before deletion. A live consumer, canonical original or uncertain provider operation stays protected. Update the current view after partial deletion as well as complete retirement. `remote-*` local-only scratch is an ownership defect to repair through its real producer, not a permanent retention label. Codex sessions and databases are user-managed; Cache maintenance does not archive, delete or purge them.

## Start, change and finish

1. For the current task project, before broad project reading, run `project_ai_index.py inspect --project-root ROOT --project-scope current --phase start`. Ask for bootstrap consent only when the project has no AI index at all: the helper returns `approval_required` only when `skills/ai-index`, `.agents/skills/ai-index` and root `AI-INDEX.md` are absent, after a presence check without reading root guidance, inventorying directories or reading source. Immediately ask whether the user agrees to read the necessary rules and create this project's first AI index. Wait for that answer before discovery or first creation; a project task alone is not bootstrap consent. Existing index directories, partial entries and malformed/empty manifests are repair cases, not new consent gates. Validate them, preserve authored guidance and repair only the relevant scope automatically. Explicit read-only boundaries still apply. Already injected context cannot be unread, but does not justify additional scanning before first-bootstrap consent.
   `required_action: ask_user` and `blocks_project_work: true` are an instruction to present the returned question in the user's language, not an ordinary command failure to bypass. Use an available question tool; if none is available, ask plainly and end the turn. This gate also applies to read-only work on the current project, including when that main work project differs from the working directory. Reference lookups in other projects are excluded. Check before Git, project-memory recall or delegation, so another entry cannot read the unindexed project first.
2. If the user agrees, rerun with `--allow-bootstrap`, use the bounded guidance/path inventory, and review existing `AGENTS.md` scopes and actual source entry points. Build and apply a concise root contract and useful project index in the actual editable project, then verify through a fresh helper readback. A test-only bootstrap or empty scaffold is incomplete. If declined, deferred or unanswered, leave creation pending and do not scan merely to prepare it. Ask again at each later project start/resume only while no index exists; do not repeatedly interrupt the same interaction or create background reminders. Reuse explicit approval for the same continuing bootstrap, never another project. Keep approval in current task context/plan, not a persistent acceptance/decline marker. When any index exists, reuse and repair it without another bootstrap question. Add modules, routes, documents and sub-indexes automatically as established ownership requires. Review legacy/incomplete authored formats instead of replacing them blindly.
3. Compare current user intent and the affected source structure with those instructions. Accepted enduring project ideas, changed responsibilities, moved/removed entry points, new modules and corrected constraints trigger a scoped update automatically. An idea still under discussion stays a proposal; do not write it as implemented behavior. A successful run, error log or one-off workaround alone does not create a rule.
4. On a route miss, first search names/symbols in the likely owner, then expand one justified dependency at a time. Repair the verified route. For a cross-module task, load each necessary owner explicitly. Never recursively read every linked document or scan all code because the index exists.
5. Before final verification and authorized Git delivery, run the same inspection with `--phase end` and the task's changed paths. For every task that changes the current project, update at least one relevant project AI-index document, route or metadata entry to reflect the actual changed source, contracts or ownership; inspect-only, a Cache inventory refresh, or reporting an unchanged index is insufficient. Write useful source-supported guidance, not a fabricated fact, timestamp or task log. Validate links/contracts and read the updated index in its actual owner; reconcile root guidance when needed. Include the index change in the same scoped delivery. A task with no project changes may leave the index unchanged. Report local source changes, installation and publication separately.
6. At final closeout, confirm the required project-change index update was completed and read back, even when memory has no new facts. Finish any missing update inline before delivery; report a concrete blocker if it cannot be made without violating another boundary. Missing first-bootstrap consent stays pending; do not infer it from maintenance authority or bypass the startup question. Respect explicit read-only boundaries and preserve concurrent edits. Any legacy Ending-only residual work is limited to root `AGENTS.md` and the project index; it cannot change product code or global/plugin Skills, run product tests/builds, or publish.

Structural validity is not semantic acceptance: a valid map can still describe the wrong owner. Compare the relevant route with actual source and user intent. Keep unknown contracts explicit. Source evidence must support the claim; a fresh hash is not proof of runtime correctness.

## Maintain feature routes

Record every main operation in each touched module, including its failure path and how to verify the result. Start with the public action and follow the actual owner through state changes, dependencies and side effects. Explain configuration, persistence, retries, exclusions and release constraints where they affect that operation. Keep detailed judgment in the linked module document. Use the manifest for short, selectable paths. Revisit the previous contract whenever behavior changes, even if the method name stays the same.

Add `features` to a module alongside its existing `code_targets`. This example assumes a local `submit` target and a declared `storage` dependency with a `save` target.

```json
"features": [{
  "id": "submit-order",
  "action": "Submit a validated order.",
  "steps": ["submit", "storage/save"],
  "result": "The caller receives the persisted order ID after the transaction commits.",
  "verify": "Submit a valid order, reopen it by ID and check the saved lines.",
  "pitfalls": [{
    "symptom": "Retry creates a duplicate order.",
    "cause": "A timeout can follow a successful commit.",
    "guard": "Reuse the request ID and look up the original result.",
    "check": "Drop the first reply and retry. Expect one order and the same ID."
  }]
}]
```

Use a stable feature ID unique within the module. The first step must be local. Subsequent steps name a local target or `dependency/target`. Select decision points and observable boundaries. Existing targets carry exact files and symbols. Keep the example out of projects where it does not apply. Include a pitfall only when established by the source, a verified incident or a confirmed user correction. Record the trigger, cause, preventive rule and a regression check. Preserve unknown causes as open questions in scoped memory. Never invent a failure to fill a field.

### Start and resume

After the consent and scope gate, use the checked-out project, its configured existing vault and the interpreter selected by [runtime preflight](runtime-preflight.md). Use `-B` for the installed scripts. In a Git project with a commit, run the first command. In other projects pass known relative paths with repeated `--changed-path`. Omit `--vault` if unavailable. Use the last command for a requested whole-index review or a release check.

```text
project_ai_index.py inspect --project-root ROOT --phase start --git --vault VAULT
project_ai_index.py route --project-root ROOT --module MODULE
project_ai_index.py route --project-root ROOT --module MODULE --feature FEATURE
project_ai_index.py inspect --project-root ROOT --audit-all --vault VAULT
```

Save `git.head` in the active task context. Startup compares the working tree and staging area to the last commit touching this index, including untracked, nonignored paths. Without a tracked baseline it checks local changes only. A more recent unrelated index commit can hide earlier omissions. Use `--since FULL_COMMIT` with a known earlier ancestor for catch-up. A missing or rewritten baseline requires a fresh comparison. Inspect only the current project. Preserve unrelated changes and skip generated inputs.

Read `coverage` separately from structural status. Check `without_targets`, `without_features`, `changed_without_target` and `changed_without_feature` against the actual operations. A folder match establishes ownership only. A mapped file can still contain a new feature. Compare the diff with the existing behavior, including new commands, configuration, migrations, tests and removed paths. Add missing operations and durable rules to their owners. Keep a documented reason for intentionally data-only modules. Do not force every private function, fixture or generated file into the map.

Selected features resolve ordered steps against current source, including declared dependencies. On a missing or ambiguous anchor the helper withholds the feature contract. Use the returned file and symbol to repair it. Changed-path inspection checks targets in those files and the other steps of affected features. Full review checks all declared targets once per file, up to 1 MiB per source and 32 MiB in aggregate. A budget failure needs a smaller selection. No anchor check proves runtime behavior.

### During changes and before delivery

At each coherent change update the affected feature, module document, entry targets and regression cases together. Add the new route when the decision is implemented. Rename or retire obsolete entries and fix inbound dependencies. Review tests that fail without the fix. Write the smallest stable prevention rule and update it in place. Preserve the full dated history in the existing memory owner.

```text
project_ai_index.py inspect --project-root ROOT --phase end --since START_COMMIT --vault VAULT
project_ai_index.py inspect --project-root ROOT --phase end --changed-path src/orders.py
```

Use the first form to include commits made since task start. Plain `--git` at finish compares to HEAD. Repeated `--changed-path` scopes module selection to the task when other writers are active. In Git mode the end check flags changed owners with neither a module document change nor a change to their own manifest record. An unrelated module edit, Cache refresh or timestamp cannot substitute for recording the behavior. Review a shared document or metadata change for substance. Use explicit paths without Git for a non-Git project, a local-only index or a project-specific delivery boundary. Recheck affected features against final files. Include the index alongside the code under the project's delivery rules.

### Match Obsidian evidence

`--vault` checks source freshness for current records matching the affected modules, files or evidence paths. Full review selects the exact project. The separate `memory` result returns scope IDs and freshness only. Permission, identity and input limits may leave this check pending. A missing match is a normal skip. Never treat an index pass as successful memory recall.

For a matching issue use [Project Memory](../../project-memory-skill/SKILL.md) with the step's module, file and symbol. Compare the old decision to the present caller. Keep a stable issue scope across attempts. On resolution capture the cause, failed approach, change, observable proof and remaining risk. Snapshot only the sources each claim needs. Read back the saved event and scoped recall. Regenerate due synthesis from verified eligible records. Never refresh a stale claim by changing its hashes alone. Store no private evidence, snapshots or task history in the project index.

## Code navigation

For every local code change in every language, including tests, tools and temporary scripts, use module → file → method or key-line anchor → necessary relationships; reuse the same method routes for read-only code investigations. Apply [Code's writing philosophy](../../code-skill/references/code-writing-philosophy.md) to the actual method boundary. Resolve the task's main target once with `route --module ID --target TARGET` before its first source-body read when that target exists. Then read necessary callers, callees and tests directly by their already-known file/symbol or range; do not require another route call for every pointer. Never recursively preload all related targets or restart broad `def`/`source` discovery after locating the owner. Recall exact project/module/file/symbol memory; a missing entry is a normal skip. The route starts the investigation; establish the affected operation's inputs, state transitions, outputs and failure handling before changing it.

Start with the affected method or fragment and read the complete necessary logic. A bounded excerpt, including the default ±12 lines, is not a complete method: read through the method's end and required controlling context before changing it or claiming its full behavior. Merge overlapping ranges from the same file and batch independent known reads in one request. If necessary methods cover most of one cohesive file, read that file once instead of repeating overlapping fragments; this does not authorize loading unrelated files or whole modules. Reuse already-read unchanged Skills and source fragments within the task; reread only relevant regions after their source changes. Query exact symbols and necessary callers in identified files, expanding for unresolved contracts. For an absent, stale or ambiguous target, perform one bounded symbol/anchor lookup in the likely owner and repair the verified route. Correct, complete understanding and modification take priority over reducing tokens or reads; there is no token, method-count or reading-line quota, nor a helper-call ritual before each method.

Evaluate adherence on a real affected case: the route reaches the intended method, the necessary logic was actually read, edits stay with their owner, any new method has a justified boundary, and the affected behavior passes a real test. Structural validation or a mechanical violation scan alone cannot prove that the AI followed this workflow. Keep the evidence and report proportional to the change; no separate lengthy checklist is required.

Maintain a compact `code_targets` list in the module's manifest entry for the code actually touched or needed as a stable entry. Each target has `id` (unique lowercase hyphenated within its module), `file` (exact project-relative source file owned by `sources`), `symbol` (qualified method/function name, or a descriptive key-block name), `anchor` (one unique trimmed source line), `summary` (responsibility and essential input/output or state contract), and optional `related` entries with `module`, `target` and a concrete `reason`. Use relationships for necessary callers/callees, state owners and affected tests; test methods are ordinary targets. Give overloads or repeated signatures an actually unique local anchor rather than guessing from a symbol name. No language parser or automatic call-graph inference is assumed.

```json
"code_targets": [{
  "id": "read-content",
  "file": "src/player.py",
  "symbol": "Player.read_content",
  "anchor": "def read_content(self, location, browser):",
  "summary": "Open the selected browser, read content and release the owned session; return content or propagate failure.",
  "related": [{"module": "player-tests", "target": "read-content-failure", "reason": "Checks session release when content reading fails."}]
}]
```

Register only targets that exist; referenced related targets must also be declared in their owners. Keep one module document for explanatory logic, not a document per method. Do not copy source bodies, persistent line ranges, source hashes, task outcomes or execution traces into the index. Stable navigation and contracts belong here; dated decisions, failures and source-bound verification remain in [Project Memory](../../project-memory-skill/SKILL.md). Temporary code follows the same reading/writing discipline but its disposable paths never become maintained routes; index its maintained producer or test owner when useful.

Start with `route --project-root ROOT`: it returns only each module's `id`, `summary` and `document`, without source content or the full manifest. Choose from this compact menu instead of reading all of `index.json`. `route --module ID` then lists that module's target summaries without reading source content. `--target` requires `--module`; without it the helper returns `needs_review`. Current-project routes retain the missing-index consent gate; reference scope skips routing without a question.

`route --module ID --target TARGET` opens only the chosen file (at most 1 MiB), resolves its unique exact-line anchor against current bytes, and returns the current line, source hash and bounded excerpt (12 lines each side by default; `--context-lines 0..40`, at most 16 KiB of excerpt text). The hash and line numbers are transient read evidence, not runtime acceptance. Related entries are pointers only and do not recursively load source. Missing/ambiguous anchors, unknown targets and oversized sources stay `needs_review`; use a bounded symbol lookup and repair the verified route before editing. Plain `inspect` without changes and `check` validate metadata and paths without reading source bodies, so structural success alone cannot prove that anchors remain current.

After changing code, reconcile touched targets, contracts, anchors and necessary relationships from the actual final source before delivery. Remove old targets/references for renamed, moved or deleted code, and verify each changed target through a fresh selected route. Use guarded `apply` with evidence for the selected source files. Existing indexes without targets remain valid; enrich the touched scope incrementally, never pre-index every function or rescan unrelated code. Instructions and navigation must match the delivered source; memory cannot excuse a stale route.

## Unrelated context and redesign

When mixed responsibilities, duplicated variants or trivial forwarding chains obscure an operation, identify the exact methods and coupling. Propose the resulting module/method structure, what stays together, what becomes a parameter or an independent responsibility, how this clarifies ownership and the complete logic, and the behavior checks that will verify it. Ask whether to refactor before an otherwise unauthorized structural change; continue independent requested work. An explicit decision to retain the current structure permits bounded work without repeated warnings. Legitimate dependencies and method/file length alone do not prove a defect. After an authorized refactor, verify preserved behavior and demonstrate that the new routes reach the affected code and tests. The index update itself never authorizes source restructuring.

## Portable helper

Use the installed Management Skill's `scripts/project_ai_index.py` with the [selected interpreter](runtime-preflight.md#select-python-before-running-qin-helpers) and `-B`. Resolve installation paths rather than hardcoding a home directory. Keep source routes project-relative and document links relative to their containing file. Machine-local absolute paths and file URIs cannot be saved as local links.

Checks follow linked Markdown only inside the project index, including focused subdocuments, with cycle protection and a 256-document bound. They validate every proposed guidance document before writing and return guidance hashes without emitting source contents. Links to source or other Skills are checked for existence without recursively reading those files.

```text
project_ai_index.py inspect --project-root ROOT --phase start --changed-path src/feature.py
project_ai_index.py inspect --project-root ROOT --phase start --allow-bootstrap
project_ai_index.py route --project-root ROOT
project_ai_index.py route --project-root ROOT --module feature
project_ai_index.py route --project-root ROOT --module feature --target read-content --context-lines 12
project_ai_index.py check --project-root ROOT
project_ai_index.py cache --project-root ROOT
project_ai_index.py cache --project-root ROOT --apply
project_ai_index.py apply --project-root ROOT --plan PLAN_JSON --work-dir PROJECT_CACHE_RUN
project_ai_index.py inspect --project-root ROOT --phase end --changed-path src/feature.py
```

The agent authors a reviewed plan in the current [project Cache task run](../../workflow-skill/references/project-cache-artifact-policy.md). The helper checks exact project identity, evidence hashes, target preimages, path containment and the proposed map before writing. It cannot infer semantics or override permissions. Plan shape:

```json
{
  "schema_version": 1,
  "project_root": "<resolved project root>",
  "bootstrap_approved": true,
  "evidence": {"src/feature.py": "<sha256>"},
  "files": [
    {"path": "AGENTS.md", "expected_sha256": "<sha256>", "content": "<reviewed complete document>"},
    {"path": "skills/ai-index/SKILL.md", "expected_sha256": null, "content": "<reviewed complete skill>"}
  ]
}
```

Include the manifest and required module/rule documents in a bootstrap plan. Set `bootstrap_approved: true` only after explicit user agreement; the helper refuses first creation when no index directory exists without it. Existing indexes need no new approval field for expansion or repair, including partial indexes. `expected_sha256: null` means the target must not exist; `content: null` removes only an obsolete index document after its references are reconciled. Existing files require their exact inspected hashes. Evidence binds the source files supporting a change, including non-target guidance used during consolidation. Do not store this plan, hashes, receipts or run state in the maintained index.

On stale evidence or concurrent changes, reread only the affected scope and rebuild the plan if its meaning is still established. Otherwise leave that update pending with the concrete cause. Preserve recoverable state under its external owner; do not overwrite a newer writer or manufacture a successful check. Reread the final root and selected module documents to verify preserved constraints, useful routing and absence of unrelated context. Routine index maintenance does not reinstall or publish global Skills.
