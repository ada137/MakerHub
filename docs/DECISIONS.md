# Decisions for owner review

On 2026-12-21 the owner approved D1–D4, then accepted Phase 1 and approved D5 for the catalog. The owner accepted Phase 2 and approved D6 for file management. The owner accepted Phase 3 and approved D7 and D8. The owner accepted Phase 4 and authorized the Phase 5 compatibility review followed by implementation after the D9 choice. The owner reviewed Phase 5 and approved the refinements and Phase 5.5 implementation. On 2026-12-25 the owner accepted both phases and approved D10 for Phase 6, including resin measured in mL and L. On 2026-12-26 the owner approved Phase 6, authorized the local commit and requested [Phase 7](../prompts/07-sales-labels.md). The owner then accepted Phase 7, authorized the local commit and requested [Phase 8](../prompts/08-reports.md). The owner subsequently approved Phase 8, authorized its local commit and approved D11 as recommended for [Phase 9](../prompts/09-automatic-backup.md). The owner approved Phase 9 and requested the D12 recommendation before implementing [Phase 10](../prompts/10-release.md). On 2026-12-28 the owner approved D12, then accepted Phase 10 and authorized a local commit. The build remains private. The [roadmap](ROADMAP.md) defines the scope of each phase. Approval of a design does not start a later phase.

## Confirmed in the starter pack

MakerHub is a single-user Windows desktop app with English UI, PySide6, light and dark themes, custom product images, a managed library and external links. The MVP covers catalog, files, basic inventory, production cost and optional sale price. The [requirements](REQUIREMENTS.md) track advanced work by phase.

## Approved scope

Keep the app offline with no mandatory cloud, machine control or automatic online metadata import.

## Approved foundation decisions · 2026-12-21

| ID | Recommendation | Trade-off and alternative |
|---|---|---|
| D1 | Target currently supported Windows 11 x64 releases first. Test standard CPython 3.14 x64, PySide6 6.12 Qt Widgets and pytest/pytest-qt. Keep the offline boundary above. | Narrows the original Windows 10/11 and Python 3.12+ proposal to one test matrix. If Windows 10 is essential, specify the edition, build and test machine before promising support. [Compatibility review](ARCHITECTURE.md) |
| D2 | Use one local SQLite database per library via SQLAlchemy 2 and Alembic. Use strict application tables, reviewed forward migrations, an exclusive library lock and one writer. Phase 1 stores only library identity and schema version. | More setup than direct sqlite3. The extra layer centralizes transactions and provides an upgrade path through later inventory and sales changes. [Data model](SCHEMA.md) |
| D3 | Allow one active local library on a fixed, unsynced NTFS volume. Use a user-chosen new folder or a recognized library, machine-local settings and a recoverable copy before upgrades. No network libraries, destructive resets or automatic repair. | Gives up live sharing, removable active libraries and sync in exchange for predictable locking and recovery. Portable backups can move libraries between machines. [Storage plan](STORAGE.md) |
| D4 | Use Library and Settings as the first two destinations. Offer System by default with Light and Dark overrides. Use the system accent with a contrast-checked fallback. Keep unavailable actions hidden. | Starting on Library avoids an empty dashboard. An alternative is to default to Light and use a fixed accent. [Wireframes](UI.md) |

These decisions apply to the foundation in the requirements, architecture, schema, storage plan and wireframes. The [foundation plan](ROADMAP.md) includes resolving and locking exact dependency versions after Windows tests. A change to the stack or target goes back for review.

## Decisions to take before the affected phase

| ID | When | Proposal and owner choice |
|---|---|---|
| D5 | 2 · Catalog · Approved 2026-12-21 | Use library-scoped display numbers and stable UUIDs, one category, many tags, collections and technologies. Add material names in Phase 2 to preserve the MVP filter, then add inventory profiles in Phase 6. This keeps the material filter usable before inventory profiles exist. Complete the stock filter in Phase 4 with the ledger. Adopt the statuses, draft duplicate behavior and image limits in the catalog requirements. |
| D6 | 3 · Files · Approved 2026-12-21 | Keep immutable managed revisions. A link points to a source that MakerHub treats as read-only. Snapshot to a new managed asset. Preserve relative folder structure. Allow safe open only for approved document types, use copies for editing and keep machine files copy/reveal only. Allow confirmed overwrite only for verified unchanged prior exports. Use the [storage limits](STORAGE.md) of 10,000 files, 32 folder levels and 20 GiB per attachment. |
| D7 | 4 · Inventory and cost · Approved 2026-12-21 | Use integer stock, reject negative balances per location, compensate mistakes and retain history. Choose one currency per library, CZK by default, fixed precision and explicit cost override. Use entered batch inputs before tracked materials and machines exist. Adopt the [worked examples](REQUIREMENTS.md). |
| D8 | 4 · Recovery · Approved 2026-12-21 | Include manual backup and restore in MVP. Use verified local packages, exclude linked bytes, list links and restore beside the active library with a safety backup and explicit switch. The owner accepts unencrypted local archives containing paths and business data. Warn users before saving. |
| D9 | 5 · Viewer · Approved 2026-12-21 | [Windows comparison](VIEWER.md). Use Qt OpenGL, NumPy and trimesh for STL and geometry-only OBJ with CPU thumbnails. Prefer an embedded 3MF image to a generated mesh cover when there are no photos. | |
| D10 | 6–8 · Approved 2026-12-25 | Apply the production, compatible unit, correction and historical cost rules below. Later phases use effective cost at sale, partial returns and transaction business dates. Alternative cost bases such as FIFO would require additional inventory data. Use a UUID for QR lookup. |
| D11 | 9 · Approved 2026-12-26 | Use the [automatic backup rules](#d11--automatic-backups) below. Start disabled and confirm the local folder, daily time and retention before enabling. |
| D12 | 10 · Approved 2026-12-28 | Use the [private Windows package](#d12--windows-release). Stop before distribution. |
| D13 | Advanced product variants · Open | Decide separately whether thickness, kerf, color or size combinations need their own identity, stock, costs, production files and sales history. Compare independent products, grouped attachments and a parent/variant model before changing the schema. Phase 5.5 preserves names and folder distinctions without creating variants. |

**2026-12-21 · D7 and D8 approved with Phase 4.** D7 uses traceable stock postings and fixed-point batch inputs. Reversals preserve history and a single currency prevents accidental mixing of prices. D8 keeps a full verified local copy and avoids replacing the original during recovery. Encryption is outside this version. Backups include business data and external paths, so the owner chooses a private destination. See [requirements](REQUIREMENTS.md), [implementation boundaries](ARCHITECTURE.md), [data model](SCHEMA.md), [recovery](STORAGE.md) and [acceptance checks](ROADMAP.md).

**2026-12-21 · D9 approved.** The owner chose the smaller, faster Qt probe over PyVistaQt with VTK. The owner also approved Bambu Studio and standard embedded 3MF images to preserve the saved representation when photos are absent. Prefer the designated image and fall back to the first available plate. Full interactive 3MF geometry remains outside Phase 5. See [viewer notes](VIEWER.md), [requirements](REQUIREMENTS.md), [architecture](ARCHITECTURE.md) and [UI](UI.md).

## Beta 1 preparation

**2026-12-29.** The owner requested evaluation of a [source-based Windows setup](SETUP.md). A connected first install lets users obtain third-party binaries directly from their distributors. Keep the portable candidate private pending redistribution review. The experiment leaves the app, storage and D12 unchanged.

**2026-12-28.** The owner approved preparing a [Windows pre-release](BETA-REVIEW.md) with no application features. Separate the beta ZIP and Windows resource versions from the numeric version used by existing backups. Preserve the earlier private ZIP. Prepare release notes, review redistribution, check for private build data and test disposable installations before seeking publication approval. Public source remains GPL-3.0-only. D13 is unchanged.

## Public source license

**2026-12-28.** The owner requested public source and delegated the choice between MIT and GPLv3. Use [GPL-3.0-only](../LICENSE) for MakerHub's own code, documentation and artwork unless otherwise marked. This supersedes the source licensing portion of D12. Both licenses permit sales. GPLv3 preserves the source and redistribution rights of recipients of covered modified versions. Third-party materials retain their own terms.

Publish only the reviewed source history under the GitHub alias. Keep test notes, original metadata, private samples and packaged builds local. The project's Windows release still needs the checks in [the release review](RELEASE.md) and separate approval. This decision does not change library formats, runtime behavior or D13.

## D12 · Windows release

**Proposed on 2026-12-26 and approved by the owner on 2026-12-28.** The original private build predates the [public source license](#public-source-license). Keep this evaluation package local. Preserve each third-party component’s terms. Prepare a local unsigned Windows 11 x64 ZIP containing a versioned folder. Extract the entire folder and start `MakerHub.exe` offline as a standard user. Keep libraries, settings and backups outside it. Update into a fresh folder after making a verified backup. Keep the prior app and a compatible copy of the library for rollback. Opening a migrated library in an older build can fail.

**Why this package** · A [PyInstaller one-folder build](https://pyinstaller.org/en/stable/operating-mode.html) makes runtime files easy to inspect and keeps Qt libraries separate. The [D9 viewer trial](VIEWER.md) worked on this PC. A ZIP needs no installer, admin setup or automatic updater, but the owner must extract the entire folder and manage shortcuts and upgrades. A signed installer could simplify rollout later. [Qt’s deployment tool](https://doc.qt.io/qtforpython-6/deployment/deployment-pyside6-deploy.html) also supports a standalone folder via Nuitka. It introduces a compiler toolchain and a second set of build dependencies without an identified benefit for the first local test. Revisit it if compatibility, size or startup measurements warrant another trial.

**Before sharing** · The [PyInstaller exception](https://pyinstaller.org/en/stable/license.html) concerns the bundler. Check each collected DLL, plugin, Python package, font and icon separately. Inventory actual files and their versions, include licenses and notices, and review [Qt’s LGPL conditions](https://www.qt.io/development/open-source-lgpl-obligations), including library replacement and access to matching source. [Qt PDF](https://doc.qt.io/qt-6/qtpdf-index.html) has additional third-party notices. Exclude unnecessary modules, including WebEngine where possible. Resolve any incompatible terms or missing material before distribution. A future public license, signing and publication each require a separate owner decision.

**Verification plan** · Follow the [release checklist](ROADMAP.md) with temporary profiles and libraries. Confirm that the executable can load all six migration scripts and start its limited preview process without an installed Python. Test prior library schemas, supported backup versions, viewer fallback, reports, labels, accessibility, scaling and large catalogs. Record the machine and distinguish developer-PC results from a clean Windows offline test. The [release prompt](../prompts/10-release.md) requires a stop for owner review. See the updated [requirements](REQUIREMENTS.md), [architecture](ARCHITECTURE.md), [offline guide](USER-GUIDE.md) and [release evidence](RELEASE.md).

## D11 · Automatic backups

**Approved by the owner on 2026-12-26.** Leave scheduling off for each library until the owner confirms a local folder, a daily time and retention in Settings. Suggest **18:00 local time** and **seven verified automatic copies**. Run only while MakerHub has that library open. A missed time triggers one catch-up when possible. A failure leaves the last verified time and previous backups intact. Show both the last attempt and last verified success.

These are full [local packages](STORAGE.md#package-v1). Seven similar backups need about seven times the managed library size, plus space for the next copy and verification. Prefer a separate local drive. Backups contain unencrypted business data and external paths. Keep separate copies of linked files.

Give each setup its own folder and ownership records outside the library. Only after a new successful verification may retention remove an older, unchanged automatic copy belonging to that same setup. Preserve manual and safety copies, altered files, links and anything unrecognized. Warn when ownership cannot be proven. Restored libraries start with scheduling off. See the [storage safeguards](STORAGE.md#phase-9--automatic-backup) and [acceptance checks](ROADMAP.md).

**Rationale** · Bounded retention keeps a recent recovery history without unlimited growth. Keeping every automatic copy would require the owner to manage space manually. See [requirements](REQUIREMENTS.md#automatic-backups), [architecture](ARCHITECTURE.md#phase-9-automatic-backups), [storage](STORAGE.md#phase-9--automatic-backup) and the [Phase 9 prompt](../prompts/09-automatic-backup.md).

## D10 · Production and historical costs

**Approved 2026-12-25.** The owner accepted this recommendation including mL and L and authorized only [Phase 6](../prompts/06-production.md). See [requirements](REQUIREMENTS.md), [design](ARCHITECTURE.md), [schema](SCHEMA.md) and [recovery](STORAGE.md).

**Production.** Track materials separately from finished pieces. Convert g ↔ kg and mm² ↔ m² exactly and keep pieces whole. Add mL ↔ L for resin. A litre can be split into millilitres, but converting resin volume to weight would require material-specific density. Keep that conversion out of this phase.

**2026-12-29 · Production Refresh approved.** The owner approved [all three parts](PRODUCTION-PLAN.md) as one milestone. A maker can plan without a recipe, save totals over several days and sell available output before closing a job. Credit each accepted change immediately. Rejected pieces never advance progress or enter inventory. Explain any reduction and any difference between accepted and target on completion. Check balances, keep the location fixed after posting and deduct actual inputs only on completion. Reversing the job undoes net output and all actual consumption once. Cancellation and archive preserve stock. Only confirmed unposted unfinished jobs can be permanently deleted.

Keep optional estimates separate from actual costs. Divide total cost including waste by accepted pieces only. All rejects have no unit cost. Preserve snapshots, adjustments and adopted estimates separately. Library preferences control required inputs, direct recording and cost tracking. Job-specific edits create private versions. Publishing a version never silently replaces other plans or their files. See [requirements](REQUIREMENTS.md), [architecture](ARCHITECTURE.md) and [schema](SCHEMA.md).

**Approved sales and reporting rules.** Snapshot the effective cost and source at sale time. Missing cost leaves margin unknown. Use linked partial returns up to the remaining quantity and round cumulative refunds so the last return settles the exact line total. Use each event’s business date for reports and posting order for stock. QR codes identify the product by stable UUID in the open library. Phase 7 implements sales, returns and labels. [Phase 8 reports](REQUIREMENTS.md#dashboard-and-reports) apply the same rules without changing posted records.

## Phase 5.5 · Approved scope on 2026-12-21 UTC

The owner approved the [bulk import workflow](REQUIREMENTS.md#bulk-import) and requested a [dedicated prompt](../prompts/05.5-bulk-import.md). An explicit grouping choice lets a collection of unrelated designs become separate products and a multi-file project stay together. The existing attach-to-product workflow remains available. Include editable naming, batch fields, duplicate review, image and role suggestions, and safe SVG previews. Optional LightBurn and CHITUBOX work is limited to feasibility. On 2026-12-22 UTC the owner authorized implementation and requested category suggestions based on manufacturing files. Use reversible suggestions with explicit review, preserving existing metadata. Keep the current schema and dependencies.

**2026-12-25 · Phase 5.5 implementation for review.** Reuse the current category and technology fields, the two import journals and Qt’s existing SVG module. Suggestions are editable, including a general 3D printing category when a mesh gives no reliable FDM or SLA clue. Keep completed groups on cancellation. See the [walkthrough](../README.md#review-bulk-import) and [storage behavior](STORAGE.md#phase-55--bulk-import).

D13 remains open. The original proposed choices remain subject to review where the starter pack did not record confirmation. For each resolution, append the date, ID, owner decision, rationale, alternatives and affected documents. Reconcile requirements, design, milestone prompt and acceptance checks before working on that phase.
