# Production refresh — Full implementation in one run

Implement all three parts of the [Production plan](../docs/PRODUCTION-PLAN.md) as **one milestone**. Use this work order when the owner requests the full refresh. The separate first-part prompt is for a narrower request only. Continue through all three checkpoints without waiting for owner review between them.

Read [AGENTS.md](../AGENTS.md), [requirements](../docs/REQUIREMENTS.md), [architecture](../docs/ARCHITECTURE.md), [roadmap](../docs/ROADMAP.md), [decisions](../docs/DECISIONS.md), [progress](../PROGRESS.md) and the entire plan before editing. Inspect Git status and existing code, migrations, tests and backup validation. Preserve unrelated work. Use English, the project virtual environment and temporary fixture libraries only. Treat the agreed plan as the update to PROD-01 and D10 for this milestone. Update governing documents and user guidance accordingly.

Keep the current stack, separation of layers and migration strategy. Design persistence for all three parts together before editing. Preserve existing library data, historical costs, file revisions and sales. Never open a real library. Ask only when required by AGENTS.md or a genuine blocker, including changes to scope, stack, schema strategy or destructive behavior beyond the plan.

## Internal checkpoints

At each checkpoint implement and test the behavior, fix regressions, then update PROGRESS.md with files, exact commands, results, unresolved issues and the next action. Continue automatically. If interrupted, record the last verified state and incomplete work so a later session can resume without repeating completed steps.

1. **Jobs and inventory.** Implement the plan’s lifecycle on both Production entry points, including editable plans, saved recipe switching, duplication, row progress, filters, dashboard, early completion, cancellation, restore and deletion safeguards. Save cumulative counts and post only the accepted difference atomically. Handle stale edits, retries, corrections at original locations, shortages and whole-job reversal. Never permanently delete a job with posting history. Deduct materials at completion once. Verify the 25 → sell 10 → 45 example, early completion, failed completion after earlier saves, upgrades and backup restoration.
2. **Quick jobs and costs.** Implement recipe-free planning by default, direct recording, all six per-library settings and their interactions. Support automatic and manual costs, estimates, missing or partial prices, explicit zero and dated adjustments after completion. Preserve original snapshots, prior sales and explicit product estimates. Test disabling tracking with required estimates, re-enabling, all rejects, retries and cost history through reports and exports.
3. **Recipe reuse and Inventory.** Implement job-only edits, publishing versions, previewing and confirming updates to selected eligible plans and saving finished work as a recipe. Protect local changes, pinned revisions and history. Connect Inventory actions for removal, personal use, gifts, testing and sales through existing stock and sales services. Verify stock changes once and only sales generate revenue. Keep all accepted output going to inventory.

## Final verification and handoff

Run every applicable acceptance check in the plan. Add automated coverage for domain, storage, services, both UI entry points, dashboard, reports, exports, upgrades and backup restore. Exercise the combined workflow from a recipe-free plan through partial production, a sale, further progress, early completion and a later cost correction. Verify that restarting and restoring preserve balances and history.

Run the relevant tests at each checkpoint. At the end run the plan’s Windows commands including the full suite and `git diff --check`. Inspect the diff and new files. Report acceptance results by checkpoint, changed files, exact commands and results, skipped or unavailable Windows checks, deviations, risks and a proposed commit message. Stop for owner review after this milestone. No commit, push, publication, deployment or unrelated milestone.
