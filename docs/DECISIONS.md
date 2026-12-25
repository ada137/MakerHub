# Decisions for owner review

On 2026-12-21 the owner approved D1–D4, then accepted Phase 1 and approved D5 for the catalog. The owner accepted Phase 2 and approved D6 for file management. The owner accepted Phase 3 and approved D7 and D8. The owner accepted Phase 4 and authorized the Phase 5 compatibility review followed by implementation after the D9 choice. The owner reviewed Phase 5 and approved the refinements and Phase 5.5 implementation. The [roadmap](ROADMAP.md) defines the scope of each phase. Approval of a design does not start a later phase.

## Confirmed in the starter pack

MakerHub is a single-user Windows desktop app with English UI, PySide6, light and dark themes, custom product images, a managed library and external links. The MVP covers catalog, files, basic inventory, production cost and optional sale price. The advanced features in [requirements](REQUIREMENTS.md) remain planned.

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
| D10 | 6–8 · Production, sales and reporting | Confirm runs with only rejects, units, job corrections, snapshot of the effective cost at sale, partial returns and date rules. Alternative cost bases such as FIFO would require additional inventory data. Use a UUID for QR lookup. |
| D11 | 9 · Scheduled backup | Start disabled. When enabled suggest daily while running, one catch-up and seven verified automatic backups per library. Confirm destination and retention before enabling deletion of owned copies. |
| D12 | Before distribution | Choose the application license and distribution model, review Qt module and third-party terms, and compare PyInstaller with pyside6-deploy. Keep builds private pending approval. |
| D13 | Advanced product variants · Open | Decide separately whether thickness, kerf, color or size combinations need their own identity, stock, costs, production files and sales history. Compare independent products, grouped attachments and a parent/variant model before changing the schema. Phase 5.5 preserves names and folder distinctions without creating variants. |

**2026-12-21 · D7 and D8 approved with Phase 4.** D7 uses traceable stock postings and fixed-point batch inputs. Reversals preserve history and a single currency prevents accidental mixing of prices. D8 keeps a full verified local copy and avoids replacing the original during recovery. Encryption is outside this version. Backups include business data and external paths, so the owner chooses a private destination. See [requirements](REQUIREMENTS.md), [implementation boundaries](ARCHITECTURE.md), [data model](SCHEMA.md), [recovery](STORAGE.md) and [acceptance checks](ROADMAP.md).

**2026-12-21 · D9 approved.** The owner chose the smaller, faster Qt probe over PyVistaQt with VTK. The owner also approved Bambu Studio and standard embedded 3MF images to preserve the saved representation when photos are absent. Prefer the designated image and fall back to the first available plate. Full interactive 3MF geometry remains outside Phase 5. See [viewer notes](VIEWER.md), [requirements](REQUIREMENTS.md), [architecture](ARCHITECTURE.md) and [UI](UI.md).

## Phase 5.5 · Approved scope on 2026-12-21 UTC

The owner approved the [bulk import workflow](REQUIREMENTS.md#bulk-import) and requested a [dedicated prompt](../prompts/05.5-bulk-import.md). An explicit grouping choice lets a collection of unrelated designs become separate products and a multi-file project stay together. The existing attach-to-product workflow remains available. Include editable naming, batch fields, duplicate review, image and role suggestions, and safe SVG previews. Optional LightBurn and CHITUBOX work is limited to feasibility. On 2026-12-22 UTC the owner authorized implementation and requested category suggestions based on manufacturing files. Use reversible suggestions with explicit review, preserving existing metadata. Keep the current schema and dependencies.

**2026-12-25 · Phase 5.5 implementation for review.** Reuse the current category and technology fields, the two import journals and Qt’s existing SVG module. Suggestions are editable, including a general 3D printing category when a mesh gives no reliable FDM or SLA clue. Keep completed groups on cancellation. See the [walkthrough](../README.md#review-bulk-import) and [storage behavior](STORAGE.md#phase-55--bulk-import).

D10–D13 remain open. The original proposed choices remain subject to review where the starter pack did not record confirmation. For each resolution, append the date, ID, owner decision, rationale, alternatives and affected documents. Reconcile requirements, design, milestone prompt and acceptance checks before working on that phase.
