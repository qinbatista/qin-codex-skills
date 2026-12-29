# Ending migration

Finish verification and repairs in the active task. Follow [Project Memory's inline closeout](../../project-memory-skill/SKILL.md#inline-guidance-memory-and-resource-closure) and [Workflow's resource audit](../../workflow-skill/references/ending-resource-audit.md) in that same chat. Leave conversation creation, archival and deletion to the user unless they explicitly request an operation.

The retired `ending_verification_plan.py` and `ending_task_ledger.py` commands reject old plans. Use [task_verification.py](../scripts/task_verification.py) to choose a focused check and [ending_memory.py](../../project-memory-skill/scripts/ending_memory.py) to record durable results. If the vault is unavailable, report the pending write and continue cleanup.
