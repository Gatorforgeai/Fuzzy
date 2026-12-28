# Real-Time Camera-to-Plate-Solver Frame Pipeline

Design an asynchronous camera-to-plate-solver processing pipeline for a mobile astronomical pointing assistant where camera frames arrive at 15–30 Hz while star-field plate solving takes 150–600 ms.

## Hard Constraints
- UI frame preview must stay responsive at >= 30 fps with zero main-thread blocking.
- Stale solver results produced before a rapid telescope slew must NEVER overwrite the current sky overlay.
- Bounded memory usage: sustained 2-hour observing sessions must not accumulate unbounded frame buffers or leak native buffers.
- Must recover cleanly from solver timeouts, failed star extraction (clouds/obstruction), and lifecycle pauses.

## Deliverable
Propose one complete, internally consistent software architecture. Specify:
1. Concurrency model, backpressure policy, and frame queue contract.
2. Stale-result rejection mechanism (acquisition vs. completion validity).
3. Failure/recovery state machine and resource-lifetime cleanup guarantees.
4. Underspecified system requirements you would clarify before writing production code.
