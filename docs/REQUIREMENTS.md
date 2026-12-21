# MakerHub — Product specification
The owner approved [D1–D8](DECISIONS.md) on 2026-12-21 through Phase 4. The later baseline remains proposed. All UI and project documentation in English.

## Product and scope
Local-first, offline, single-user Windows desktop application for digital manufacturing assets and physical inventory. Support 3D printing, laser engraving, laser cutting, CNC and user-defined technologies; a product may use several technologies. No accounts, mandatory cloud, machine control, scraping or marketplace integration. MVP includes catalog, file management, basic stock, costs and manual backup. Later milestones deliver all advanced features below.

## Functional requirements
| ID | Requirement | Release |
|---|---|---|
| LIB-01 | Create, edit, duplicate metadata, archive and restore products; stable human-readable ID and internal UUID; name required; description, category, collections, tags, technologies, status, favorite, source URL, author, license, notes and timestamps. | MVP |
| LIB-02 | Responsive image-card grid and sortable table, combined search and filters (technology, category, collection, tag, status, material, stock, favorite); clear filters, empty states and persistent view preferences. | MVP |
| LIB-03 | Import user photos via picker or drag/drop, multiple images, choose cover, reorder, remove; preserve original and generate cached thumbnails; manual cover takes precedence over automatic preview. | MVP |
| FILE-01 | Attach arbitrary file types and folders; recognize STL, OBJ, 3MF, STEP, SVG, DXF, G-code, NC, PDF, ZIP and images without requiring preview support. Roles: source, production-ready, documentation, other. | MVP |
| FILE-02 | Managed copies or explicit external links; relative managed paths, absolute external paths, missing-link detection and relink; never modify original sources. | MVP |
| FILE-03 | Copy selected files or current production-ready set to Windows known Desktop folder or configurable destination; default product-named subfolder for sets; conflict dialog skip/rename/explicit overwrite, no silent overwrite; report partial failures. Open with OS association, reveal in Explorer. Never execute machine instructions. | MVP |
| FILE-04 | Immutable managed revisions, revision note/date/hash, current revision selection, rollback by selecting earlier revision; linked files are not versioned unless explicitly snapshotted. SHA-256 duplicate warning, not automatic deletion. | MVP |
| INV-01 | Integer finished-product stock, location, optional reorder threshold; stock movements for opening balance, production, use, gift, damage, adjustment, sale and return. Audit trail; no negative stock by default; reverse mistakes via compensating movement. | MVP |
| COST-01 | Manual unit cost or calculated estimate; optional sale price; distinguish unknown from zero. Currency configurable (default CZK); no implicit FX conversion. | MVP |
| VIEW-01 | Automatic cached STL/OBJ thumbnails; evaluate 3MF support separately; unsupported/corrupt formats get placeholders. Interactive rotate, pan, zoom, reset and fit for supported meshes; no mesh editing. | Later |
| MAT-01 | Materials: name, type, unit (g, kg, mm², m², piece etc.), supplier, price per unit, stock, reorder threshold, location; compatible unit conversions only; movement history. | Later |
| MACH-01 | Machine profiles: name, technology, model, nominal power, hourly wear rate, notes, active/archive. No machine connection. | Later |
| PROD-01 | Production recipes with multiple steps, machines, material quantities, settings and file revisions; jobs with date, planned and good/rejected quantities, duration, actual consumption and cost snapshots. Complete once atomically, add good stock and deduct actual material; reverse through explicit correction. | Later |
| SALE-01 | Local sales records: date, product, quantity, unit price, discount, optional reference/notes, historical cost snapshot; atomic stock deduction, return/reversal; revenue and estimated gross margin. No invoicing, VAT accounting or payment processing. | Later |
| LABEL-01 | QR encodes stable MakerHub product ID, not absolute paths; print/export labels with product name, ID, optional price; configurable dimensions, preview and PDF. Lookup by pasted/scanned ID. | Later |
| REPORT-01 | Dashboard with counts, low stock, recent activity; reports for stock, production, material use, revenue and estimated margins; date filters; CSV UTF-8 and XLSX export with units/currency, no formula injection. | Later |
| BACK-01 | Manual consistent backup and validated restore of database, managed assets and settings; external files excluded and clearly listed; restore preview and safety backup; no destructive overwrite without confirmation. | MVP |
| BACK-02 | Configurable automatic backups while app is running, retention and destination, last-success status and error reporting; no deletion outside owned backup directory. | Later |

## UX
Sidebar: Dashboard, Library, Collections, Production, Inventory, Materials, Machines, Sales, Reports, Settings. Hide unfinished modules or clearly mark unavailable; no fake controls. Library toolbar: search, filters, sort, add, import, grid/table toggle. Cards show cover, name, technology, stock and unit cost. Detail tabs: Overview, Files, Images, Stock, Costs, Production, Sales (as available). Keyboard navigation, accessible labels, visible focus, high-DPI support, resizable window, readable contrast. Light/Dark/System themes via shared design tokens. Confirm destructive actions, show progress for long jobs, allow cancellation where safe. User photos are local imports, not uploads to a server.

## Cost rules
Estimate = sum(material quantity × compatible unit price) + sum(machine hours × (hourly wear + kW × electricity price/kWh)) + labor + consumables + other costs. Divide batch total by good units (>0). Manual override is explicit and retains estimate; no double counting if machine rate includes energy. Unknown inputs flagged, not silently zeroed. Store money as fixed-point integer minor units or exact Decimal representation; document rounding. Historical job and sale costs are snapshots, not recalculated from current prices. Sales margin is estimated, not accounting profit; use documented cost basis (initial proposal: latest known unit cost at sale, not FIFO).

## Data and safety
Use transactions for related database writes, foreign keys, schema migrations and integrity checks. Store managed assets outside source repository in user-selected library. Stage imports, verify copy, commit metadata, clean failed staging safely; reconcile interrupted operations. No hard delete of products with history; explicit permanent purge only if safe, with confirmation. Never follow untrusted symlinks/reparse points outside managed root; validate paths, filenames, ZIP contents and image/mesh sizes; avoid automatic extraction/execution. External links remain read-only by default. Keep active SQLite on local disk, not a live synced network/cloud folder. Backup uses SQLite backup API or equivalent consistent snapshot and coordinated asset manifest with hashes. Restore to staging, validate, then switch safely. No telemetry or network access by default.

## Acceptance baseline
A clean Windows installation launches offline. User can create a product, import custom photo and two manufacturing files, restart and retain data, filter it, copy files to Desktop without modifying sources, record +5 and -2 stock, set cost and sale price, export/restore a manual backup and see identical records. Tests cover duplicate names, missing external links, copy conflicts, failed imports, negative stock, migrations, backup corruption and both themes. Later releases add feature-specific acceptance tests. No real user files in fixtures.

## Phase 0 clarifications for owner review

The baseline above remains intact. The owner approved the catalog, file, stock, cost and recovery rules in [D5–D8](DECISIONS.md). The recommendations for D9–D12 remain open. See [field definitions](SCHEMA.md), [recovery rules](STORAGE.md), [wireframes](UI.md) and [phase acceptance](ROADMAP.md).

### Finding the right product · approved D5 catalog behavior

Implement the product, search and photo rules below in Phase 2. QR, stock, jobs and automatic previews remain in their later phases.

- Give every product a permanent UUID and a library-local number shown as `MH-000001` with at least six digits. Assign on creation, never renumber on archive or edit, allow gaps and duplicate names. A printed QR carries the product UUID with a format prefix. Resolve only in the open library. Names and human numbers alone can collide between libraries or after a restore.
- Provide Draft, Active and Retired statuses. Archive is a separate reversible visibility flag. Exclude archives by default, retain their files, balances and report history, and allow historical corrections. Require restore before new production or sales. Defer permanent purge to a separately approved policy.
- Duplicate descriptive fields, source information, category, technologies, tags, collections and material names into a new draft. Clear favorite and omit photos, files, balances, costs, prices, recipes and transactions. Show the scope before saving.
- One optional category and any number of technologies, collections, tags and named materials. Create material names with the catalog so the material filter works before inventory profiles exist. Phase 4 adds In stock, Out of stock and Low stock filters based on total finished units. Product material labels describe intended use. Actual consumption comes from job records.
- Search display ID, UUID, name, description, author and assigned tag names. Normalize Unicode, fold case and treat punctuation, percent and underscore literally. Match all search terms, allow any selected value within a filter and require every active filter group. Sort ties by UUID. Persist view, sort and column widths per library. Start a new session with a clear search.
- Keep original image bytes. For the gallery start with single-frame JPEG, PNG and WebP, at most 50 MiB and 40 megapixels per image. Detect the format from content, respect orientation in thumbnails and report skipped items. Other formats can be attachments. Use a chosen photo, then the first remaining photo, then a supported mesh thumbnail, then a placeholder. Removing a photo hides it and preserves the managed original pending a separate cleanup policy.

### Files · approved D6

- Importing a folder takes one explicit snapshot of its file list. Preview skipped entries, retain relative subfolders for sets and treat archives as opaque. An external link follows the chosen file path only. Report missing, inaccessible and changed targets separately. Relinking requires confirmation if content differs. Snapshotting copies bytes into a new managed asset while preserving the link.
- The production set comprises the current version of each active production-ready asset, including production-ready links after a freshness check. Preview missing items before export. Show the actual destination, especially for redirected Desktop. Default to skip on conflicts. Allow explicit overwrite only for a verified, unchanged earlier export. Never replace a source, linked file, managed original or backup.
- Make the distinction between opening a copy and revealing an original explicit. Permit a user-initiated OS open of allowed documents or images via a working copy. Phase 3 allows TXT, PDF, JPEG, PNG and WebP working copies after format checks. For machine instructions, executables, shortcuts, scripts and uncertain types offer copy or reveal only. No shell command construction, link fetching or automatic execution.

### Backup · approved D8

- A successful backup covers all referenced managed history, library preferences and a portable theme. The local package is unencrypted. Restore uses a new directory and requires a verified safety copy when a library is active. Show which external contents are excluded and warn about sensitive paths in the database. Preview the restored counts, target, required space and compatibility before changing the active library. Keep the existing library available for rollback.

### Stock and costs · approved D7 · later sales rules proposed

- Start with a default location. Each finished-product movement is a nonzero signed whole quantity at one location. Enforce sufficient stock there. Show total across locations and flag low stock when total is at or below a configured threshold, including zero. Blank threshold disables the alert.
- One opening entry per product and location, before other movements. Use adjustments with reasons thereafter. A reversal posts the exact opposite once, remains linked to the original and must pass the same balance checks. Correct job and sale movements through the originating transaction. A manual movement marked Sale in MVP records stock only and creates no historical revenue.
- Configure the library currency and minor digits before entering prices. Default to CZK with two digits. Lock the choice after the first monetary entry, preserve currency on historical records and never silently convert. Use exact quantities, rates and duration. Round the total and the unrounded amount per good unit independently, half up to the nearest minor unit. Keep unknown values blank and show an explicit zero as zero.
- For MVP let the user enter batch material quantities and rates, machine times and rates, electricity inputs and extras directly. Mark unused categories explicitly as zero or empty lists. Missing required inputs make an estimate incomplete and list the gaps. A manual override stays separate and reversible. A positive-yield job can replace the selected estimate only by explicit choice. Adding a production profile later must preserve past inputs.
- A completed run with only rejects records actual consumption and batch cost. Unit cost is unavailable and finished stock is unchanged. For sales propose the currently selected unit cost at posting, recording the source. Warn when unknown and mark margin unavailable. A later price edit never changes past sales. Use sale and return business dates for reports. Show revenue less returns, and identify any lines with missing costs.
- Store a discount as a fixed amount per sale line. Returns restore at most the unreturned quantity to the original location. Refund the difference between rounded cumulative entitlements before and after the return, so all returns exactly reverse the line. Never generate a second financial entry for a manual ledger correction.

### Worked acceptance examples

| Case | Expected result |
|---|---|
| A opens with 5 and uses 2. B has none. | A and total show 3. Taking 1 from B or 4 from A fails without a write. Reversing the use restores 5 once. |
| 150 g at 400 CZK/kg, 90 minutes at 12 CZK/h wear plus 200 W at 5 CZK/kWh, 30 labor, 5 consumables, 0 other, 4 good | Material 60.00 plus machine 19.50 plus extras 35.00 gives 114.50 CZK. Unit estimate 28.625 rounds to 28.63. A manual 26.00 leaves the 28.63 estimate available. |
| Missing electricity price | Separate energy billing makes the estimate incomplete. An explicitly all-inclusive hourly rate needs no second energy charge. |
| Three units at 100.00 CZK, line discount 1.00, unit cost 26.00 | Revenue 299.00, cost 78.00 and estimated margin 221.00. Three single-unit refunds are 99.67, 99.66 and 99.67. A fourth fails. |

### Operating limits to validate

Keep the active library and automatic jobs offline. External file reads and exports occur only for chosen local paths. Never probe an unavailable network path on launch. Confirm the user's expected library size and largest jobs before setting release limits. For planning, measure a temporary fixture of 10,000 products and 50,000 file revisions on a documented Windows reference machine. Target the first 100 filtered rows within 500 ms at the 95th percentile over 30 warmed queries and no UI stall over 200 ms during a large copy. These are proposed budgets. The [progress log](../PROGRESS.md) records synthetic catalog and backup measurements. The combined 50,000-revision and UI-stall budgets remain to be measured.
