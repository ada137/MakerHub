# Relational design for review

The [base migration](../src/makerhub/storage/migrations/versions/0001_library.py) implements the two Phase 1 tables through Alembic. The [catalog migration](../src/makerhub/storage/migrations/versions/0002_catalog.py) implements the Phase 2 tables, indexes and identity triggers. The [file migration](../src/makerhub/storage/migrations/versions/0003_files.py) adds the three Phase 3 tables and their guards. The [MVP migration](../src/makerhub/storage/migrations/versions/0004_mvp.py) adds stock, costing and two sort choices. The [production migration](../src/makerhub/storage/migrations/versions/0005_production.py) adds material stock, machine profiles, recipes, job postings and volume units. The [sales migration](../src/makerhub/storage/migrations/versions/0006_sales.py) adds sales, returns and label presets. Phases 8 and 9 use that schema unchanged. The [Production Refresh migration](../src/makerhub/storage/migrations/versions/0007_job_progress.py) is the new head. Create only the tables for the approved phase. [Decisions D2 and D5–D11](DECISIONS.md) govern the model. The [examples](REQUIREMENTS.md) are transaction-level acceptance cases.

## Reading the field lists

- Application tables use SQLite STRICT. Each list implicitly starts with `id U` as primary key unless a PK is shown. Fields are required unless suffixed `?`. Prefixes such as `price` have no implicit default. A reference such as `product_id → product` inherits the referenced primary key type. A reference with `?` is nullable.
- `U` is TEXT containing 32 lowercase hexadecimal digits representing a UUID, generated as v4 for new entities. `H` is BLOB exactly 32 bytes for SHA-256. `T` is TEXT, `N` is trimmed nonblank TEXT of 1–200 characters, `K` is its matching key, computed by Unicode NFKC, trim and casefold. Reject NULs. Preserve original display text. Pin normalization behavior across upgrades and check for collisions before reindexing.
- `I` is signed 64-bit INTEGER, `Z` is nonnegative INTEGER, `P` is positive INTEGER, `B` is INTEGER restricted to 0 or 1. `At` is nonnegative INTEGER microseconds since the UTC epoch. `Day` is ISO local business date TEXT in YYYY-MM-DD format, calendar-validated at entry and preserved across time zone changes. Show timestamps in local time. `{a,b}` means a TEXT check with those exact values.
- `Money` is nonnegative INTEGER minor units. `Rate` is nonnegative INTEGER millionths of a major currency unit per quoted unit. `Qty` is **positive** INTEGER millionths of a base unit. Signed movements use `I` with a nonzero check. Validate integer bounds before writes and sums. Avoid floating point throughout the costing path.
- `UNIQUE` and PK constraints supply indexes. Index each referencing tuple unless already a leading index prefix. Default FK actions are RESTRICT for update and delete. Only disposable membership edges explicitly marked below cascade on parent deletion. Archive referenced entities. No hard-delete feature in scope. Use named CHECKs for ranges, lengths, enum values, paired nulls and local conditions. Default new flags to 0 unless stated. All other values must be supplied or explicitly absent.
- Use the database for structural constraints. Services validate canonical paths and keys, dates, conversions, ownership across multiple joins, lifecycle transitions, completeness and aggregate balances. Recheck these in the writer transaction. Add negative tests that bypass the UI and run integrity checks after migrations and restores.

## Phase 1 · Identity only

| Relation | Fields | Constraints |
|---|---|---|
| `library` | `singleton I, library_id U, created_at At` | PK singleton, check singleton = 1, UNIQUE library_id. Insert once during creation. Opening requires exactly one row and a matching marker. |
| `alembic_version` | `version_num VARCHAR(32)` | Alembic-owned ordinary table, PK version_num. Require exactly one known head after migration. No parallel branches. |

Do not add product, stock, backup or generic key-value tables to the foundation. The marker identifies the storage layout. Alembic identifies the schema. Machine-local settings have a separate format version. See [opening and upgrade rules](STORAGE.md).

## Phase 2 · Catalog and images

| Relation | Fields beyond implicit ID | Constraints and access paths |
|---|---|---|
| `category`, `technology`, `collection`, `tag`, `material` | Each has `name N, name_key K, archived_at At?` | UNIQUE name_key per table including archived entries. Restore a name to reuse it. Seed the four baseline technologies. Material holds just identity until Phase 6. |
| `product` | `number P, name N, name_key K, description T?, category_id → category?, status {draft,active,retired}, favorite B, source_url T?, author T?, license T?, notes T?, created_at At, updated_at At, archived_at At?` | UNIQUE number. Allow duplicate names. Immutable number and ID. Check updated_at ≥ created_at. Index (archived_at, name_key, id), (status, favorite, id) and (updated_at, id). |
| `product_technology`, `product_collection`, `product_tag`, `product_material` | `product_id → product` and the corresponding `technology_id`, `collection_id`, `tag_id` or `material_id` referencing its namesake | PK (product_id, related_id) using the actual named column. Index the reverse pair. Only these product edges can cascade on product deletion. Restrict lookup deletion. |
| `catalog_view` | `singleton I, mode {grid,table}, sort_key {number,name,updated_at,status,stock,cost}, descending B, column_widths T` | PK singleton = 1. A versioned JSON object of known column keys and positive integer widths. Ignore invalid preferences. The Phase 4 migration copies the existing view settings and adds sorting by stock and effective unit cost. |
| `file_commit` | `kind {image,asset}, item_count P, committed_at At` | ID equals the import operation UUID. Insert once in the same commit as the items. Index committed_at. |
| `product_image` | `product_id → product, commit_id → file_commit, original_name T, relative_path T, bytes P, sha256 H, position Z, is_cover B, created_at At, removed_at At?` | UNIQUE relative_path. Partial unique (product_id, position) for live rows and partial unique product_id where is_cover = 1. Removed rows must have is_cover = 0. Index sha256. |

Allocate the next product number inside the serialized write using the largest retained number plus one, starting at 1. Format it as [specified](REQUIREMENTS.md). The UUID remains authoritative across backup forks. The catalog uses SQLite `instr` with bound terms, stored matching keys for names and tags, and the same normalization on descriptions and authors during queries. Search accepts the compact or hyphenated UUID and the formatted display number. Keyset paging uses the selected sort field with ascending UUID as a tie-breaker in both directions. The [catalog benchmark](../tests/benchmark_catalog.py) measures this approach before introducing a persistent search index.

Original photos are the only gallery rows. Reorder within a transaction using disjoint temporary positions to avoid unique collisions. Clear the old cover before selecting its replacement. Automatic previews are derived cache entries. Keep committed paths immutable even when a gallery item is removed.

## Phase 3 · Files and current revisions

Migration `0003_files` reuses `file_commit` with kind `asset`. The library can upgrade from either earlier revision after confirmation and a verified database snapshot. File operations update the owning product in the same transaction. An archived file retains its history and is excluded from copies.

| Relation | Fields beyond implicit ID | Constraints and access paths |
|---|---|---|
| `asset` | `product_id → product, commit_id → file_commit, role {source,production_ready,documentation,other}, mode {managed,link}, group_path T?, external_path T?, observed_bytes Z?, observed_sha256 H?, observed_at At?, snapshot_of → asset?, created_at At, archived_at At?` | Index (product_id, archived_at, role) and observed_sha256. Check the mode rules below. The group path is only a validated relative export subfolder. |
| `asset_revision` | `asset_id → asset, commit_id → file_commit, revision_no P, original_name T, relative_path T, bytes Z, sha256 H, note T?, created_at At` | UNIQUE (asset_id, revision_no), UNIQUE (asset_id, id), UNIQUE relative_path. Index sha256 for warnings. Immutable payload and metadata. |
| `asset_current` | `asset_id → asset, revision_id U` | PK asset_id. Composite FK (asset_id, revision_id) → asset_revision(asset_id, id). No cyclic FK between a new asset and its first revision. |

- A link requires an absolute external path and all three observed values. Its snapshot_of is null. A managed row requires all four external fields null. Only a managed row can refer to an original link via snapshot_of, and it must belong to the same product. Check path shape, existence and identity in the storage layer.
- Reject revisions of links and edits to asset ownership or mode. Enforce with insert/update guards. A managed creation transaction inserts asset, first revision and current pointer together. Validate **exactly one** current pointer per managed asset and none per link before commit and during recovery. The composite FK prevents selection across assets. Rolling back changes the pointer alone. The next revision number is max plus one irrespective of selection.
- An import operation can own several files. The first managed revision shares its asset's commit ID. Later revisions get a new operation. Count each imported file once. Reconciliation checks the operation against its expected items. Hashes are indexed, never unique.

## Phase 4 · Inventory, estimates and backup

The Phase 4 revision is `0004_mvp`. Upgrade copies require explicit approval. The seeded Default location always remains active. A manual movement and its posting are one operation. The UI accepts a positive quantity and uses the reason or the adjustment direction to select its sign. The ledger also accepts a compensating movement for an archived product. New stock, preference and cost edits require an active product.

| Relation | Fields beyond implicit ID | Constraints and access paths |
|---|---|---|
| `location` | `name N, name_key K, archived_at At?` | UNIQUE name_key. Seed one Default location. Reject archive with a nonzero balance. |
| `product_stock` | `product_id → product, default_location_id → location, reorder_threshold Z?` | PK product_id. One optional preference row per product. No cached quantity. |
| `posting` | `kind {manual,correction}, business_day Day, posted_at At, reference T?, note T?, reverses → posting?` | ID is a client-generated operation key retained across retries. UNIQUE reverses. A correction requires a distinct original. Other kinds require null. Index (business_day, id). Extend kinds in 6 and 7. |
| `stock_movement` | `posting_id → posting, line_no P, product_id → product, location_id → location, delta I, reason {opening,production,use,gift,damage,adjustment,sale,return,reversal}, reversal_of → stock_movement?` | UNIQUE (posting_id, line_no), UNIQUE reversal_of. Partial unique (product_id, location_id) for opening. Index (product_id, location_id, posting_id). Nonzero and sign checks below. |
| `library_currency` | `singleton I, code T, minor_digits Z, locked_at At?` | PK singleton = 1. The user specifies three uppercase letters and a scale of 0–4. The app checks syntax and precision without fetching exchange rates. Default CZK and 2. |
| `unit` | `code T, dimension {mass,area,count}, base_factor P` | PK code. Fixed conversions to base units. Seed g = 1, kg = 1000, mm² = 1, m² = 1000000, piece = 1 in the appropriate dimensions. |
| `cost_sheet` | `product_id → product, currency T, good_units Z, labor Money?, consumables Money?, other Money?, batch_total Money?, unit_cost Money?, created_at At` | UNIQUE (product_id, id). Zero output requires null unit_cost. Store an immutable set of inputs with their calculated result. The product estimate requires positive output. |
| `cost_material` | `sheet_id → cost_sheet, line_no P, label N, quantity Qty, price_unit → unit, price_rate Rate?` | PK (sheet_id, line_no). Quantity in the quoted unit's dimension, converted to base units. |
| `cost_machine` | `sheet_id → cost_sheet, line_no P, label N, duration_s P, hourly Rate?, includes_energy B, power_w Z?, kwh_rate Rate?` | PK (sheet_id, line_no). All-inclusive rate requires null energy inputs. |
| `product_cost` | `product_id → product, mode {manual,estimate}, manual Money?, sale_price Money?, sheet_id U?, updated_at At` | PK product_id. Composite FK (product_id, sheet_id) → cost_sheet(product_id, id). Mode estimate requires a sheet. Missing row or null selected amount gives unknown cost. Retain the inactive value. |

**Posting rules.** Opening, production and return are positive. Use, gift, damage and sale are negative. Adjustments need a reason in the posting note. Only a reversal has reversal_of and it cannot reference itself. Enforce immutable posted rows with update/delete guards. The service validates exact opposite amount, product, location, original posting and one correction per original. Disallow corrections of corrections. A manual posting owns one movement. Verify that opening is first for that product and location. Order postings by posted_at then ID for display. Business dates filter reports, with no backdated rewriting of the entry sequence.

Under the reserved writer transaction, load affected balances, sum deltas by location and reject any resulting negative balance or overflow. Insert posting, business record and all movements once, or roll back together. On retry compare all requested effects with the persisted operation and return the original result only if they match. Reject reused keys with changed inputs. Empty sums give zero. Product thresholds apply to the sum across locations.

**Cost rules.** Lock currency on the first monetary input, including a zero. Validate every stored currency against the lock. Use exact decimal or integer ratios through the entire computation. For each material, multiply base quantity by the quoted rate and divide by both millionth scales and the unit factor. For each machine, multiply seconds divided by 3600 by the hourly rate plus any separate energy charge per hour (watts divided by 1000 times the kWh rate). Convert all rates and extras to a common scale. Sum first, round the batch and the unrounded total divided by good units independently, half up. Missing required inputs give null results. Zero good units can still give a known batch total.

Allow a sheet with incomplete inputs, label gaps and retain its original lines. Saving changes creates a new sheet. A priced job keeps its own original sheet. A product can explicitly adopt that sheet for a positive yield. No calculation runs against today's prices when reporting history. The [backup manifest](STORAGE.md) is a versioned external file. Backup correctness must be decidable without a registration row in the source database.

## Phase 5 · Derived previews

Phases 5 and 5.5 stay on `0004_mvp`. A bulk import reuses the asset and optional image commit records in one transaction per product. Classification suggestions use the existing category and technology fields. Wizard plans are transient. The catalog projects active file presence from the existing asset index. There are no new tables or persistent references to a preview. Key disposable PNGs by hash, file kind, renderer version and output size. Verify current source identity before using even a cached preview. [Cache loss](STORAGE.md) cannot change a cover choice.

## Phase 6 · Materials, machines and production

The Phase 6 revision is `0005_production`. It extends posting kinds with `material` and `job` and the unit table with volume (mL = 1, L = 1000). The earlier dimensions and factors are unchanged. Store signed movements in millionths of g, mm², mL or pieces. Require exact conversion, whole pieces and matching dimensions. Check each affected location and total across locations. Keep the Default location, every location in use as a default and every planned job destination active.

| Relation | Fields beyond implicit ID | Constraints and access paths |
|---|---|---|
| `material_profile` | `material_id → material, type N, unit_code → unit, supplier T?, price_rate Rate?, threshold Z?, location_id → location` | PK material_id. Threshold in millionths of base unit. Fix dimension at profile creation. A change of price unit leaves historical quantities unchanged. |
| `material_movement` | `posting_id → posting, line_no P, material_id → material_profile, location_id → location, delta I, reason {opening,receipt,use,job,adjustment,reversal}, reversal_of → material_movement?` | UNIQUE (posting_id, line_no), UNIQUE reversal_of. Same balance, opening, reversal and immutability rules as stock. Receipt positive, job and use negative. Index (material_id, location_id, posting_id). |
| `machine` | `name N, name_key K, technology_id → technology, model T?, power_w Z?, hourly Rate?, includes_energy B, notes T?, archived_at At?` | UNIQUE name_key. Preserve nominal power even when energy is included. |
| `recipe` | `product_id → product, name N, version P, created_at At` | UNIQUE (product_id, name, version). UNIQUE (product_id, id). Immutable on save. Create a new version for edits. |
| `recipe_step` | `recipe_id → recipe, ordinal P, name N, machine_id → machine?, duration_s Z, settings T?` | UNIQUE (recipe_id, ordinal). Settings are display text only. |
| `recipe_material` | `step_id → recipe_step, material_id → material_profile, quantity Qty` | PK (step_id, material_id). Quantity per planned piece. |
| `recipe_asset_revision` | `step_id → recipe_step, revision_id → asset_revision` | PK (step_id, revision_id). Validate same product. Require an explicit managed snapshot for linked content. |
| `production_job` | `product_id → product, recipe_id U, business_day Day, planned P, good Z?, rejected Z?, location_id → location, sheet_id U?, posting_id → posting?` | Composite FKs from (product_id, recipe_id) and (product_id, sheet_id) to matching recipe and cost sheet. UNIQUE posting_id and sheet_id. A completed posting uses the job ID. Index both orders of business_day and product_id. |
| `job_step` | `job_id → production_job, step_id → recipe_step, machine_id → machine?, duration_s Z, settings T?, cost_line P?` | UNIQUE (job_id, step_id) and (job_id, cost_line). Actual machine work requires positive time and a matching cost line. Manual work has no machine line. |
| `job_consumption` | `job_step_id → job_step, line_no P, material_id → material_profile, location_id → location, quantity Qty, cost_line P, movement_id → material_movement` | PK (job_step_id, line_no). UNIQUE movement_id. Match the exact negative movement and material cost line for this job. |

## Production Refresh · 0007_job_progress

This revision supersedes the fixed-plan and mandatory-sheet rules of 0005. Preserve every prior row and mark earlier completions as legacy so their original reason rule remains valid. Earlier jobs keep their dates, version IDs, original stock locations, cost sheets and postings.

| Relation | Change |
|---|---|
| `recipe` | Include scope in version uniqueness. Empty scope is shared. A private version uses its own ID and cannot replace a shared version. |
| `production_job` | Recipe is optional. Track edit revision, started, cancelled and archived flags, notes, estimate method and amount, completion method and manual total. Null counts mean no totals saved. Posting ID identifies closure even without a cost sheet. Stock history blocks permanent deletion and location changes. |
| `job_output` | Link each signed pre-completion output posting to the job, edit revision and cumulative accepted and rejected quantities. Preserve even after correcting to zero. |
| `job_step` | Allow one actual input group without a recipe step. Untimed or unpriced work has no machine cost line. Consumption keeps the exact movement even with pricing disabled. |
| `job_cost` | Immutable adjustment ID, job, sequence, date, reason and either an explicit batch amount or new calculated sheet. The last sequence determines effective cost. |
| `production_settings` | One row per library controls recipe, estimate, material and time requirements, cost tracking and direct recording. |

Progress uses integer division and only accepted output. The completion posting carries the balance of accepted units, possibly zero. Actual consumption posts only on completion. All rejects require a reason and have no unit cost. An incremental job reversal links to completion and removes net accepted units once, including all earlier adjustments. Preserve original material reversal links.

## Phase 7 · Sales, returns and labels

The Phase 7 revision is `0006_sales`. It extends posting kinds with `sale` and `sale_return`. Keep prices and costs in the currency of the original transaction. Use posting business_day, reference and note for the sale or return.

| Relation | Fields beyond implicit ID | Constraints and access paths |
|---|---|---|
| `sale` | `posting_id → posting, currency T` | UNIQUE posting_id. Require a sale posting and at least one line. |
| `sale_line` | `sale_id → sale, line_no P, product_id → product, location_id → location, product_name N, quantity P, unit_price Money, discount Money, cost_source {manual,estimate,unknown}, unit_cost Money?, movement_id → stock_movement` | UNIQUE (sale_id, line_no), UNIQUE movement_id. Cost is null exactly for unknown. Discount cannot exceed quantity times price. Index (product_id, sale_id). |
| `sale_return` | `sale_id → sale, posting_id → posting` | UNIQUE posting_id. Require a sale_return posting and at least one line. |
| `sale_return_line` | `return_id → sale_return, sale_line_id → sale_line, quantity P, refund Money, movement_id → stock_movement` | PK (return_id, sale_line_id), UNIQUE movement_id. Validate original sale and cumulative quantity. |
| `label_preset` | `name N, name_key K, width_um P, height_um P, show_price B` | UNIQUE name_key. Dimensions in integer micrometers, width 25000–150000 and height 20000–150000. Check layout fit before enabling output. |

Sale and return IDs each equal their posting ID. A retry must match all input fields including the ordered lines. The original sale line captures the product name for later display. The permanent product number stays on the product. A return links the original line and records its own positive stock movement, date and refund. Updates and deletes are blocked on all four transaction tables. A label preset belongs to the library and contains no product ID, external path or saved monetary value.

Every line references the matching stock posting, product, location, sign and quantity. Validate bounds before multiplying. Deduct all lines together, snapshot the effective cost and lock the sale. Return stock only through a linked return. A full sale reversal returns every remaining unit using the same workflow. Refuse a return of more than the remaining quantity even across distinct operations. Calculate refunds from the original net line and cumulative quantities using the [rounding examples](REQUIREMENTS.md). Reverse cost at original unit cost. Prevent double reversal through a generic stock correction. Keep immutable accounting facts, including historical nulls. QR payload is `makerhub:v1:product:<uuid32>`, with no path or action.

## Phase 8 · Report queries

- Keep sales indexes. Read the library currency once per snapshot. Dated queries select inclusive ISO business dates. Use posting order to break ties and to choose the 12 most recent dashboard postings before looking up the first item.
- Group stock movements by item and location, then compute totals and threshold alerts per item. Report nonzero balances or one zero row at the default location. Current balances include all postings regardless of business date. Material profiles set display units. Movements and use retain the stored base dimension.
- Count each accepted difference on its posting day and one completion or reversal per job. Read the latest effective batch cost and sum step durations separately. Join each reversed consumption movement to its original to identify the step. Include standalone use in consumption and keep receipts and adjustments in the movement report.
- Join one movement per sale or return line. Use its saved name, original cost basis and actual discount or linked refund. Subtract the refund on the return day. A manual stock sale has no related revenue. Keep posting IDs in detailed results for reconciliation. See [report requirements](REQUIREMENTS.md#dashboard-and-reports).

## Phase 9 · Local automatic backup records

- The [profile record](../src/makerhub/storage/schedule_records.py) key includes the profile path and physical identity, library UUID, library root path and physical identity. Store the enabled flag, local time, retention count, handled date, offset-aware attempt and verification timestamps, issue code, parent and child identities, and unique token. A new copy or restored library needs a new opt-in.
- Derive the inventory only from verified creations. Each entry contains an automatic filename, file identity, size and whole-package hash. Store the ownership marker separately in the confirmed subfolder. Neither record enters a library database or portable package. See [storage](STORAGE.md#phase-9--automatic-backup).

## Phase 10 · Release

- Inspect representative query plans before adding indexes.
- [Alembic batch migrations](https://alembic.sqlalchemy.org/en/latest/batch.html) can rebuild SQLite tables. Review generated changes, preserve named checks, indexes, foreign keys and guards, and validate both data and constraint failures on a copy. Handle dependent tables together. Never silently disable live constraints or stamp an unknown schema. A supported upgrade chain must pass from every released revision to the current head.
