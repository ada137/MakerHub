# Production refresh

**Workflow agreed for implementation planning · 2026-12-29**

Use the [full implementation prompt](../prompts/production-refresh.md) for one milestone covering all three parts. The [first-part prompt](../prompts/production-refresh-01.md) remains available for a narrower request. This plan alone does not start implementation or authorize changes to a real library.

## What the maker should be able to do

Plan five gifts in seconds, come back tomorrow to record three finished pieces and one reject, then finish the job when ready. A maker repeating the same batch can start with a saved recipe. A workshop can require estimates before scheduling work.

### Production list

```text
Plan job     Record production                 Show [Active jobs v]

Product         Status          Progress           Accepted   Rejected
Keyring         In progress     ██████░░░░  60%       3 / 5       1
Desk stand      Planned         ░░░░░░░░░░   0%       0 / 2       0

Selected job · Keyring                         2 more accepted pieces needed
Accepted [ 3 ]    Rejected [ 1 ]    [Save progress]    [Complete…]
Edit job     Edit recipe     Duplicate     More actions
```

Select a row to edit **totals so far** for that job. Saving 3 accepted and 1 rejected twice leaves progress at 60%. Preview the inventory change before saving. Handle reductions as stock corrections. Prompt to save or discard unsaved changes before switching rows. Keep the thin bar, percentage and counts readable with keyboard navigation, high contrast and Windows scaling.

**Owner decision — Only accepted pieces count toward progress.** Calculate `min(100, floor(100 × accepted / planned))`. Remaining quantity is `max(0, planned − accepted)`. Show exact counts even above target. Rejected pieces are recorded separately for statistics and optional cost or price calculations only. They never increase progress, reduce the remaining quantity or enter finished stock. When costing a batch, divide total cost including waste by accepted pieces. With zero accepted pieces, unit cost is unavailable.

### Job actions

| Status | Available actions |
| --- | --- |
| Planned | Edit details or recipe, start, save progress, complete directly, duplicate, cancel or delete |
| In progress | Update counts, edit details or recipe, complete, finish early, duplicate, cancel or delete |
| Cancelled | Restore, duplicate or delete |
| Completed | View, add or correct costs when tracking is on, duplicate, save as recipe or reverse once |
| Reversed | View original and correction or duplicate as a fresh plan |

- **Plan job** works with any active product by default. Ask for quantity, default the date to today and suggest a stock location. Offer **No recipe** and **Add details later**. Keep notes, steps, files, machines, materials, duration and estimated cost optional. Resolve the stock location before posting.
- **Start** sets In progress even at zero. Saving a positive accepted count also starts the job. A plan must have a positive whole quantity. Counts must be nonnegative whole numbers. Keep the same product once work starts. Warn before lowering the plan below the accepted quantity.
- **Save progress** saves cumulative counts and immediately adds newly accepted pieces to inventory. Reaching 100% never completes a job automatically.
- **Complete** opens a review with saved totals prefilled. Confirm actual counts, including explicit zeros, at least one processed piece and a reason if accepted quantity differs from plan. Allow early finish, extra output and all rejects. Show actual totals even if the bar stops short of 100%. Status indicates closure.
- **Record production** opens the same completion review without a separate planning step. Dismissing it creates no job. **Duplicate** copies planning details only, resets date to today and clears progress, actuals and history.

**Owner decision 1 — Give makers control over unfinished jobs.** Offer both Cancel and Delete on planned and in-progress jobs, even with saved counts. Make Finish early directly available on the selected in-progress job.

- **Finish early** opens the normal completion review below target. For 75 accepted out of 100, suggest “Enough pieces made” as an editable reason. Confirm actual consumption and output, then show **Completed early · 75/100 (75%)**. Preserve the original target. Close the job with no outstanding task for the other 25. Never count them as rejects.
- **Cancel job** stops further work and preserves all counts and stock already posted. Offer Finish early to finalize actual inputs and costs. Restore returns to the previous status with counts intact. Hide cancelled and reversed jobs by default and provide filters to find them.
- **Delete job** permanently removes an unposted planned, in-progress or cancelled job. Confirm with the product, date, target and both counts. Warn that saved progress will be lost and no inventory changes will be made. Offer cancellation as a reversible alternative on active jobs. Recheck status and postings in the transaction. For jobs with stock history, offer **Delete from list** as a recoverable archive with an explicit notice that stock remains available. Never delete completed or reversed jobs, shared recipes or source files.

## Recipes and costs

From a planned or active job, choose, change, detach or create a recipe. Default edits to **This job only**. Also offer **Save as new version for this job and future jobs**. For **Update other planned jobs**, preview the affected jobs using the same previous version, let the user select them and confirm. Exclude started, cancelled and historical jobs from bulk updates. Never silently replace local changes, progress, actuals or pinned files. Show the effect on estimates before saving.

Preserve earlier versions. Scale per-piece material quantities with planned output. Keep batch time separate. **Save as recipe** from a finished job should open a draft for review of per-piece amounts, waste and batch time before saving.

### Settings → Production

Proposed per-library defaults. Apply rules when saving a new plan or completing work as indicated. Existing plans remain usable after settings change.

| Setting | Default | When enabled |
| --- | --- | --- |
| Require a recipe to plan a job | Off | Require a saved version before scheduling |
| Track production costs | On | Show optional cost fields, calculations and adjustments |
| Require an estimated cost to plan a job | Off | While tracking is on, accept an explicit batch estimate or a complete calculated estimate, independently of recipe |
| Require material consumption on completion | Off | Require recorded actual consumption |
| Require production time on completion | Off | Require actual duration |
| Allow recording production without planning | On | Offer Record production with normal completion checks |

### Owner decision 2 — Optional costs and corrections after completion

- **Track production costs** can be switched off in Settings → Production. Hide production cost fields and actions, skip cost calculations and suspend the estimate requirement. Keep material quantities, stock movements and existing financial history intact. Re-enabling restores access and the previous preference. Jobs made while tracking was off remain unpriced until the user adds costs.
- With tracking on, offer **Calculate from recorded inputs**, **Enter batch cost** and **Skip for now** unless an estimate is required for planning. Label approximate amounts **Estimated**. Show **Unknown** for missing costs, **Partial** for incomplete pricing and **Calculated** for fully priced actual inputs. Identify manual actual totals by source. A manual total replaces the displayed batch total without adding the same inputs twice. Keep estimates separate from actuals and distinguish an explicit zero from missing data.
- Offer **Add cost** or **Correct cost** on completed jobs, including those finished early. Preview the old and new batch and per-accepted-piece costs. Save a dated adjustment with source and reason. Preserve the original completion snapshot and every revision. Show the latest effective amount in production views, reports and exports, with history available. Never count multiple revisions as separate batches.
- A cost adjustment changes no quantities, stock movements, sale prices, historical sales margins or previously adopted product estimates. Keep **Use as estimate** explicit for eligible batches. Reversed jobs remain read-only. Missing costs must never appear as zero in reports, exports or margins.

### Owner decision 3 — Accepted pieces enter inventory immediately

Production records what was made. Every saved increase in accepted pieces goes to the job’s inventory location, even while the job is in progress. Remove the destination dropdown and mixed allocation from Production. In Inventory, offer **Remove from stock** with a reason, **Personal use**, **Gift**, **Prototype / testing** and **Record sale**. Use the existing sale workflow to deduct sold stock once. Only a sale creates revenue.

| Action on a 100-piece job | Accepted total | Inventory change | On hand from zero |
| --- | ---: | ---: | ---: |
| Save progress | 25 | +25 | 25 |
| Sell 10 from Inventory | 25 | −10 | 15 |
| Save progress | 45 | +20 | 35 |
| Save again or finish early at 45 | 45 | 0 | 35 |

Compute the change from the previous saved accepted total for this job, never from on-hand stock or the target. Rejects, sales, removals and gifts never change that total. Record the full accepted output even above target. Only the displayed percentage is capped.

Save the counts and linked stock movement atomically. Reject stale edits and make retries safe. Completion, including direct recording and early finish, posts only the remaining difference. Count each movement once on its posting date in reports. Preserve links to the original locations for corrections and reversal.

**Agreed safeguards.** Confirm a downward correction with the quantity and reason. Post a compensating movement at the original location. Block the entire change if stock would become negative. Never undo a sale automatically. A whole-job reversal must account for prior corrections and undo only net production once. Keep actual material deductions at completion for now. If completion fails, retain previously saved output and roll back only the failed transaction. Creating jobs without a catalog product remains outside this proposal.

## Handoff for the next coding chat

Read AGENTS.md, [requirements](REQUIREMENTS.md), [architecture](ARCHITECTURE.md), [roadmap](ROADMAP.md), [decisions](DECISIONS.md) and [progress](../PROGRESS.md). Follow the scope of the work order the owner sends. The current PROD-01 and D10 rules fix a recipe version at planning and post output at completion. Update these rules during slice 1 to reflect the agreed posting and deletion behavior. Check the current schema, cost requirements and backup checks before proposing changes. Ask before changing schema strategy or expanding destructive behavior beyond the agreed scope. Update governing documents when decisions are approved.

Implementation order for the full milestone. Test and record progress between parts, then continue automatically.

1. **Editable jobs and progress.** Cover both the Production page and product tab. Add the row controls, lifecycle, filters, cancellation, restore and approved deletion. Support switching saved versions on a plan. Implement incremental inventory posting, corrections and reversal together. Show Planned and In progress separately on the dashboard.
2. **Quick jobs and settings.** Support recipe-free planning, optional estimates and actuals, direct recording, the cost toggle, historical adjustments and missing costs throughout reports and exports. Avoid dummy recipes and fabricated consumption.
3. **Recipe reuse and Inventory actions.** Add job-specific edits, version publishing, selective updates, saving a batch as a recipe and Inventory actions for removal, use, gifts and sales.

Start with `src/makerhub/ui/{production,job_forms,recipes}.py`, `domain/production.py`, `services/production.py` and `storage/{recipes,production,production_checks}.py` under the same package. Keep validation outside the UI. Recheck job state on save to prevent stale edits. Preserve old plans, versions, completed jobs, costs, stock history and backup compatibility. Completion must atomically post only unsaved output changes and actual consumption once. Reject shortages without partial changes.

### Acceptance checks

- Run the 25 → sale of 10 → 45 example above. Retry after restart, cancel and restore, then finish early. Verify 35 on hand, 45 produced and one sale. Test a stale edit and an excessive downward correction. Both must leave counts and balances unchanged.
- Plan five without a recipe under default settings. Save 3 accepted and 1 rejected twice. After switching rows and restarting, verify 60% with 2 remaining. Increase rejects to 5 and verify no change to progress. At 5 accepted verify 100% with 5 in stock and the job still open. Correct to 4 accepted and verify 80% with 4 in stock. All rejects must show 0% and leave the full target outstanding.
- Edit the recipe on an existing plan. Verify job-only, future and selected-plan changes independently. Confirm previous versions and completed history remain intact.
- Test declining and confirming deletion for planned, started and cancelled jobs with and without counts where applicable. Verify cancellation and restoration preserve counts. Neither cancellation nor deletion posts inventory or costs. Verify that removing a started job with stock history from the list preserves the ledger. Block permanent deletion of posted jobs.
- Finish early at 75 accepted out of 100. Verify the closed job retains 75%, drops out of active work, leaves exactly 75 pieces credited across all saves and deducts actual inputs once, and records no rejects for the unmade 25.
- Disable tracking with required estimates enabled. Plan and complete without costs, then re-enable tracking and verify history and settings. Add a cost to a completed batch of 10 accepted and 2 rejected. Correct €20 to €18 and verify €1.80 per accepted piece, both revisions retained, one effective total and unchanged stock, adopted estimates and past sales. Verify zero accepted gives no unit cost.
- Test each setting independently and in combination. Check direct recording, unknown versus zero costs, all rejects, overrun, early finish, shortages, retries, reversal and personal use without sales.
- Upgrade a temporary copy of a fixture library, restore a backup and reconcile dashboard totals, reports and exports. Never use a real library.

Suggested Windows commands after adding regression tests, from the project root:

```powershell
.\.venv\Scripts\python.exe -m pytest -q -rsf --tb=short tests/test_production.py tests/test_production_ui.py tests/test_production_upgrade.py tests/test_reports.py tests/test_reports_ui.py tests/test_report_exports.py tests/test_backups.py
.\.venv\Scripts\python.exe -m pytest -q -rsf --tb=short
git diff --check
```

Record exact results, skipped checks and manual Windows review in PROGRESS.md. Review the diff, report deviations and risks, propose a commit message and stop for review at the end of the requested milestone. No automatic commit or publication.
