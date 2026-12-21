# SUMMARY collection and verification register

This register applies to the [selected Stage 2 images](../../stage2_results/s2_mvp01/s2.6/boundary/target.json). It preserves the [catalogue](../../prototypes/stage1/catalogue.psv) and [domain definitions](../stage1/metrics.md). All observations here come from **host execution** of production code or inspection of linked code. No Stage 2 board data exists.

## How to read the checks

The [event fixture](../../tests/stage2/test_values.c) drives the production session, timer, hooks, allocator and M2 writer across a synthetic counter crossing. A [separate oracle](../../tests/stage2/check_values.py) calculates expected values from event times and block geometry. It checks [68 decoded results](../../stage2_results/s2_mvp01/s2.6/verify-values.log) for exact value, status and reason. The examples below give task 1 unless stated. The second lifetime covers only 10 increments. Task 1 covers 53. Two tasks can be resident at once. The scheduler span includes interrupts, idle decisions, VM and probe activity. No exclusive CPU accounting or inferred scheduler overhead follows from a residual.

- **V** covers [calls and registration](../../tests/stage2/test_tasks.c) and the [real five-task workload](../../tests/stage2/test_workload.c). **S** uses [synthetic intervals](../../tests/stage2/test_state.c) and [production scheduler operations](../../tests/stage2/test_scheduler.c) including injected ticks.
- **M** uses [allocator operations and independent checks](../../tests/stage2/test_memory.c) in four runtime and assertion configurations. **R** uses [production frames](../../tests/stage2/test_report.c) and [accepted host validation](../../tests/stage2/check_reports.py), including loss, missing populations and failure paths. [Grouped logs](../../stage2_results/s2_mvp01/s2.6/host-final.log) identify the actual commands.
- All cycle rows are unsigned 64-bit and require a closed, assured, continuous epoch. An unassured or failed counter invalidates those rows, including earlier samples. Counts, ticks, endpoint bytes and ppm are unsigned 32-bit. Successful requested traffic is unsigned 64-bit. Saturation latches error flags. Invalid rows carry no usable numeric value. Totals with no events can be measured zero. A maximum with no sample is unavailable. No interpolation across loss.
- A capability must be both compiled and selected. Inactive optional families have no wire rows except the explicit disabled idle row. The plan distinguishes compiled and effective masks. Failure before an admissible open or a fatal non-return can leave no session report. A completed frame can still contain invalid data.

## Per-metric dispositions

Each row is implemented in firmware except the two explicitly host-derived rows. A register field populated before fatal termination has a narrower survival guarantee than a completed report. None of the 40 rows has been physically qualified in these images.

|Canonical ID|Authoritative collection and validity|Oracle example and additional checks|
|---|---|---|
|`app.cycles`|`profile_begin` through `profile_finish`, from first to final CYCCNT observation. Includes the scheduler call and boundary work inside the stamps, excludes inventory, reconciliation and output.|53. R exercises gap, unknown epoch, maximum and accumulator overflow.|
|`vm.dispatches`|Every valid scheduler-side outer `profile_enter` including unknown tasks. Invalid on order loss.|4. V compares 20 entries and returns with a separate native observer.|
|`vm.unmatched`|Entry lookup miss. No default attribution or inference from task names.|0. V exercises misses after capacity exhaustion.|
|`vm.changes`|Adjacent different known lifetime IDs. Unknown breaks the chain. Report covered pairs over dispatches minus one when partial.|1. V checks reselection. R observes 7 changed pairs of 7 known, 8 possible. No usable pairs with misses is unavailable.|
|`task.calls`|Known outer VM entry per lifetime, including a subsequently clipped call.|3. V checks address reuse, incomplete calls and saturation.|
|`task.cycles`|Sum paired VM entry to return, inclusive of IRQ time. A clipped call or bad pairing invalidates the sum.|15 from 6 + 5 + 4. R covers clipped calls, V covers repeated dispatch.|
|`task.completed`|Paired result 1. Rotation, deletion and a successful scheduler return alone do not count.|1. V sees one per workload. Cut or unknown outcome invalidates terminal counts.|
|`task.exceptions`|Paired result 2. Same terminal coverage rule.|1. R checks an exception frame. V checks unclassified returns.|
|`task.ready`|Time in committed READY including a left-censored initial episode and same-owner rotations.|13. S checks clipped state sums and immediate selection.|
|`task.running`|From RUNNING commitment to the next state change, deletion or cut. Can end inside the VM call.|18. S independently checks an 11-cycle VM interval against 10 RUNNING cycles in another trace.|
|`task.waiting`|WAITING residence with wait reason. Sleep, mutex and join are distinct causes.|5. S checks timer wake, join and suspension.|
|`task.suspended`|SUSPENDED residence, including reason clearance without a state change.|3. S clears a suspended joiner and a mutex waiter.|
|`task.dormant`|DORMANT through restart, retirement or close. The record survives retirement.|14. S checks creation, completion and deletion.|
|`sched.idle`|Enter no-ready loop after the exit check. Close at the next busy decision, exit or session cut. Logical idle includes intervening activity.|4. S injects a wake on unmask. R covers disabled idle.|
|`task.ready_n`|Count fully observed READY to RUNNING pairs. Exclude seeded, abandoned and open episodes.|3. S includes a zero-delay choice.|
|`task.ready_max`|Maximum of that population in increments, with no lower bound of one.|5. S verifies measured zero and censoring.|
|`task.wake_n`|Subset released from sleep by explicit or timer wake and then selected. Join and mutex release excluded.|1. Task 2 has 0. S exercises early and timer wakes.|
|`task.wake_max`|Maximum READY delay within the sleep-wake subset.|2. Task 2 unavailable. R validates the subset against the ready population.|
|`task.censored`|One per READY episode already open at seed, left without selection, retired or still open at close. No double count.|1. S independently checks two censored intervals.|
|`task.late_ticks`|Maximum unsigned wake tick minus stored deadline after the strict positive signed test. Requires known sleep horizon and lateness below 2³¹ delivered ticks. Seeded unknown horizon invalidates this result.|3. S verifies equality, one tick late, wrap and unknown origin. Task 2 has no expiry.|
|`task.yields`|Voluntary yield request at the flag write. Count repeated requests separately.|2. V sees 10 in the yield workload. S checks saturation.|
|`task.preempt`|Per-target request in `preempt_running_task`. No requirement for a subsequent owner change.|1. V sees 5 in the preempt workload.|
|`task.slice`|Timeslice decrement reaching zero at the ready head. Count even outside a paired invocation.|2. S checks head expiry without a response sample.|
|`task.response_n`|First request of any of the three kinds for the current VM owner to the corresponding return. At most one response per call.|2. S checks repeated requests and no eligible pair.|
|`task.response_max`|Longest complete first-request to return span. A cut invalidates the pair-dependent population.|5 from max(10−5, 21−17). Task 2 unavailable.|
|`heap.live`|At open and close, sum used payload including permanent tail payload. Exclude used headers.|120 → 576. M checks independent usable statistics, unchanged and moving resize.|
|`heap.occupied`|Sum physical extents of used blocks including terminal block and headers. Exclude pool-control structure.|128 → 584. M checks conservation with free extents.|
|`heap.free`|Sum potential payloads of free blocks, subtract a used header from each extent.|29,916 → 29,456. M checks exact fit and coalescing.|
|`heap.largest`|Maximum such free payload at each walk. Zero for no free block. Geometry alone gives no guarantee for arbitrary future requests.|29,916 → 29,196. M checks exact fit and one-byte excess.|
|`heap.holes`|Count physical free blocks, independent of free-list traversal.|1 → 2. M checks holes against allocator statistics.|
|`heap.edges`|Count adjacent used/free changes, including the edge to the terminal block, with no imaginary edge before the first block.|2 → 3. M separately checks four changes with two internal holes.|
|`heap.fragment`|Host derives floor(10⁶ × (free − largest) / free). Unavailable for zero free bytes or missing operands.|0 → 8,826 ppm. R checks `no_free`.|
|`heap.pressure`|Host derives floor(10⁶ × occupied / arena) per snapshot. Unavailable on unreliable geometry.|4,259 → 19,435 ppm. R sees 1,000,000 for full and unavailable after pool replacement.|
|`alloc.requested`|Sum successful raw request sizes once. Account tail extensions and successful in-place resizes. Moving growth delegates to new allocation. No live-request claim.|831 from 160 + 96 + 512 + 63. M checks unchanged and permanent growth. R checks overflow.|
|`alloc.peak`|Peak event-tracked usable bytes seeded from the open walk. Include old and new blocks during a move. Reject on accounting error or failed close walk.|768 from 160 + 96 + 512. M checks seeding, transient overlap and reset. R rejects broken balance.|
|`alloc.new`|Successful new allocation commits including permanent and delegated moving growth. Exclude in-place resize.|3. M checks tail, fallback and null delegation.|
|`alloc.freed`|Save usable size before merge. Count committed releases including moving and non-null zero resize. No null release event.|2. M checks coalescing and movement.|
|`alloc.resizes`|Raw reallocation attempts at entry, including null and zero. Delegate events remain separate.|2. M verifies the failed moving attempt in the substituted fatal path.|
|`alloc.failures`|Increment before fatal allocation exhaustion. Only a closed session can report. Genuine non-return has no promised M2 delivery.|0 on ordinary completion. M directly observes 1 before both fatal exits under host substitution. No durable failure-size record.|
|`alloc.errors`|Accounting faults including underflow, impossible growth, a pool replacement or disagreement with the final walk. Invalidate the peak on error.|0. M injects disagreement, malformed extent, replacement and impossible subtraction.|

## Source and boundary checks

[Scheduler](../../firmware/Core/mrubyc_src/rrt0.c) registers a task after insert and retires it before close. The timer-enabled outer VM call at lines 444–446 is the sole producer of dispatch and return events. [Task hooks](../../firmware/Core/mrubyc/profile_tasks.c) use `profile_enter`, `profile_leave`, `change`, `end_state`, `profile_idle` and `profile_request` logic. A reorder alone does not divide residence. The five intervals partition the *observed* lifetime of a task with continuous state evidence. Invalid transitions poison that partition. Requests at rrt0.c lines 157, 186 and 671 are independent of the state partition. Hardware tick delivery and continuity of the signed deadline horizon remain deployment obligations.

[Allocator](../../firmware/Core/mrubyc_src/alloc.c) lines 248–310 contain the geometry and bounded independent walker. New and permanent commits occur at 804 and 884, free at 1020, resize entry at 1041, successful in-place updates at 1094 and 1118, exhaustion at 744. [Ledger](../../firmware/Core/mrubyc/profile_memory.c) runs on the allocating thread. The open and close walks need quiescence. No free-list integrity proof, ownership, original calloc multiplicand, total SRAM or per-method memory claim follows. The host oracle's 30,048-byte arena differs from the 30,376-byte ARM arena.

[Writer](../../firmware/Core/mrubyc/profile_report.c) emits 38 direct definitions when applicable. [Host derivation](../../prototypes/stage1/report.py) supplies two definitions at each endpoint. The nine later catalogue entries remain outside MVP collection. They are `alloc.failure_size`, `heap.checks`, `irq.covered`, `sched.segments`, `opcode.fetch`, `opcode.samples`, `opcode.cycles`, `sample.hits` and `trace.events`. Historical diagnostics retain their separate meanings.
