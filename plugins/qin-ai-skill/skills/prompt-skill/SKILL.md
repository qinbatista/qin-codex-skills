---
name: prompt-skill
description: "Create, review and test reusable prompts and durable AI instructions, including embedded prompts and image workflows. Ordinary prose does not trigger this Skill."
---

# Prompt Skill

Grouped installs run `python3 -IB "../management-skill/scripts/skill_pack_update.py" use` here first unless offline, read-only or updates are disabled. Reopen on `updated`. Continue locally on failure.

Before every change on Codex, Claude Code or Gemini, apply the [host switch](../code-skill/references/skill-host-switch.md#change-every-host-together) and [credential rules](../code-skill/references/credentials.md).

Keep prompts with their owners. Keep support files in [project Cache](../workflow-skill/references/project-cache-artifact-policy.md) from their first write.

## Scope

On every task, recall exact prompt/module/file/symbol context from [project memory](../project-memory-skill/SKILL.md) and skip it when unavailable. Keep project facts scoped to that project and shared preferences with their owner. Label cross-project examples as references. Current instructions and fresh source take precedence.

## Design

Describe the objective, audience, inputs and their roles, hard constraints and output contract. Define success/failure criteria the consumer can observe. Specify units, placeholders, missing-value behavior and source authority where they affect the answer.

Require the exact requested fields, values and format, such as `{"color":"blue"}` for color-only JSON. Add prose or metadata only when the contract requires it. Preserve distinct facts and evidence. Check the consumer before removing fields.

For a [worker prompt](../workflow-skill/references/work-handoffs.md#define-one-assignment), separate the instructions from supplied examples and documents. Test an input containing a conflicting command. A quoted request to publish cannot authorize publication.

Keep one authoritative rule per behavior, resolve contradictions and remove repetition. Use roles, tool order, autonomy limits, verbosity, delimiters and examples only when they change the result. Examples illustrate rules and follow their precedence. Avoid requests for private chain-of-thought or mandatory visible planning.

Separate stable policy from run data. State reasonable assumptions and ask only for material decisions. Correct unambiguous spelling under [correct task names](../task-analyze-skill/SKILL.md#correct-task-names). Preserve quoted user prose, user data, external names and persisted/public contracts.

Follow [Management's authoring rules](../management-skill/SKILL.md#authoring-rules) for English prose and executable checks. Test broad style or tool instructions one at a time against the same inputs. Keep requirements tied to the consumer, such as a parsed schema or existing design tokens. Use [agent-text ablation](../optimization-skill/references/agent-text-ablation.md) for empirical pruning.

## Workflow

1. Inspect the existing prompt, direct consumer or validator, relevant inputs and observed failures.
2. Replace ambiguous or conflicting guidance with the smallest complete instruction.
3. Verify within this active task. Use one ordinary input and one ambiguous or missing input that changes the answer. Check semantic correctness and exact output format against the consumer. Read back simple value-only edits. Do not start the whole project or compile it to check a prompt unless requested.
4. Deliver the artifact and evidence under [Task Analyze's action completion rule](../task-analyze-skill/SKILL.md#complete-action-requests). Report untested provider behavior or repeatability. For repeatability, one good sample does not prove stability.
5. Ending's memory branch consolidates facts through [inline closeout](../project-memory-skill/SKILL.md#inline-guidance-memory-and-resource-closure) and performs no product verification or code repair. Use [Workflow's resource audit](../workflow-skill/references/ending-resource-audit.md) for resource closure.

## Output-specific checks

| Output | Relevant contract |
| --- | --- |
| Structured data | Schema, exact permitted fields, types, allowed missing values, and cross-field consistency; no unsolicited keys |
| Human-readable content | Requested answer only, audience, factual support, terminology, and useful length/organization |
| Image or multimodal output | Each reference's role; what stays fixed; count, pose, crop, aspect ratio, and actual file/transparency requirements |
| Prompt in executable code | [Code Skill](../code-skill/SKILL.md) and [string integration](../code-skill/references/prompt-generation.md) for syntax, interpolation, and consumers |
| Functional code shipped in Skills | [Skill platform compatibility](../code-skill/references/skill-platform-compatibility.md) |

Match image checks to the intended use. A checkerboard is not alpha. Verify required alpha, file structure and visual fidelity. Apply format-specific restrictions only when the receiving asset requires them.

For actual image jobs, verify prompt acceptance on its own. Apply [image generation and closure](../workflow-skill/references/image-generation.md) for native delivery, owner synchronization, account deletion/readback and owned-tab closure.

## Guardrails

Preserve user authority, authorized scope and acceptance criteria when revising a prompt or diagnosing a failing output.
