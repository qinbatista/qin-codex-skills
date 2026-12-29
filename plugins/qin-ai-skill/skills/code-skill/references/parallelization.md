# Parallel Code

Apply this rule to every task, including planning, tool use, implementation and verification. Identify actual prerequisites and shared writers. Start independent units as soon as they are ready. Use the highest concurrency that improves end-to-end time within the available resources and authorized scope. Respect explicit ordering, tool restrictions and approval boundaries. Delegation still requires its own authorization.

For example, download independent files concurrently. Verify each completed file immediately and let its consumer start while other downloads continue. Prefetch independent parts of large files within a shared limit. Keep ordered writes to the same file sequential. Wait for the full set only at a step that requires it, such as activating a complete installation.

- Measure throughput and contention. Share limits across nested work, bound queued data, and reduce concurrency when throttling, memory pressure or competing disk operations slow the job.
- Stop scheduling dependent work after a failure. Cancel queued work and wait for active writers before reclaiming their inputs or temporary destinations.

- Preserve output values/order, failure semantics, cancellation, cleanup, and side effects. Collect ordered results or carry indexes and sort once.
- Isolate writes by output path or use one ordered writer. Bound workers for rate limits, memory, file handles, and subprocess capacity.
- Keep shared mutable state, transaction order, global randomness, and exact floating-point reductions sequential unless an explicit design preserves their contract.
- Python: prefer `ThreadPoolExecutor` for I/O and safely picklable pure functions in `ProcessPoolExecutor` for CPU work. Use `asyncio` when the surrounding interface is already async.

When changing runtime concurrency, compare sequential and parallel results for empty, single, and multiple inputs plus a meaningful failure case. Measure critical-path elapsed time; structural review or compilation alone does not establish equivalence or speedup. State what remains untested when a baseline is unavailable.
