# Production refresh 1 — Editable jobs, progress and inventory

Implement **slice 1 only** of [the Production plan](../docs/PRODUCTION-PLAN.md). This prompt is the work order when the owner sends it to start implementation. Stop for review after this slice.

## Before editing

Read [AGENTS.md](../AGENTS.md), [requirements](../docs/REQUIREMENTS.md), [architecture](../docs/ARCHITECTURE.md), [roadmap](../docs/ROADMAP.md), [decisions](../docs/DECISIONS.md), [progress](../PROGRESS.md) and the full plan. Inspect Git status, existing migrations, production and inventory transactions, sales, reports and backup validation. Preserve unrelated work. Use the project virtual environment, English UI and temporary fixture libraries only.

The owner agreed to incremental finished stock, material deduction at completion and the safeguards below. Reconcile PROD-01 and D10 with these changes in the governing docs. Keep the existing stack and migration strategy. Ask before changing schema strategy, scope or destructive behavior beyond this work order. Never run migrations or deletion against a real library.

## Deliver one working workflow

1. On both the Production page and product tab, allow editing a plan, including date, quantity, stock location and saved recipe version. Allow switching versions during production without losing progress or rewriting historical movements. Keep the product fixed once started. Duplicate into a fresh plan with zero counts. Retain the existing recipe requirement for this slice.
2. Show Planned and In progress separately in the list and dashboard. Add Start, a thin progress bar with a percentage, visible counts and a selected-row editor for cumulative accepted and rejected quantities. Validate whole numbers, preview the stock change and guard unsaved edits when changing rows. Follow the plan’s accepted-only formula. Starting at zero and remaining open at 100% must both work.
3. On Save progress, atomically save counts and credit only the increase in accepted pieces to the job’s inventory location. Use the last persisted job total, independent of sales or on-hand stock. Link dated movements to the job. Recheck state under the writer lock, reject stale edits and make retries safe across restarts. Confirm decreases with a reason and compensate at the original location. Block negative balances with no partial writes. Rejected pieces never affect progress or finished stock.
4. Complete and Finish early must prefill saved counts and post only the outstanding difference. Deduct recorded material consumption once at completion. Preserve existing cost snapshots, shortage checks and explicit reversal. A failed completion must preserve earlier progress and stock. Reversal must undo net output and actual consumption exactly once, respecting prior corrections and subsequent use. Never reverse a sale automatically.
5. Support Cancel and Restore without changing inventory. Require explicit confirmation for permanent deletion of unposted planned, started or cancelled jobs. If any posting history exists, offer recoverable removal from the active list instead, even if the net quantity is zero. Explain that stock remains available. Keep completed and reversed history protected. Provide filters to find inactive jobs.
6. Reconcile inventory history, dashboard, reports, exports, upgrades, integrity checks and backup restore. Preserve existing planned and completed jobs without crediting old output again. Keep validation outside the UI.

Leave recipe-free planning, direct recording, settings, cost adjustments, publishing recipe edits and new Inventory actions to later slices. Use existing sales and stock actions to verify this slice. Do not add a destination selector to Production.

## Prove the workflow

Add regression tests before marking features complete. Use saved recipes for these tests.

- From zero stock, plan 100, save 25 accepted, sell 10, then save 45 accepted. Expect 45% progress, 35 on hand and one sale. Repeat the save, restart, cancel, restore and finish early. Stock must remain 35. Check dated reports and restored backups.
- Save 3 accepted and 1 rejected against 5. Expect 60% and 3 in stock. Change only rejects. Verify unchanged stock and progress. Test all rejects, overproduction, 100% without automatic closure and a valid downward correction.
- Finish at 75 of 100. Verify 75% retained, no invented rejects, no duplicate output and one material deduction. Also complete a planned job directly without prior progress.
- Exercise stale saves, retries, insufficient stock after a sale, failure mid-transaction, material shortage, correction followed by reversal, duplicate reversal, archive and restore, and declined and confirmed deletion. Verify both UI entry points and upgrade from a pre-refresh fixture.

Run the relevant tests, including any new files, then the full suite and diff checks from the project root.

```powershell
.\.venv\Scripts\python.exe -m pytest -q -rsf --tb=short tests/test_production.py tests/test_production_ui.py tests/test_production_upgrade.py tests/test_sales.py tests/test_reports.py tests/test_reports_ui.py tests/test_report_exports.py tests/test_backups.py
.\.venv\Scripts\python.exe -m pytest -q -rsf --tb=short
git diff --check
```

Update PROGRESS.md at each meaningful checkpoint. Review tracked and new files. Report changed files, acceptance results, exact commands and results, skipped or unavailable Windows checks, deviations, risks and a proposed commit message. Stop for owner review. No commit, push, deployment or next slice.
