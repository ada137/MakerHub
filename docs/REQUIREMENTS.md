# MakerHub — Product specification
The owner approved [D1-D12](DECISIONS.md) and requested [public source](DECISIONS.md#public-source-license). All UI and project documentation in English.

The [Beta 1 decision](DECISIONS.md#beta-1-preparation) adds local release preparation only. Require a distinct Windows candidate and checksum, packaged workflow and privacy checks, matching source and notices, and a separate distribution decision.

Evaluate [per-user setup](SETUP.md) on Windows 11 x64 without administrator rights or preinstalled Python. Require an explicit prompt, checked downloads, offline use after setup, an optional shortcut and preservation of existing installations and libraries.

## Product and scope
Local-first, offline, single-user Windows desktop application for digital manufacturing assets and physical inventory. Support 3D printing, laser engraving, laser cutting, CNC and user-defined technologies; a product may use several technologies. No accounts, mandatory cloud, machine control, scraping or marketplace integration. MVP includes catalog, file management, basic stock, costs and manual backup. Later milestones deliver all advanced features below.

## Functional requirements
| ID | Requirement | Release |
|---|---|---|
| LIB-01 | Create, edit, duplicate metadata, archive and restore products; stable human-readable ID and internal UUID; name required; description, category, collections, tags, technologies, status, favorite, source URL, author, license, notes and timestamps. | MVP |
| LIB-02 | Responsive image-card grid and sortable table, combined search and filters (technology, category, collection, tag, status, material, stock, favorite); clear filters, empty states and persistent view preferences. | MVP |
| LIB-03 | Import user photos via picker or drag/drop, multiple images, choose cover, reorder, remove; preserve original and generate cached thumbnails; manual cover takes precedence over automatic preview. | MVP |
| FILE-01 | Attach arbitrary file types and folders; recognize STL, OBJ, 3MF, STEP, SVG, DXF, AI, CDR, LightBurn, CHITUBOX, CTB, G-code, NC, PDF, ZIP and images without requiring preview support. Roles: source, production-ready, documentation, other. | MVP |
| FILE-02 | Managed copies or explicit external links; relative managed paths, absolute external paths, missing-link detection and relink; never modify original sources. | MVP |
| FILE-03 | Copy selected files or current production-ready set to Windows known Desktop folder or configurable destination; default product-named subfolder for sets; conflict dialog skip/rename/explicit overwrite, no silent overwrite; report partial failures. Open with OS association, reveal in Explorer. Never execute machine instructions. | MVP |
| FILE-04 | Immutable managed revisions, revision note/date/hash, current revision selection, rollback by selecting earlier revision; linked files are not versioned unless explicitly snapshotted. SHA-256 duplicate warning, not automatic deletion. | MVP |
| INV-01 | Integer finished-product stock, location, optional reorder threshold; stock movements for opening balance, production, use, gift, damage, adjustment, sale and return. Audit trail; no negative stock by default; reverse mistakes via compensating movement. | MVP |
| COST-01 | Manual unit cost or calculated estimate; optional sale price; distinguish unknown from zero. Currency configurable (default CZK); no implicit FX conversion. | MVP |
| VIEW-01 | Generate cached STL/OBJ thumbnails and use embedded static 3MF package or plate images. Unsupported or corrupt files get placeholders. Support read-only rotate, pan, zoom, reset and fit for STL/OBJ. | 5 |
| IMPORT-01 | Create one product per file, one per folder or one per immediate subfolder, or attach to an existing product. Preserve relative paths. | 5.5 |
| IMPORT-02 | Review proposed products, clean names, merge selections, apply shared metadata and edit file roles and photo suggestions. | 5.5 |
| IMPORT-03 | Review duplicate content, name collisions, disk requirements and errors. Support cancellation, independent product outcomes and safe retries. | 5.5 |
| IMPORT-04 | Offer offline drag and drop and file or folder pickers through a keyboard-accessible Library import wizard. | 5.5 |
| VIEW-02 | Add bounded offline SVG thumbnails with a placeholder on unsafe, unsupported or failed rendering. | 5.5 |
| MAT-01 | Materials: name, type, unit (g, kg, mm², m², mL, L and whole pieces), supplier, price per unit, stock, reorder threshold, location; compatible unit conversions only; movement history. | 6 |
| MACH-01 | Machine profiles: name, technology, model, nominal power, hourly wear rate, notes, active/archive. No machine connection. | 6 |
| PROD-01 | Editable jobs with optional versioned recipes, cumulative accepted and rejected quantities, immediate accepted stock, completion with actual consumption, historical cost corrections and net reversal. | 6 + Production Refresh |
| SALE-01 | Local sales records: date, product, quantity, unit price, discount, optional reference/notes, historical cost snapshot; atomic stock deduction, return/reversal; revenue and estimated gross margin. No invoicing, VAT accounting or payment processing. | 7 |
| LABEL-01 | QR encodes stable MakerHub product ID, not absolute paths; print/export labels with product name, ID, optional price; configurable dimensions, preview and PDF. Lookup by pasted/scanned ID. | 7 |
| REPORT-01 | Dashboard with counts, low stock, recent activity; reports for stock, production, material use, revenue and estimated margins; date filters; CSV UTF-8 and XLSX export with units/currency, no formula injection. | 8 |
| BACK-01 | Manual consistent backup and validated restore of database, managed assets and settings; external files excluded and clearly listed; restore preview and safety backup; no destructive overwrite without confirmation. | MVP |
| BACK-02 | Configurable automatic backups while app is running, retention and destination, last-success status and error reporting; no deletion outside owned backup directory. | 9 |

## Bulk import

The [Phase 5.5 wizard](UI.md#bulk-import-wizard) starts from Library. The user decides which files belong together. Keep the existing Files actions available for an individual product.

| Mode | Proposed result |
|---|---|
| Individual files | Each selected file proposes a new product named from its filename. |
| One folder | The folder name proposes one product. Include its files and nested subfolders. |
| Immediate subfolders | Propose one product per direct child folder and keep deeper levels together. List root files and empty or unreadable folders separately for review. Never silently discard them. |
| Existing product | Choose an eligible product by name and ID. Attach the selection while retaining existing metadata, cover and revisions. |

**Names and metadata.** Default cleanup removes the final file extension, replaces underscores and plus signs with spaces and strips leading list numbers such as `01_`. Offer optional CamelCase splitting and capitalization. Preserve Czech characters, dimensions, versions, original paths and filenames. Show original and proposed values together. Allow direct edits, grouping proposed rows into one product and excluding rows from this run. Apply technology, category, collections, tags, materials, author, source URL, license, status and storage mode to selected proposals. Use existing catalog validation. Default to managed copies and draft products, with explicit read-only links available.

**Editable suggestions.** Suggest Source for STL, OBJ, 3MF, STEP, CHITUBOX, LightBurn, SVG, AI, CDR and DXF. Suggest Production-ready for CTB, G-code and NC, Documentation for PDF and text, and Other for unknown formats. Offer JPEG, PNG and WebP files as gallery candidates with explicit confirmation. Preserve the attachment set and disclose any extra managed image copy. Keep chosen photos first and preserve D9 priority for existing formats. Offer SVG after STL/OBJ when no higher-priority cover is available. A role never authorizes execution.

**Category and technology suggestions.** Use extensions and nearby folder and filename words as clues. Suggest 3D print · FDM for typical 3MF projects, 3D print · SLA for CHITUBOX, CTB and resin projects, and 3D printing for ambiguous meshes. Retain the broader 3D printing technology for both processes. Suggest Laser for SVG, DXF, AI, CDR and LightBurn with cutting or engraving as the technology. NC suggests CNC. When several processes apply, leave the single category open and show the relevant technologies. The user can correct the suggestions in Properties. An import into an existing product keeps its metadata.

**Conflicts and recovery.** Compare SHA-256 within the selection and against the library. For identical content offer Skip, Import anyway or Attach to existing product. For matching product names allow renaming or keeping separate products with distinct IDs. Distinct content with the same filename in different folders must remain distinguishable. Show all unresolved conflicts before writing. Never silently replace, rename or delete sources. A repeated selection must identify existing matches. Keep completed products, reconcile interrupted work and make failed or unstarted proposals easy to retry.

Advanced product variants are [D13](DECISIONS.md), outside this phase. Folder grouping does not assign inventory, prices or a parent/child relationship.

## Production

[Approved D10](DECISIONS.md) applies to both [the product and the workshop queue](UI.md#production). See [the resin example](../README.md#review-production) for expected balances and prices.

- **MAT-01** · Attach a profile to an existing material name or create a new one. Record openings, receipts, usage and explained adjustments by location. Alert on total stock at or below an optional threshold. Changing the default location moves no stock. Convert only within g/kg, mm²/m² or mL/L. Keep pieces whole. Never infer resin density. Changing a profile unit preserves balances, prices and thresholds exactly or requests a new price.
- **MACH-01** · Store the technology, model, nominal power, hourly rate, inclusion of electricity and notes. Archived machines remain in history. Restore a machine or choose an active one for new work. Settings are text for reference only.
- **PROD-01** · Follow the [Production Refresh](PRODUCTION-PLAN.md) in both the queue and product tab. Plan a positive whole quantity for a catalog product. A saved recipe, private steps, notes and costs are optional by default. Scale per-piece quantities and keep batch times fixed. Default recipe edits to the selected job and confirm each additional eligible plan. Preserve versions and managed file pins.
- Start explicitly or by saving positive accepted output. Progress is the integer percentage of accepted pieces against the original or explicitly edited target, capped at 100. Show actual counts above target. Saving totals posts only the accepted difference at the job location. Review reductions with a reason and reject any shortage. Keep sales independent. Cancel and restore without stock changes. Confirm permanent removal only for unposted, unfinished jobs. Archive posted unfinished jobs reversibly.
- Complete or record directly after reviewing actual quantities and inputs. Require explicit nonnegative counts, at least one processed piece and a reason when accepted differs from planned. Preserve the target when finishing early. Post only remaining output and deduct grouped actual material once. Reverse the net job once with a reason at its original locations.
- Honor all six per-library settings in the plan. Suspend estimate requirements and production pricing when tracking is off. Keep calculated inputs, manual totals, missing prices and explicit zero distinct. Retain dated cost revisions. Only explicit adoption may change a product estimate. Existing sales remain unchanged.

## Sales and labels

- **SALE-01** · Save an entire basket at one business date with optional reference and note. Each line contains a product, active location, whole positive quantity, price and one fixed line discount. A blank product sale price requires entry. Zero is valid. Review the effective manual, estimated or unknown unit cost with its source. Preserve the name, price, cost and discount when the product changes. Revenue is quantity times price less discount. Estimated gross margin is revenue less the corresponding cost.
- Group stock requirements across repeated lines and reject shortages. The sale and every debit commit together once. Only a linked return restores sold pieces. Return some lines or reverse all remaining pieces to the original locations. Retain the original cost basis and the return's own date. Treat fully returned lines as zero in the remaining totals. A missing cost on an outstanding line leaves the estimated margin unknown. A stock-only movement records no money.
- **LABEL-01** · Encode `makerhub:v1:product:<uuid32>` without a file path or command. Lookup uses only the active library. Use a keyboard scanner or paste an identifier. Print or export one label per page with the full name, display ID and QR. Show the saved sale price only if requested. Preview the actual PDF and let the operator check physical dimensions before printing. No overwriting exports.
- The [review walkthrough](../README.md#review-sales-and-labels) gives a worked example. Invoices, tax calculations, payment processing and reports are outside Phase 7.

## Dashboard and reports

- **REPORT-01** · In the active library, count unarchived products, all finished pieces on hand, planned jobs, jobs in progress and low stock alerts. Alert once per unarchived product or tracked material at or below its configured threshold across locations. Show the 12 most recent postings in entry order, including their business date and first item.
- Show product and material balances by location, including archived items with their status. List the default location at zero when all balances are empty. Movement reports cover all signed stock changes. The use report counts job consumption and manual use, offset by their corrections. Production reports count signed accepted changes on each posting date. Count jobs, rejects, time and the latest batch cost once at completion, including all-reject batches, and subtract their reversals.
- Offer individual entries and daily totals for a selected inclusive range of business dates. Use each sale, return and correction on its own date. Separate units and keep the library currency and precision. No implied conversion between weight, volume, area and count. Revenue includes discounts and exact refunds. Calculate estimated margin from saved cost. Offset unknowns only when the corresponding quantity on the original line or job nets to zero within the group.
- Export the displayed rows to a new local UTF-8 CSV or XLSX file. Keep unknowns explicit, money and quantities signed and text inert, including formula-like input after whitespace. Preserve significant digits and flag incompatible Excel limits. See the [walkthrough](../README.md#review-reports).

## Automatic backups

- **BACK-02** · Start off for every library. In Settings, show the owner the chosen local folder, daily local time and number of verified automatic backups to retain before enabling. Suggest 18:00 and seven copies. Only run with that library open. Catch up once after missed days, startup or resume. Avoid duplicate runs on clock changes.
- Use the existing verified full backup and restore workflow. Record the last attempt and last verified success independently. Show failures and offer a retry. A failure must preserve previous backups. Only after a verified success may retention remove unchanged automatic packages proven to belong to that setup. Never remove other files. Disabling or changing the destination leaves existing packages intact.
- Keep scheduling and ownership data outside portable backups. A new copy or restored library starts with scheduling disabled even if its UUID matches. See [D11](DECISIONS.md#d11--automatic-backups).

## UX
Sidebar: Dashboard, Library, Collections, Production, Inventory, Materials, Machines, Sales, Reports, Settings. Hide unfinished modules or clearly mark unavailable; no fake controls. Library toolbar: search, filters, sort, add, import, grid/table toggle. Cards show cover, name, technology, stock and unit cost. Detail tabs: Overview, Files, Images, Stock, Costs, Production, Sales (as available). Keyboard navigation, accessible labels, visible focus, high-DPI support, resizable window, readable contrast. Light/Dark/System themes via shared design tokens. Confirm destructive actions, show progress for long jobs, allow cancellation where safe. User photos are local imports, not uploads to a server.

## Cost rules
Estimate = sum(material quantity × compatible unit price) + sum(machine hours × (hourly wear + kW × electricity price/kWh)) + labor + consumables + other costs. Divide batch total by good units (>0). Manual override is explicit and retains estimate; no double counting if machine rate includes energy. Unknown inputs flagged, not silently zeroed. Store money as fixed-point integer minor units or exact Decimal representation; document rounding. Historical job and sale costs are snapshots, not recalculated from current prices. Sales margin is estimated, not accounting profit; use documented cost basis (initial proposal: latest known unit cost at sale, not FIFO).

## Data and safety
Use transactions for related database writes, foreign keys, schema migrations and integrity checks. Store managed assets outside source repository in user-selected library. Stage imports, verify copy, commit metadata, clean failed staging safely; reconcile interrupted operations. No hard delete of products with history; explicit permanent purge only if safe, with confirmation. Never follow untrusted symlinks/reparse points outside managed root; validate paths, filenames, ZIP contents and image/mesh sizes; avoid automatic extraction/execution. External links remain read-only by default. Keep active SQLite on local disk, not a live synced network/cloud folder. Backup uses SQLite backup API or equivalent consistent snapshot and coordinated asset manifest with hashes. Restore to staging, validate, then switch safely. No telemetry or network access by default.

## Acceptance baseline
A clean Windows installation launches offline. User can create a product, import custom photo and two manufacturing files, restart and retain data, filter it, copy files to Desktop without modifying sources, record +5 and -2 stock, set cost and sale price, export/restore a manual backup and see identical records. Tests cover duplicate names, missing external links, copy conflicts, failed imports, negative stock, migrations, backup corruption and both themes. Later releases add feature-specific acceptance tests. No real user files in fixtures.

## Phase 0 clarifications for owner review

The baseline above remains intact. The owner approved the catalog, file, stock, cost and recovery rules in [D5–D8](DECISIONS.md). [D9](VIEWER.md) approves the Phase 5 viewer and static 3MF previews. D10 approves production including mL and L for resin. D11 approves automatic backups while MakerHub is running. [D12](DECISIONS.md#d12--windows-release) approves a private, unsigned Windows 11 x64 ZIP. Apply the [public source license](DECISIONS.md#public-source-license) to MakerHub and preserve third-party terms. Include offline instructions and third-party notices. Require a separate release review before sharing. D13 remains open. See [field definitions](SCHEMA.md), [recovery rules](STORAGE.md), [wireframes](UI.md) and [phase acceptance](ROADMAP.md).

### Finding the right product · approved D5 catalog behavior

Implement the product, search and photo rules below in Phase 2. QR, stock, jobs and automatic previews remain in their later phases.

- Give every product a permanent UUID and a library-local number shown as `MH-000001` with at least six digits. Assign on creation, never renumber on archive or edit, allow gaps and duplicate names. A printed QR carries the product UUID with a format prefix. Resolve only in the open library. Names and human numbers alone can collide between libraries or after a restore.
- Provide Draft, Active and Retired statuses. Archive is a separate reversible visibility flag. Exclude archives by default, retain their files, balances and report history, and allow historical corrections. Require restore before new production or sales. Defer permanent purge to a separately approved policy.
- Duplicate descriptive fields, source information, category, technologies, tags, collections and material names into a new draft. Clear favorite and omit photos, files, balances, costs, prices, recipes and transactions. Show the scope before saving.
- One optional category and any number of technologies, collections, tags and named materials. Create material names with the catalog so the material filter works before inventory profiles exist. Phase 4 adds In stock, Out of stock and Low stock filters based on total finished units. Product material labels describe intended use. Actual consumption comes from job records.
- Search display ID, UUID, name, description, author and assigned tag names. Normalize Unicode, fold case and treat punctuation, percent and underscore literally. Match all search terms, allow any selected value within a filter and require every active filter group. Sort ties by UUID. Persist view, sort and column widths per library. Start a new session with a clear search.
- Keep original image bytes. For the gallery start with single-frame JPEG, PNG and WebP, at most 50 MiB and 40 megapixels per image. Detect the format from content, respect orientation in thumbnails and report skipped items. Other formats can be attachments. Use a chosen photo, then the first remaining photo, then an embedded 3MF image (designated thumbnail, then first available plate), then a rendered STL/OBJ thumbnail, then static SVG, then a placeholder. Removing a photo hides it and preserves the managed original pending a separate cleanup policy.

### Files · approved D6

- Importing a folder takes one explicit snapshot of its file list. Preview skipped entries, retain relative subfolders for sets and treat archives as opaque. An external link follows the chosen file path only. Report missing, inaccessible and changed targets separately. Relinking requires confirmation if content differs. Snapshotting copies bytes into a new managed asset while preserving the link.
- The production set comprises the current version of each active production-ready asset, including production-ready links after a freshness check. Preview missing items before export. Show the actual destination, especially for redirected Desktop. Default to skip on conflicts. Allow explicit overwrite only for a verified, unchanged earlier export. Never replace a source, linked file, managed original or backup.
- Make the distinction between opening a copy and revealing an original explicit. Permit a user-initiated OS open of allowed documents or images via a working copy. Phase 3 allows TXT, PDF, JPEG, PNG and WebP working copies after format checks. For machine instructions, executables, shortcuts, scripts and uncertain types offer copy or reveal only. No shell command construction, link fetching or automatic execution.

### Backup · approved D8

- A successful backup covers all referenced managed history, library preferences and a portable theme. The local package is unencrypted. Restore uses a new directory and requires a verified safety copy when a library is active. Show which external contents are excluded and warn about sensitive paths in the database. Preview the restored counts, target, required space and compatibility before changing the active library. Keep the existing library available for rollback.

### Stock and costs · approved D7 and D10

- Start with a default location. Each finished-product movement is a nonzero signed whole quantity at one location. Enforce sufficient stock there. Show total across locations and flag low stock when total is at or below a configured threshold, including zero. Blank threshold disables the alert.
- One opening entry per product and location, before other movements. Use adjustments with reasons thereafter. A reversal posts the exact opposite once, remains linked to the original and must pass the same balance checks. Correct job and sale movements through the originating transaction. A manual movement marked Sale in MVP records stock only and creates no historical revenue.
- Configure the library currency and minor digits before entering prices. Default to CZK with two digits. Lock the choice after the first monetary entry, preserve currency on historical records and never silently convert. Use exact quantities, rates and duration. Round the total and the unrounded amount per good unit independently, half up to the nearest minor unit. Keep unknown values blank and show an explicit zero as zero.
- For MVP let the user enter batch material quantities and rates, machine times and rates, electricity inputs and extras directly. Mark unused categories explicitly as zero or empty lists. Missing required inputs make an estimate incomplete and list the gaps. A manual override stays separate and reversible. A positive-yield job can replace the selected estimate only by explicit choice. Adding a production profile later must preserve past inputs.
- A completed run with only rejects records actual consumption and batch cost. Unit cost is unavailable and finished stock is unchanged. For sales snapshot the currently selected unit cost at posting and record the source. Warn when unknown and mark margin unavailable. A later price edit never changes past sales. Use sale and return business dates for reports. Show revenue less returns, and identify any lines with missing costs.
- Store a discount as a fixed amount per sale line. Returns restore at most the unreturned quantity to the original location. Refund the difference between rounded cumulative entitlements before and after the return, so all returns exactly reverse the line. Never generate a second financial entry for a manual ledger correction.

### Worked acceptance examples

| Case | Expected result |
|---|---|
| A opens with 5 and uses 2. B has none. | A and total show 3. Taking 1 from B or 4 from A fails without a write. Reversing the use restores 5 once. |
| 150 g at 400 CZK/kg, 90 minutes at 12 CZK/h wear plus 200 W at 5 CZK/kWh, 30 labor, 5 consumables, 0 other, 4 good | Material 60.00 plus machine 19.50 plus extras 35.00 gives 114.50 CZK. Unit estimate 28.625 rounds to 28.63. A manual 26.00 leaves the 28.63 estimate available. |
| Missing electricity price | Separate energy billing makes the estimate incomplete. An explicitly all-inclusive hourly rate needs no second energy charge. |
| Three units at 100.00 CZK, line discount 1.00, unit cost 26.00 | Revenue 299.00, cost 78.00 and estimated margin 221.00. Three single-unit refunds are 99.67, 99.66 and 99.67. A fourth fails. |

### Operating limits to validate

Keep the active library and automatic jobs offline. External file reads and exports occur only for chosen local paths. Never probe an unavailable network path on launch. Confirm the user's expected library size and largest jobs before setting release limits. For planning, measure a temporary fixture of 10,000 products and 50,000 file revisions on a documented Windows reference machine. Target the first 100 filtered rows within 500 ms at the 95th percentile over 30 warmed queries and no UI stall over 200 ms during a large copy. These are proposed budgets. The [progress log](../PROGRESS.md) records synthetic catalog and backup measurements. Both targets were met on the [Phase 10 development PC](RELEASE.md#verification-evidence) using revision metadata and a separate 256 MiB copy. Confirm on target hardware.
