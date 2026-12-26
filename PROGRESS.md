# MakerHub progress

## Current handoff

**Phase 9 ready for owner review.** MakerHub 0.9.0 implements [BACK-02](prompts/09-automatic-backup.md) under [approved D11](docs/DECISIONS.md#d11--automatic-backups). Start with the [automatic backup walkthrough](README.md#review-automatic-backups). Scheduling starts off for each library. No database upgrade from Phase 8, no added dependency and no real library or schedule touched.

**Verification** · 270 Windows tests passed with no skips. Local commit `825f2d6` records Phase 8. Phase 9 remains unstaged and uncommitted. No Git remote or publication.

**Next action** · Wait for owner review before Phase 10. Only commit Phase 9 if authorized. D12 is open for distribution. D13 remains a separate decision about variants.

## 2026-12-21 · Project intake

- Read `AGENTS.md`, `README.md`, the initial progress note, all four documents under `docs/`, all numbered prompts and `prompts/RESUME.md`. Reviewed `.gitignore`. The starter pack describes proposed requirements and a short list of owner decisions.
- Inspected with `Get-ChildItem -Force`, `Get-ChildItem -LiteralPath docs,prompts -Recurse -File` and `Get-Content`. `git rev-parse --show-toplevel` found no repository. `git --version` reported 2.45.1.windows.1. The sandbox denied the first `git init`. The approved retry initialized this directory. `git status --short --branch --untracked-files=all` showed an unborn master branch and 20 untracked starter files. `git remote -v` was empty.
- Changed only this log and local Git metadata. Tests exempt under the Phase 0 prompt.
- Open questions include catalog filter dependencies, cost inputs before production, versioning of links, compatibility and recovery across files and SQLite. Next, check primary technical references and document the proposed decisions, schema, UI, failure cases and acceptance tests.

## 2026-12-21 · Architecture and decisions

- Updated `docs/ARCHITECTURE.md` and `docs/DECISIONS.md`. Separated confirmed choices, four proposed foundation decisions and later choices. Reviewed vendor support, PyPI package metadata and Windows wheel listings, SQLite, SQLAlchemy, Alembic and Qt documentation. Sources are linked in the design. No project data was submitted.
- `git status --short --branch` still reports an unborn branch. `Get-ChildItem -LiteralPath docs -File` confirmed the two updates. No packages installed or tests run. The candidate environment and Windows behavior are unverified.
- Open work includes the schema, recovery protocol, wireframes, requirement clarifications and phased acceptance plan. Links to those documents are pending. Next, specify owner-visible semantics and database invariants.

## 2026-12-21 · Requirements and relational design

- Preserved the original specification in `docs/REQUIREMENTS.md` and appended proposed clarifications and worked examples. Added `docs/SCHEMA.md` with typed relations, keys, constraints, enforcement boundaries and migration order, including later phases for review only.
- `git status --short --untracked-files=all -- docs PROGRESS.md` and `Get-ChildItem -LiteralPath docs -File` confirmed the planning files. Checked the examples with PowerShell decimal arithmetic and `[Math]::Round` using AwayFromZero. The batch was 114.50 CZK, unit cost 28.63 and refunds 99.67, 99.66, 99.67. These are arithmetic checks only. No schema, code or tests were executed.
- Open issues include the actual Windows compatibility matrix and owner choices in D1–D12. Next, complete storage and recovery, UI and phase acceptance, then review the entire documentation diff.

## 2026-12-21 · Storage and UI

- Added `docs/STORAGE.md` and `docs/UI.md`. Covered first launch, settings, archive and copy behavior, accessibility, interrupted upgrades/imports, consistent snapshots, side-by-side restore and later automatic retention. Windows, SQLite, Pillow and ZIP documentation are linked at the relevant checks.
- `git status --short --untracked-files=all -- docs PROGRESS.md` and `Select-String -Path 'docs/UI.md','docs/STORAGE.md' -Pattern '^## '` confirmed both files and their phase sections. Wireframes are planning sketches. No UI, file operations or recovery flows have been implemented or tested.
- Decisions D3, D6, D8 and D11 cover the proposed restrictions on live paths, export overwrite, backup privacy and retention. Next, complete the Phase 1 sequence and all phase acceptance criteria, reconcile the proposals and review the documentation.

## 2026-12-21 · Acceptance plan and cross-check

- Updated `README.md` and `docs/ROADMAP.md` with the review guide, Phase 1 sequence, phase checks and risk register. Reconciled the other design documents. In particular, automatic schedules must distinguish restored copies sharing a UUID, and an export later used as an import source loses overwrite eligibility.
- Reviewed the starter-to-current changes with `git -c core.autocrlf=false diff --no-index --ignore-cr-at-eol -- - <file>` using the captured original text on standard input, or `git -c core.autocrlf=false diff --no-index -- /dev/null <file>` for additions. Exit 1 indicates differences. No staging. The first coverage check found a shorthand range for file requirements. Expanded the range and corrected a trailing space.
- The second in-memory Markdown review found all 18 IDs in the roadmap, all 57 relative links resolving, 12 decision IDs and no malformed tables or open code fences. The requirements baseline remains an exact prefix. All 12 prompts, `AGENTS.md` and `.gitignore` are unchanged. No application tests apply. Next, complete final Git and consistency checks and pause for owner review.

## 2026-12-21 · Phase 0 review handoff

- **Acceptance** — Inspected the entire starter pack, initialized local Git, reviewed technologies and design, proposed schema constraints and storage recovery, sketched the UI, mapped all 18 requirements and defined the Phase 1 sequence plus exit checks for Phases 0–10. Planning only. No milestone deviation or implementation.
- **Changed** — Updated `README.md`, `PROGRESS.md`, `docs/ARCHITECTURE.md`, `docs/DECISIONS.md`, `docs/REQUIREMENTS.md` and `docs/ROADMAP.md`. Added `docs/SCHEMA.md`, `docs/STORAGE.md` and `docs/UI.md`.
- **Verification** — `git status --short --branch --untracked-files=all` shows 23 untracked files on master with no commits. `git remote -v`, `git diff --stat`, `git diff --cached --stat` and `git diff --check` returned no output. With no tracked baseline, also ran `git -c core.autocrlf=false diff --no-index --check -- /dev/null <file>` on all nine planning files. Each reported differences with exit 1 and no whitespace diagnostics. Documentation checks found 57 valid relative links, 18 of 18 requirement IDs in the roadmap and no malformed tables or fences.
- **Tests** — None run under the planning-only exemption in `prompts/00-planning.md`. Windows dependency installation, launch, themes, file locks, crash recovery, backup, performance and packaging remain untested. Public compatibility metadata is preliminary.
- **Remaining risks** — Windows support and package pairing, source protection, recovery across SQLite and files, sensitive backup contents, stock and cost accuracy, and native viewer viability. Mitigations and evidence required are in `docs/ROADMAP.md`. No unresolved planning blocker. All new choices remain proposals.
- **Suggested commit** — `docs: plan MakerHub architecture, recovery and milestone acceptance`. No files staged or committed. Owner review is the next action.

## 2026-12-21 · Phase 1 intake

- Reread the starter files, all planning documents and prompts. `git status --short --branch --untracked-files=all` and `git diff --stat` confirmed an unborn master with 23 untracked files matching the Phase 0 handoff. Updated this log, decisions, architecture, roadmap and requirements to record owner approval.
- Windows x64 on the test PC, NTFS. `python -VV` found 3.12.10 and `py -3.14 -V` found no registered Python 3.14. No tests yet. Next, provision the approved interpreter and dependencies locally without changing system software, then check compatibility.

## 2026-12-21 · Compatibility checkpoint

- Added `pyproject.toml`, packages under `src/makerhub/`, `requirements/{runtime,development}.txt`, `tests/test_environment.py` and ignore rules. Standard 64-bit CPython 3.14.11, SQLite 3.55.0, PySide6 6.12.1, SQLAlchemy 2.1.10, Alembic 1.20.1, pytest 9.2.0 and pytest-qt 4.5.0. All 20 dependencies locked to Windows wheels with SHA-256 hashes. The PySide6 metapackage also installs PDF and WebEngine. Neither module is used by the app.
- `python -m venv .tools\seed`, then `.\.tools\seed\Scripts\python.exe -m pip --disable-pip-version-check install --no-cache-dir uv` after the sandbox denied PyPI. The approved download installed uv 0.14.0. `.\.tools\seed\Scripts\uv.exe python install 3.14 --install-dir .tools\cpython --no-bin --no-registry --no-cache --no-config` installed the interpreter only under the ignored project folder. Used `.\.tools\cpython\cpython-3.14.11-windows-x86_64-none\python.exe -m venv .venv` and repeated with `.tools\verify`. Downloaded wheels with `.\.venv\Scripts\python.exe -m pip --disable-pip-version-check download --only-binary=:all: --no-cache-dir --dest .tools\wheels PySide6==6.12.1 SQLAlchemy==2.1.10 alembic==1.20.1 pytest==9.2.0 pytest-qt==4.5.0 setuptools wheel` and hashed them using `Get-FileHash -Algorithm SHA256`.
- In both environments ran `python -m pip install --no-index --find-links .tools\wheels --require-hashes -r requirements/development.txt` and `python -m pip install --no-cache-dir --no-index --no-build-isolation --no-deps -e .`. The latter initially failed when setuptools interpreted braces in the sandbox temp path. Retried successfully with `$env:TMPDIR = (New-Item -ItemType Directory -Force -Path .tools\build-temp).FullName` for the build only.
- Each `python -m pip check` found no broken requirements. Both `python -m pytest -q tests/test_environment.py` runs passed 2 tests. Confirmed Qt platform `windows` and SQLite STRICT support. Next, implement isolated settings/logs, safe library lifecycle and database initialization.

## 2026-12-21 · Local settings and Windows primitives

- Added domain models, storage records, profile settings and rotating logs, and Windows handle/path helpers in `src/makerhub/{domain,storage,integrations}/`. Added `tests/test_profile.py` and `tests/test_windows.py`. UI entry point will be wired to the working library service.
- `.\.venv\Scripts\python.exe -m pytest -q tests/test_profile.py` passed 5 tests. `.\.venv\Scripts\python.exe -m pytest -q tests/test_windows.py` initially passed 16 and failed 2. Fixed explicit colon validation for drive-like names. Sandbox denied creating a temporary junction. Approved rerun outside the sandbox passed all 18 cases, including real junction rejection, second-process contention and release after abrupt process exit.
- No user libraries accessed. Next, complete library orchestration, base Alembic migration, safe upgrade checks and fault tests.

## 2026-12-21 · Library and migration checkpoint

- Added `services/library.py`, `storage/{libraries,database,recovery}.py`, the bundled Alembic environment and `0001_library` revision. Added `tests/conftest.py`, `test_libraries.py`, `test_upgrades.py`. Library selection retains the previous session until a new root validates. Creation publishes its marker last. Upgrades use a verified snapshot and separate candidate.
- `.\.venv\Scripts\python.exe -m pytest -q tests/test_libraries.py` passed 11 tests in the sandbox with 1 fixture creation failure. The sandbox blocked hard-link creation. The approved repeat outside the sandbox passed all 12. `.\.venv\Scripts\python.exe -m pytest -q tests/test_upgrades.py --tb=short` passed 4, including interruptions before and after replacement. Only tests create a future migration.
- Next, implement the working shell and verify interactive runs, profile isolation, shutdown, themes, and fault reporting. No Phase 2 tables or UI.

## 2026-12-21 · Desktop shell checkpoint

- Added `src/makerhub/{app,__main__}.py`, UI graphics, pages, shared theme, widgets and main window modules, and `tests/test_ui.py`. The library service runs through one worker. Startup and switch failures keep the last valid profile identity. Added isolated `--profile` support.
- `.\.venv\Scripts\python.exe -m pytest -q tests/test_ui.py --tb=short` passed 5. Includes create, reopen, switch, close, theme persistence, missing path and keyboard activation. Tests reject Python socket connections and name lookups. Native Windows Qt widget captures at 150% showed a narrow-window clipping issue. Fixed title and path sizing and verified Light, Dark and Settings views. The offscreen Qt plugin showed missing glyphs, so visual review used the Windows plugin.
- Next, run a separate process and native desktop checks, then review failure handling, documentation and Git state.

## 2026-12-21 · Native Windows verification

- Enabled opt-in visible window tests in `tests/test_ui.py`. `$env:MAKERHUB_DESKTOP_TEST = '1'; .\.venv\Scripts\python.exe -m pytest -q` ran outside the sandbox with approval. All 46 tests passed in 2.14 seconds using temporary profiles and libraries.
- Launched `.\.tools\verify\Scripts\python.exe -m makerhub --profile "<temporary fixture>"` twice with the temporary directory as the working directory. The first wait timed out because the virtual environment launches a child interpreter. Checked only the test process and children, identified both native MakerHub windows, closed each via CloseMainWindow and verified a version 1 profile and two ready log entries. Both processes exited. The first exit code was unavailable on reattachment. The second returned 0.
- Next, complete the source review, additional failure and DPI checks, README, and final Git review. No system-wide installation, user library access, commit or publication.

## 2026-12-21 · Phase 1 handoff

- **Acceptance** — Approved stack installed twice from verified wheels. The native Windows shell launches independently, uses one locked local library, remembers window position and theme, restores the last validated library, and fails safely on missing, busy, unsupported or damaged roots. Tests cover failed switches, read-only files, identity, foreign keys, explicit transactions, integrity checks, rollback, migration confirmation and interrupted replacement. Only the identity and Alembic version tables ship.
- **Review changes** — Separated the UI's settings interface from the storage class, updated Windows path handling, and added read-only, unexpected schema, transaction trace and damaged snapshot cases. Updated `.gitignore`, README, all seven planning documents and this log. Added `pyproject.toml`, two dependency locks under `requirements/`, the `src/makerhub/` source tree and `tests/`. Prompts and `AGENTS.md` are unchanged. The local interpreter, virtual environments, cached wheels and preview captures are ignored.
- **DPI** — With `$env:QT_ENABLE_HIGHDPI_SCALING='0'` and `$env:QT_SCALE_FACTOR` set in turn to `'1'` and `'2'`, the Windows plugin reported device pixel ratios 1.0 and 2.0. `.\.venv\Scripts\python.exe -m pytest -q tests/test_ui.py --tb=short` passed 5 tests at each scale. Also visually checked native Qt renders at the machine's 150% setting.
- **Targeted retest** — `.\.venv\Scripts\python.exe -m pytest -q tests/test_libraries.py tests/test_upgrades.py -k "not aliases" --tb=short` passed 19 with one hard-link case deliberately deselected inside the sandbox. Both full final runs included the hard-link case.
- **Final verification** — On Windows on the test PC, `.\.venv\Scripts\python.exe -m pip check` and `.\.tools\verify\Scripts\python.exe -m pip check` each reported no broken requirements. `.\.venv\Scripts\python.exe -m pytest -q` passed 50 in 2.35 s. `.\.tools\verify\Scripts\python.exe -m pytest -q` passed 50 in 2.29 s. No failures or skips. Used approved execution outside the sandbox for NTFS fixtures.
- **Git and docs** — `git status --short --branch --untracked-files=all` shows an unborn master with 58 untracked files. `git diff --stat`, `git diff --cached --stat`, `git diff --check` and `git remote -v` had no output. Reviewed `git -c core.autocrlf=false diff --no-index` against captured Phase 0 content and new files against `/dev/null`. No whitespace diagnostics. Documentation checks cover local links, table shape, code fences and the 18 roadmap IDs.
- **Limitations** — Standard Python 3.14 was provisioned only inside the project because the available interpreter was 3.12. The two environments share one host and interpreter. No separate clean Windows machine, physical mixed-monitor transition, live OS theme transition or OS-wide packet capture was tested. Offline evidence is the no-index setup, network-restricted tests and explicit Python socket and DNS guards during UI tests. Sync exclusions use known roots and folder names, so users must avoid custom sync locations. No real user library was used. No scope changes or open Phase 1 blockers.
- **Suggested commit** — `feat: establish offline Windows foundation and recoverable local libraries`. No staging or commit performed. Stop for owner review.

## 2026-12-21 · Phase 2 intake

- Reviewed the project instructions, catalog prompt, documentation, progress and current implementation. Updated this log, decisions, architecture, requirements and roadmap after the owner confirmed the stopping point.
- `git status --short --branch --untracked-files=all` showed 58 untracked files on unborn master. `git diff --stat` and `git diff --cached --stat` had no output. `.\.venv\Scripts\python.exe -m pip check` found no broken dependencies. Pillow is absent. No new tests run yet.
- Next, pin Pillow in the two local environments, migrate the schema and implement the approved product and photo workflows. No attachment, stock or later-phase functionality.

## 2026-12-21 · Catalog migration

- Added `0002_catalog.py` and revision-aware integrity validation in `storage/database.py`. Updated the library and upgrade tests to build a genuine Phase 1 fixture. Updated `pyproject.toml` and `requirements/runtime.txt` for 0.2.0 and Pillow 13.0.0.
- Downloaded with `.\.venv\Scripts\python.exe -m pip --disable-pip-version-check download --no-cache-dir --only-binary=:all: --dest .tools\wheels Pillow==13.0.0`. In both local environments ran `python -m pip install -q --no-index --find-links .tools\wheels --require-hashes -r requirements/development.txt`, `python -m pip install -q --no-cache-dir --no-index --no-build-isolation --no-deps -e .` with the Phase 1 build temp workaround, then `python -m pip check`. Both resolved with no broken requirements. Confirmed JPEG, WebP and zlib support.
- `.\.venv\Scripts\python.exe -m pytest -q --tb=short tests/test_upgrades.py tests/test_libraries.py -k "not aliases"` passed 19, one Windows hard-link fixture deferred to the full native run. Next, implement immutable product identity, metadata editing, query and view preferences.

## 2026-12-21 · Metadata and query checkpoint

- Added typed catalog values, use cases, SQLite projections and `tests/test_catalog.py`. Updated session ownership in `storage/libraries.py`, `services/library.py` and test fixtures. Names are Unicode-normalized for matching, display numbers never change, and view preferences live in the selected database.
- `.\.venv\Scripts\python.exe -m pytest -q --tb=short tests/test_catalog.py` passed 4 tests, including duplicate metadata, reversible archive, literal search, compound filters, keyset paging and isolated restart preferences.
- Next, implement photo validation, staged imports, thumbnails and interruption recovery, then connect Qt.

## 2026-12-21 · Managed photo checkpoint

- Added `integrations/images.py`, `storage/image_files.py`, `storage/photos.py`, `services/gallery.py`, gallery session wiring and `tests/test_gallery.py`. Local input handles are held read-only. Source fingerprints are compared with preview, staged payloads verified and one file commit owns the batch. Recovery distinguishes interrupted promotion from committed metadata. Gallery removal preserves originals.
- `.\.venv\Scripts\python.exe -m pytest -q --tb=short tests/test_gallery.py` passed 8, including all three formats, EXIF orientation, cache regeneration, corrupt, animated and oversized inputs, cancellation, changed source, duplicate warning, covers, interruption on either side of commit and invalid journal containment.
- Next, wire the background query and image services into the Qt product browser and detail dialogs. Exercise both picker and drag/drop through the UI.

## 2026-12-21 · Qt catalog checkpoint

- Added the browser, product views, editor, filters, details, gallery and worker jobs under `src/makerhub/ui/`. Updated the main window, widgets, theme and existing startup tests. The library now opens into the product browser. Library details and switching are still available.
- `.\.venv\Scripts\python.exe -m pytest -q --tb=short tests/test_ui.py` passed 5 existing tests. Inspected Qt window captures from isolated synthetic products. Adjusted empty-state wrapping, filter checkmarks and dropdown arrows after spotting clipping and low visibility.
- Next, exercise the new controls and restart behavior in Qt, check error recovery and run the complete Windows suite.

## 2026-12-21 · Catalog interaction tests

- Shared the isolated, offline window fixture in `tests/conftest.py`, moved its setup out of `tests/test_ui.py`, added `tests/test_catalog_ui.py` and labeled the automatic cover in `ui/gallery.py`.
- `.\.venv\Scripts\python.exe -m pytest -q --tb=short tests/test_catalog_ui.py tests/test_ui.py` first returned 6 passed, 2 failed. `.\.venv\Scripts\python.exe -m pytest -q --tb=short -o faulthandler_timeout=5 tests/test_catalog_ui.py -k filters -v -s` isolated the native menu awaiting input. Substituted a deterministic menu choice and corrected a test assumption about the default image versus a pinned cover. The same combined run passed all 8 tests in 4.72 s.
- Covered keyboard opening from both views, metadata validation and duplicate, archive and restore, filter checkboxes, collection selection, search, widths, sorting, restart, mixed picker inputs, cancellation, a Qt file drop and photo actions. File picker results and confirmations are simulated. Next, exercise import failure cleanup and real NTFS redirects.

## 2026-12-21 · Import safety and Windows checkpoint

- Updated `services/catalog.py`, `services/gallery.py`, `integrations/images.py`, `storage/image_files.py` and `tests/test_gallery.py`. Closing the library now invalidates outstanding gallery references. Live rollback discards verified temporary copies made by that attempt. Interrupted imports retain isolated copies. Handle a lost commit response or a cleanup failure without reporting the same photos as new work.
- `.\.venv\Scripts\python.exe -m pytest -q --tb=short tests/test_gallery.py -k "not junction"` passed 9 with the NTFS case deferred. `.\.venv\Scripts\python.exe -m pytest -q --tb=short` outside the sandbox passed 67 in 7.71 s, no skips. This includes real temporary junction and hard-link fixtures, cache corruption, missing originals and confirmed commits on restart.
- Next, check display scaling, cancellation and view behavior during background jobs, review the changes and finish the handoff documents.

## 2026-12-21 · Display, cancellation and keyboard checks

- Updated `ui/jobs.py`, `ui/window.py`, `ui/browser.py`, `ui/widgets.py` and `tests/test_catalog_ui.py`. Keep the progress window modal during cancellation, expose profile warnings over the catalog, and preserve the selected row when switching from a non-name column. Reviewed synthetic grid, table and product detail captures in Light and Dark at 1090×740 and 720×460.
- `.\.venv\Scripts\python.exe -m pytest -q --tb=short tests/test_catalog_ui.py tests/test_ui.py` passed 9. Native visible run `$env:MAKERHUB_DESKTOP_TEST='1'; .\.venv\Scripts\python.exe -m pytest -q tests/test_ui.py tests/test_catalog_ui.py --tb=short` passed 9 in 4.48 s.
- Simulated scale runs `$env:QT_ENABLE_HIGHDPI_SCALING='0'; foreach ($factor in '1','1.5','2') { $env:QT_SCALE_FACTOR=$factor; .\.venv\Scripts\python.exe -m pytest -q tests/test_ui.py tests/test_catalog_ui.py --tb=short; if ($LASTEXITCODE -ne 0) { exit 1 } }` passed 9 each at 100%, 150% and 200%. These checks do not exercise physical mixed-monitor changes, Narrator or Windows high contrast.
- Next, verify copy-only drops and cache bounds, document the review workflow, rerun the final suite and inspect Git.

## 2026-12-21 · Import verification and query timing

- Updated `ui/gallery.py`, `services/gallery.py`, `storage/photos.py`, `storage/image_files.py` and catalog UI/gallery tests. Reject move-only drops, preflight archived products and repeated confirmations before creating a journal, and limit disk thumbnail growth to 256 MiB. Additional previews render from originals in memory. `.\.venv\Scripts\python.exe -m pytest -q --tb=short tests/test_gallery.py tests/test_catalog_ui.py -k "not junction"` passed 14 with 1 deferred NTFS fixture.
- Added the optional `tests/benchmark_catalog.py` fixture. `.\.venv\Scripts\python.exe -m pytest -q -s tests/benchmark_catalog.py` passed 1. On the local Windows x64 environment, 10,000 synthetic products returned 1,000 matches for two terms plus technology and status. Fetching the first two pages (120 rows) took 37.2 ms median and 38.7 ms p95 over 30 warmed runs. This measures the catalog service and database only. UI rendering, photos and later file revisions are outside this figure.
- Next, finalize the user guide and technical notes, review the entire change set and verify both environments.

## 2026-12-21 · Documentation and first full review

- Updated `README.md`, `docs/ARCHITECTURE.md`, `docs/REQUIREMENTS.md`, `docs/ROADMAP.md`, `docs/SCHEMA.md`, `docs/STORAGE.md` and `docs/UI.md` with the review steps, session and query model, migration, photo recovery and later-phase boundaries. The decision record shows D5 approved.
- `.\.venv\Scripts\python.exe -m pip check && .\.venv\Scripts\python.exe -m pytest -q && .\.tools\verify\Scripts\python.exe -m pip check && .\.tools\verify\Scripts\python.exe -m pytest -q` found no broken requirements in either environment. The two suites passed 69 tests in 7.42 s and 6.61 s, with no skips. NTFS tests used temporary folders outside the restricted sandbox.
- Reviewed the Phase 1 baseline through `git -c core.autocrlf=false diff --no-index --ignore-cr-at-eol --unified=0 -- - <file>` plus new source and test files. All 41 changed files passed a no-index whitespace review. All 70 relative Markdown paths resolved. Git still has no commits or remotes.
- Review identified an unnecessary library-volume restriction on photo sources. Next, preserve D3 for active libraries, allow explicit removable local photo inputs, add a UI upgrade regression, and repeat verification.

## 2026-12-21 · Upgrade and photo-source verification

- Separated explicit photo inputs from live-library volume checks in `integrations/windows.py` and `storage/image_files.py`. Updated the review guide, storage notes, `tests/test_gallery.py` and `tests/test_upgrades.py`. Cancellation through the window leaves a Phase 1 database byte-identical. Approval keeps its identity and a verified snapshot.
- `.\.venv\Scripts\python.exe -m pytest -q --tb=short tests/test_gallery.py tests/test_upgrades.py -k "not junction"` passed 17, one NTFS case deferred. Repeated `.\.venv\Scripts\python.exe -m pip check && .\.venv\Scripts\python.exe -m pytest -q && .\.tools\verify\Scripts\python.exe -m pip check && .\.tools\verify\Scripts\python.exe -m pytest -q` with real NTFS fixtures. Both dependency checks were clean. All 71 tests passed in 7.80 s and 7.39 s, with no skips.
- `$env:MAKERHUB_DESKTOP_TEST='1'; .\.venv\Scripts\python.exe -m pytest -q tests/test_ui.py tests/test_catalog_ui.py tests/test_upgrades.py --tb=short` passed 15 in 4.60 s. `$env:QT_ENABLE_HIGHDPI_SCALING='0'; foreach ($factor in '1','1.5','2') { $env:QT_SCALE_FACTOR=$factor; .\.venv\Scripts\python.exe -m pytest -q tests/test_ui.py tests/test_catalog_ui.py tests/test_upgrades.py --tb=short; if ($LASTEXITCODE -ne 0) { exit 1 } }` passed 15 each in 5.02 s, 5.02 s and 5.15 s. Removable and network drive types were simulated. No real user media or remote locations were accessed.
- Next, finish the migration naming review and final documentation handoff. No Phase 3 work.

## 2026-12-21 · Phase 2 handoff for owner review

- **LIB-01 complete.** Stable product numbers and UUIDs, same-name products, metadata and named relationships, favorites, duplicate as draft, archive and restore. The Phase 1 upgrade requires consent and keeps a verified database snapshot. Added names to the remaining Phase 2 CHECK constraints and exercised the status constraint directly.
- **LIB-02 complete for D5.** Combined filters, normalized literal search, collections, sortable table, responsive grid, keyboard navigation, empty states and per-library preferences. The stock filter belongs to Phase 4. Search and filters reset on restart.
- **LIB-03 complete.** Picker and copy-only drops, validation and review, duplicate warnings, cover selection, reorder, reversible display fallback, retained originals, cached previews, cancellation and import recovery. Removal hides an image and retains its original. There is no permanent deletion or photo restoration UI.
- **Changed files.** Updated this log, README, all seven design documents, `pyproject.toml` and `requirements/runtime.txt`. Under `src/makerhub/`, added `domain/catalog.py`, `integrations/images.py`, `services/{catalog,gallery}.py`, `storage/{catalog,image_files,photos}.py`, `storage/migrations/versions/0002_catalog.py` and `ui/{browser,detail,gallery,jobs,product_form,product_views}.py`. Updated `integrations/windows.py`, `services/library.py`, `storage/{database,files,libraries}.py` and `ui/{theme,widgets,window}.py`. Under `tests/`, added `benchmark_catalog.py`, `test_catalog.py`, `test_catalog_ui.py`, `test_gallery.py` and updated `conftest.py`, `test_libraries.py`, `test_ui.py`, `test_upgrades.py`.
- **Final verification.** `.\.venv\Scripts\python.exe -m pytest -q --tb=short tests/test_catalog.py tests/test_upgrades.py` passed 10. The following PowerShell command ran the full suite with visible native windows and temporary NTFS fixtures in both project environments. Both dependency checks were clean. All 71 tests passed in each environment in 7.18 s and 6.31 s, with zero skips.

```powershell
$env:MAKERHUB_DESKTOP_TEST='1'; .\.venv\Scripts\python.exe -m pip check && .\.venv\Scripts\python.exe -m pytest -q && .\.tools\verify\Scripts\python.exe -m pip check && .\.tools\verify\Scripts\python.exe -m pytest -q
```

- **Review limits.** The picker response and confirmations were automated. Drag/drop used Qt file events. A physical Explorer drag, real removable drive, Narrator, high contrast, mixed-monitor moves, abrupt power loss and a separate clean Windows installation remain unverified. Interruption tests inject failures on both sides of the database commit. Unknown files and interrupted staging data may need inspection. The 60-row page size and 256 MiB disk cache budget are implementation choices. No active blockers or pending operations in the project.
- **Local Git.** `git status --short --branch --untracked-files=all` shows 76 untracked project files on unborn master. `git diff --stat`, `git diff --cached --stat`, `git diff --check` and `git remote -v` are empty. Compared against the original 58-file session snapshot and reviewed 23 modified files and 18 additions. Checked whitespace with `git -c core.autocrlf=false diff --no-index --check -- /dev/null <file>`. No staging, commit, push, deployment or access to real libraries. Suggested commit message is `feat: add the offline product catalog and recoverable photo galleries`.
- **Stop for review.** The next owner decision is D6 for file management. Phase 3 has not started.

## 2026-12-21 · Phase 3 intake

- Reviewed AGENTS.md, README, progress, all design documents and milestone prompts. Recorded the owner's acceptance of Phase 2 and D6 in this log and the decision, architecture, requirements, storage and roadmap documents.
- `git status --short --branch --untracked-files=all` showed 76 untracked files on unborn master. Saved the Phase 2 baseline for review. `git diff --stat` and `git diff --cached --stat` were empty. `.\.venv\Scripts\python.exe -m pip check` found no broken dependencies. No Phase 3 tests run yet.
- Next, implement the FILE-01–04 migration, import/recovery and revision workflows, then export, native actions and the Qt interface. Verify using disposable fixtures and a substituted Desktop. No Phase 4 scope.

## 2026-12-21 · File schema checkpoint

- Added `storage/migrations/versions/0003_files.py`, updated `storage/database.py`, `pyproject.toml`, `tests/test_libraries.py` and `tests/test_upgrades.py`. Strict assets, immutable revisions and composite current pointers follow D6. Version 0.3.0 uses the existing copy-first upgrade path.
- `.\.venv\Scripts\python.exe -m pytest -q --tb=short tests/test_upgrades.py tests/test_libraries.py -k "not aliases"` passed 20 with one NTFS alias test deferred. After adding a populated Phase 2 fixture, `.\.venv\Scripts\python.exe -m pytest -q --tb=short tests/test_upgrades.py` passed 7. Both prior revisions upgrade with identity intact. Catalog records, preferences and photo bytes survived.
- Next, implement streaming file inspection, durable staged promotion, revisions and external links.

## 2026-12-21 · Managed imports, revisions and links

- Added `domain/assets.py`, `services/attachments.py`, `storage/{assets,asset_files,transfers}.py` and `tests/test_attachments.py`. Wired sessions and profile paths through `app.py`, catalog, library, Windows and storage adapters and `tests/conftest.py`. Photo and attachment intake share folder pinning and local source protection.
- `.\.venv\Scripts\python.exe -m pytest -q --tb=short tests/test_gallery.py tests/test_catalog.py tests/test_upgrades.py -k "not junction"` passed 22, one deferred. `.\.venv\Scripts\python.exe -m pytest -q --tb=short tests/test_attachments.py -k "not junction"` passed 5, one deferred. `.\.venv\Scripts\python.exe -m pytest -q --tb=short tests/test_attachments.py tests/test_windows.py` passed all 24 outside the sandbox with real NTFS junction substitution and lock fixtures.
- Confirmed one-time nested folder import, opaque formats, duplicates, source hashes, immutable revisions, selection and numbering, missing and changed links, relinking, snapshots, rollback, low space, traversal and interruption. Next, implement local Desktop resolution, export conflict handling, working copies and Explorer reveal.

## 2026-12-21 · Verified copies and Windows actions

- Added `integrations/{publication,shell}.py`, `storage/delivery.py`, `services/exports.py` and `tests/test_exports.py`. Updated the library, attachment and storage adapters for shell injection and handle-based verification and rename. Desktop is resolved only on request. Only an individually approved, unchanged previous export with a matching local receipt is replaceable.
- A temporary native handle check exercised a Unicode name, exclusive creation, rename without replacement and disposal of its own test file. `.\.venv\Scripts\python.exe -m pytest -q --tb=short tests/test_attachments.py -k "not junction"` passed 5, one deferred. `.\.venv\Scripts\python.exe -m pytest -q --tb=short tests/test_exports.py -k "not junction"` passed 6, one deferred. `.\.venv\Scripts\python.exe -m pytest -q --tb=short tests/test_exports.py tests/test_attachments.py` passed 13 including both junction cases on Windows.
- Confirmed redirected fake Desktop, working copies and reveal through a test shell, machine-file restrictions, set folders, default skip, rename, eligible overwrite, protected sources, late changes, normalized collisions, cancellation and partial results. No real Desktop, Explorer or document handler accessed. Next, build the Files tab and import and export review screens.

## 2026-12-21 · Files tab and review dialogs

- Added `ui/attachments.py`, `ui/file_dialogs.py`, `ui/copy_dialogs.py` and connected `ui/{jobs,browser,detail}.py`. Updated the gallery UI test to select its tab by widget. File checks run on request or on first visiting Files. The Library import shortcut asks for the target product first. Added transfer progress and cancellation, source and role selection, revisions, link actions, file details and copy previews.
- `.\.venv\Scripts\python.exe -m pytest -q --tb=short tests/test_catalog_ui.py tests/test_ui.py` passed 9. Reviewed native Qt captures for a synthetic nested set, import review and a previous-export conflict. Selected row contrast needs improvement.
- Next, adjust selection visibility and verify real Qt interactions including both themes and restart.

## 2026-12-21 · File interaction tests

- Added `tests/test_file_ui.py`, improved selected-row contrast in `ui/theme.py` and clarified the destination in `ui/copy_dialogs.py`. `.\.venv\Scripts\python.exe -m pytest -q --tb=short tests/test_file_ui.py -o faulthandler_timeout=12` passed 3 tests. Covered the toolbar target picker, review, add and roll back a revision, production copy and rename, restart, linked folder, missing link, declined and accepted relink, snapshot, alternate destination and file roles. Inspected dark theme and history captures. Test fixtures replaced pickers, Desktop and confirmations.
- Refreshed both local editable installations offline with `$env:TMPDIR = (New-Item -ItemType Directory -Force -Path .tools\build-temp).FullName; foreach ($python in '.\.venv\Scripts\python.exe','.\.tools\verify\Scripts\python.exe') { & $python -m pip install -q --no-cache-dir --no-index --no-build-isolation --no-deps -e .; if ($LASTEXITCODE -ne 0) { exit 1 }; & $python -c "from importlib.metadata import version;print(version('makerhub'))" }`. Both reported 0.3.0. No new dependencies.
- Next, verify interrupted copies and receipts, unsafe paths and the Windows boundary. Repeat the complete suites before handoff.

## 2026-12-21 · Phase 3 resumed

- Resumed after the owner's testing pause. Compared all 92 project files against the last session snapshot. Only the recorded progress checkpoint differed. Reviewed the prompt, D6, design, current storage and UI code. `git status --short --branch --untracked-files=all` still reports an unborn master. `git diff --stat`, `git diff --cached --stat` and `git remote -v` were empty.
- `.\.venv\Scripts\python.exe -m pip check && .\.venv\Scripts\python.exe -m pytest -q --tb=short` found no broken requirements and passed all 88 tests in 12.32 s with temporary NTFS fixtures. No skips.
- Next, bind receipts to the verified publication handle, avoid hashing unrelated destination conflicts, strengthen recovery and test the Windows adapters and Qt confirmations. Finish the Phase 3 documentation and verification before owner review. No Phase 4 work.

## 2026-12-21 · Copy safety and collision tests

- Updated `domain/assets.py`, `services/exports.py`, `storage/delivery.py`, `storage/transfers.py` and `tests/test_exports.py`. Publication binds a receipt to the exact verified handle. The destination directory identity must still match. Only a file with an eligible receipt is read for an overwrite check. A failed replacement restores the previous export or retains it as a named sibling if another file arrived.
- `.\.venv\Scripts\python.exe -m pytest -q --tb=short tests/test_exports.py tests/test_file_ui.py -k "not junction"` passed 9 with 1 deferred. With the new tests, `.\.venv\Scripts\python.exe -m pytest -q --tb=short tests/test_exports.py -k "not junction"` passed 10 with 1 deferred. Verified regular directory substitution, an identical replacement immediately after publication, failure between renames with and without another writer, malformed receipts and partial cancellation.
- Next, verify mid-batch import recovery, the shell boundary and the UI confirmation and restart paths.

## 2026-12-21 · Interrupted process and import limits

- Updated `services/{attachments,exports}.py`, `storage/{assets,asset_files,delivery}.py` and `tests/test_attachments.py`. File operations use an immutable reviewed selection, reject forged relative subfolders, and check linked target paths once per serialized copy or preview. A saved batch with a pending cleanup now reports its operation ID.
- `.\.venv\Scripts\python.exe -m pytest -q --tb=short tests/test_attachments.py tests/test_exports.py -k "not junction"` passed 18, two NTFS cases deferred. A child process exited after one of two promotions. Reopening kept both payloads isolated with no partial records and allowed retry. Also tested a lost commit response, interrupted cleanup and a damaged committed revision, empty files, and reduced limits for size, depth and batch boundaries.
- Next, verify Windows known-folder and shell calls safely, then recheck the complete UI workflow and handoff.

## 2026-12-21 · Shell and restart confirmation checks

- Added `tests/test_file_shell.py`. `.\.venv\Scripts\python.exe -m pytest -q --tb=short tests/test_file_shell.py` passed 4. Verified Desktop GUID and flags through a simulated known-folder call, exercised the real Windows item parser on a temporary text file, intercepted Explorer selection and document associations, and checked disallowed extensions.
- Updated `ui/{attachments,detail,file_dialogs}.py` and `tests/test_file_ui.py`. The picker requests unresolved paths, a changed target search clears stale selection, and product confirmations describe the retained files. `.\.venv\Scripts\python.exe -m pytest -q --tb=short tests/test_file_ui.py` passed 4. After restarting, two overwrites required two confirmations and declining the second left both exports untouched.
- Next, run the complete suites, visible-window and scale checks, finalize documentation and review all changes.

## 2026-12-21 · Phase 3 Windows verification

- Ran `$env:MAKERHUB_DESKTOP_TEST='1'; .\.venv\Scripts\python.exe -m pip check && .\.venv\Scripts\python.exe -m pytest -q && .\.tools\verify\Scripts\python.exe -m pip check && .\.tools\verify\Scripts\python.exe -m pytest -q`. Both isolated installations reported no broken requirements. All 100 tests passed in each with visible native Qt windows enabled (12.42 s and 11.86 s). No skips. These runs included the deferred hard link, junction, import recovery, migration and collision cases. The tests substituted file pickers, Desktop and external app actions.
- Ran `$env:QT_ENABLE_HIGHDPI_SCALING='0'; foreach ($factor in '1','1.5','2') { $env:QT_SCALE_FACTOR=$factor; .\.venv\Scripts\python.exe -m pytest -q tests/test_ui.py tests/test_catalog_ui.py tests/test_file_ui.py tests/test_upgrades.py --tb=short; if ($LASTEXITCODE -ne 0) { exit 1 } }`. All 20 tests passed at each simulated scale, 8.74 s, 8.37 s and 8.40 s respectively. No skips. This checks Qt scaling and interaction. Physical monitor and screen reader checks remain manual.
- No application changes in this checkpoint. Next, finish the user review guide, reconcile design notes with the implementation and review the local diff.

## 2026-12-21 · Phase 3 review guide

- Updated `README.md` with run instructions, test library guidance, the file review walkthrough and upgrade behavior. Updated `docs/{ARCHITECTURE,REQUIREMENTS,ROADMAP,SCHEMA,STORAGE,UI}.md` with actual commands, boundaries, journal, receipts and the owner review gate. No production code changes since the full Windows runs.
- Checked the steps against the Qt actions and storage paths. Edits to working copies must be saved outside the profile before import. Power loss during an external replacement can leave a sibling file. Preserve these files for inspection.
- Next, review the project diff, run whitespace and documentation checks and summarize acceptance and limitations. D7 and D8 remain open.

## 2026-12-21 · Phase 3 final review and handoff

**Acceptance** · FILE-01 through FILE-04 implemented under D6. The owner can follow the walkthrough in the README using disposable copies. Phase 4 has not started.

| Check | Evidence |
|---|---|
| FILE-01 · Import | Nested folders, named and arbitrary formats, review, duplicate warnings, four roles and archive behavior. Source hashes matched after import and revision changes. |
| FILE-02 · Storage | Relative immutable payloads, absolute read-only links, missing and changed targets, relinking and snapshot retention. Traversal, hard links and junction substitution rejected. |
| FILE-03 · Delivery | Selected file and production copies, redirected test Desktop and alternate folder, skip, rename, confirmation for each eligible overwrite, late conflicts, cancellation and partial results. Working copies and reveal tested through the shell boundary. |
| FILE-04 · History | Notes, dates and SHA-256, current pointer and rollback, cross-file rejection, persistence after reopen and continued numbering. A process exit between promotions and lost commit response recovered correctly. Mismatched committed bytes blocked reopening. |

**Changed files** · 42 compared with the Phase 2 snapshot, including 17 additions. No dependencies added.

- `src/makerhub/` · `app.py`, `domain/assets.py`, `integrations/{publication,shell,windows}.py`, `services/{attachments,catalog,exports}.py`, `storage/{asset_files,assets,database,delivery,files,image_files,libraries,transfers}.py`, `storage/migrations/versions/0003_files.py`, `ui/{attachments,browser,copy_dialogs,detail,file_dialogs,jobs,theme}.py`.
- `tests/` · `conftest.py` and `test_{attachments,catalog_ui,exports,file_shell,file_ui,libraries,upgrades}.py`.
- `pyproject.toml`, `README.md`, `PROGRESS.md` and `docs/{ARCHITECTURE,DECISIONS,REQUIREMENTS,ROADMAP,SCHEMA,STORAGE,UI}.md`.

**Verification and limitations**

- Full suite passed twice, 100/100 in each environment. All 20 scale checks passed at each of three factors. Exact commands and times appear in the Windows verification checkpoint. Also exercised the app entry point with a temporary profile. The visible chooser reported `Create library` and exited with code 0. Exact startup check below.
- `git status --short --branch --untracked-files=all` listed 93 untracked files on unborn master. `git diff --stat`, `git diff --cached --stat`, `git diff --check` and `git remote -v` had no output. Compared existing files with the captured Phase 2 contents via `git -c core.autocrlf=false diff --no-index --ignore-cr-at-eol --unified=0 -- - <file>`, reviewed additions and checked the preserved progress history separately. `git -c core.autocrlf=false diff --no-index --check -- /dev/null <file>` found no whitespace issues across 42 files. All 85 relative documentation links resolved in the final check. No staging, commit or push.
- No known Phase 3 blocker or change to approved scope. Actual Desktop writes, external application launches and Explorer selection were intentionally isolated. Real sync providers, removable media, maximum-size transfers, physical display changes, assistive technology and sudden power loss remain unverified. Size limits were tested with reduced thresholds. A hard interruption can leave staged data or external `.tmp` and `.previous` siblings. Preserve them for inspection. There is no manual backup workflow yet.
- Suggested local commit if authorized · `feat: add managed file revisions, read-only links and verified Windows exports`. The first commit would also need to include the earlier project baseline.
- Next action is owner review. Collect reproduction steps and expected results. Review the stock and cost examples and decide on backup contents and privacy before Phase 4.

<details>
<summary>Temporary Windows chooser startup check</summary>

```powershell
@'
import runpy
import sys
import tempfile
from pathlib import Path
from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication
from makerhub.ui.window import MainWindow

started = []
real_exec = QApplication.exec

def checked_exec(self):
    def check():
        matches = [w for w in self.topLevelWidgets() if isinstance(w, MainWindow) and w.isVisible()]
        if len(matches) == 1 and matches[0].chooser.create.isVisible() and matches[0].current is None:
            started.append(matches[0].chooser.create.accessibleName())
            matches[0].close()
        else:
            self.exit(2)
    QTimer.singleShot(400, check)
    QTimer.singleShot(7000, lambda: self.exit(3))
    return real_exec()

QApplication.exec = checked_exec
with tempfile.TemporaryDirectory(prefix="makerhub-review-") as profile:
    sys.argv = ["makerhub", "--profile", profile]
    try:
        runpy.run_module("makerhub", run_name="__main__", alter_sys=True)
    except SystemExit as result:
        print("entry", started, "exit", result.code)
        assert result.code == 0 and started == ["Create library"]
    else:
        raise AssertionError("Entry point did not exit")
'@ | .\.venv\Scripts\python.exe -
```

</details>

## 2026-12-21 · Phase 4 intake and first local commit

- Confirmed the owner's acceptance of Phase 3, D7, D8 and authorization for Phase 4 only. Reviewed project documents, milestone prompt, schema, current project and prior checkpoints. All 93 files matched the approved snapshot.
- `git status --short --branch --untracked-files=all` and `git remote -v` confirmed an unborn branch with no remotes. The sandbox denied Git index access. With local Git metadata access, `git add -- .gitignore AGENTS.md PROGRESS.md README.md docs prompts pyproject.toml requirements src/makerhub tests && git diff --cached --check && git diff --cached --shortstat` passed with line-ending notices. `git commit -m "feat: add managed file revisions, read-only links and verified Windows exports" && git log -1 --oneline && git status --short --branch && git remote -v` created `d7c3472` on master, 93 files and 10,019 insertions. Clean status and no remotes.
- Updated this log and `docs/{ARCHITECTURE,DECISIONS,REQUIREMENTS,ROADMAP,STORAGE}.md`. No Phase 4 tests yet. Next, implement the upgrade, movement rules and costing, then catalog and Qt controls, verified backup and restore, and the complete MVP demonstration. Stop for review before Phase 5.

## 2026-12-21 · Phase 4 schema checkpoint

- Added `storage/migrations/versions/0004_mvp.py`, updated `storage/{database,libraries}.py`, `pyproject.toml`, `tests/{test_libraries,test_upgrades}.py`. Migration adds ten strict tables, a default location, CZK, unit factors, immutable history guards and support for stock and cost sorting. Preserved catalog view rows.
- `.\.venv\Scripts\python.exe -m pytest -q --tb=short tests/test_upgrades.py tests/test_libraries.py -k "not aliases"` passed 21 with the NTFS alias test deferred to native verification. No change to versions 0001–0003. New version 0.4.0.
- Next, verify movements, reversals, exact costs, catalog projections and upgrade from a populated 0003 fixture.

## 2026-12-21 · Stock and cost rules

- Added `domain/{inventory,costing}.py`, `storage/{inventory,costing}.py`, `services/workshop.py` and `tests/test_workshop.py`. Wired them into `services/catalog.py` and `storage/libraries.py`. Postings validate per-location and total balances in a reserved transaction. Input snapshots and currency lock use scaled integers and exact rational arithmetic.
- `.\.venv\Scripts\python.exe -m pytest -q --tb=short tests/test_workshop.py tests/test_upgrades.py` passed 13. Covered +5 −2, sign, opening, threshold zero, repeated operations, reversal constraints, 114.50 CZK batch, 28.63 estimate, 26.00 override, incomplete inputs, all-inclusive energy, independent rounding, immutable rows and a populated 0003 upgrade.
- Next, add stock filters and ordering, inventory, the product tabs and currency settings. Backup work follows.

## 2026-12-21 · Catalog stock integration

- Updated `domain/catalog.py`, `storage/catalog.py`, `ui/{browser,product_form,product_views}.py` and `tests/test_workshop.py`. Added total stock, inclusive low-stock threshold, unknown-aware unit cost, sorting and grouped filters. Older migration fixtures retain their catalog projections.
- `.\.venv\Scripts\python.exe -m pytest -q --tb=short tests/test_workshop.py tests/test_catalog.py tests/test_catalog_ui.py tests/test_upgrades.py` initially passed 21 with one failure from a misplaced test boundary. Moved the new case after the complete upgrade test. The same command then passed 22.
- Next, implement and exercise the Stock and Costs panels, Inventory navigation and library currency controls.

## 2026-12-21 · Inventory, movements and costs in Qt

- Added `ui/{stock,costs,inventory}.py` and `tests/test_workshop_ui.py`, updated `ui/{window,detail,pages,graphics}.py` and retained location display names through `domain/inventory.py` and `storage/inventory.py`. Inventory has search, stock filters and a paged table. Settings controls currency. Stock previews balances and displays posting order. Costs supports multiple material and machine rows and preserves the estimate.
- `.\.venv\Scripts\python.exe -m pytest -q --tb=short tests/test_ui.py tests/test_catalog_ui.py tests/test_file_ui.py tests/test_workshop.py` passed 20. `.\.venv\Scripts\python.exe -m pytest -q --tb=short tests/test_workshop_ui.py -x -o faulthandler_timeout=12` passed twice in 1.91 s across Light and Dark with hidden native Qt windows. Exercised entry, insufficient stock, reversal, energy, material, override, refresh, currency lock and restart.
- Next, implement ZIP64 snapshot and validation, side-by-side restoration, safety and startup recovery, Settings actions and MVP end-to-end checks.

## 2026-12-21 · Package reader and database validation

- Added `domain/backup.py`, `storage/{archive,inspection}.py` and isolated read-only database checks in `storage/database.py`. Package v1 stores uncompressed entries. The reader bounds the central directory before parsing, validates generated paths and compares a canonical manifest against the database, marker, portable theme and streamed bytes. The private database copy is checked against application DDL with extensions disabled, limits, foreign keys, balances and recalculated estimates.
- Two temporary Windows smoke scripts each passed using `@'…'@ | .\.venv\Scripts\python.exe -`. The first called `inspect_database` on a fresh fixture (28 tables). The second added a managed drawing, called `archive.write`, reopened with `archive.verify` and compared the backup UUID and contents (28 tables, 1 file). These were component checks. Full snapshot and restore tests follow.
- Next, coordinate SQLite snapshots, cancellation, publication, mandatory safety backup, active profile changes and failure recovery.

## 2026-12-21 · Verified backup and side-by-side switch

- Added `storage/backups.py` and `services/backups.py`. Updated `storage/{archive,profile}.py` and `services/library.py`. The library queue reconciles imports before snapshotting. Restore checks available space, makes a verified safety copy, stages to a new root, reopens and only then commits the active profile. An interrupted settings change returns to the chooser.
- A temporary `@'…'@ | .\.venv\Scripts\python.exe -` smoke run created a library, product and +5 opening, then used `Recovery.review/backup/inspect/plan/restore` with theme opt-in. Output `0004_mvp dark 5 True` confirmed the restored schema, theme, quantity and safety file.
- Next, test malformed packages, changed destinations, missing managed history, pending imports, failures and restart. Connect to Settings and run the complete user scenario.

## 2026-12-21 · Backup integrity and failure cases

- Added `tests/test_backups.py`. `.\.venv\Scripts\python.exe -m pytest -q --tb=short tests/test_backups.py` passed 16, one failure. The invalid foreign key raised the expected database damage error while the test required a package error. Corrected the expected exception and added switch failures and destination checks.
- `.\.venv\Scripts\python.exe -m pytest -q --tb=short tests/test_backups.py tests/test_profile.py -k "not junction"` passed 25, one junction case deferred. Covered archived and hidden history, external exclusions, before/after commit interruption, safety failures, changed package, cancelled staging, tampered counts, duplicate keys and entries, wrong schema, altered trigger, invalid ledger and interrupted profile restart.
- Next, make review, restore and verified receipts available in Settings. Verify the complete workflow with both themes and run native suites.

## 2026-12-21 · Restore controls and offline MVP walkthrough

- Added `ui/recovery.py` and `tests/test_mvp.py`, updated `app.py` and `ui/window.py`. Settings shows the verified manual backup time, a review of exclusions, restore destinations and an explicit switch. The saved theme is optional. Restore works from Settings without opening a damaged original.
- `.\.venv\Scripts\python.exe -m pytest -q --tb=short tests/test_ui.py tests/test_workshop_ui.py tests/test_upgrades.py tests/test_backups.py -k "not junction"` passed 34, one Windows junction deferred. `.\.venv\Scripts\python.exe -m pytest -q --tb=short tests/test_mvp.py -x -o faulthandler_timeout=12` passed twice in 4.71 s with hidden Qt windows.
- The offline walkthrough in Light and Dark created a disposable library and product, chose a photo cover and two production files, restarted, searched, filtered and copied to a substitute Desktop. It entered +5 and −2, saved an estimate, alternate cost and sale price, backed up, restored alongside the original, restarted and compared both library roots, identifiers, views, metadata, theme, stock history, prices, files, cover and source hashes.
- Next, review failure paths and UI sizing, run the full native suites including both new junction and restart paths, record actual limitations and finish the guide. No Phase 5 work.

## 2026-12-21 · First full Phase 4 Windows run and screen review

- Refreshed both project environments offline with `$env:TMPDIR = (New-Item -ItemType Directory -Force -Path .tools\build-temp).FullName; foreach ($python in '.\.venv\Scripts\python.exe','.\.tools\verify\Scripts\python.exe') { & $python -m pip install -q --no-cache-dir --no-index --no-build-isolation --no-deps -e .; if ($LASTEXITCODE -ne 0) { exit 1 }; & $python -c "from importlib.metadata import version;print(version('makerhub'))" }`. Both reported 0.4.0. No new packages.
- `$env:MAKERHUB_DESKTOP_TEST='1'; .\.venv\Scripts\python.exe -m pip check && .\.venv\Scripts\python.exe -m pytest -q --tb=short` reported no broken requirements, 131 passed and 1 failure in 22.04 s. The transaction trace helper lacked the new isolated connection keyword. Updated `tests/test_libraries.py` to forward it. `.\.venv\Scripts\python.exe -m pytest -q --tb=short tests/test_libraries.py::test_explicit_transactions` passed (1). Both NTFS path and restore tests ran.
- Inspected Qt grabs of the MVP dialogs in memory with synthetic fixtures using `pytest.main(["-q","-s","tests/test_mvp.py","-k",theme])` via the project interpreter. Three passes, one selected case each, with a pytest-qt import-order warning from the inspection harness. Long paths obscured their final names, the stock selector clipped and the quantity label showed a literal mnemonic. Next, fix those display issues and verify staged output before switching.

## 2026-12-21 · Verified target bytes, location transaction and reviewed dialogs

- Updated `ui/{stock,inventory,costs,recovery}.py` to fit the stock selector, show initial guidance, correct singular counts and show both ends of review paths. Rechecked a captured restore preview in the Qt harness.
- Updated `domain/backup.py`, `storage/{archive,backups}.py` and `integrations/publication.py`. Staging now reopens and hashes all destination payloads before a non-replacing rename by Windows directory handle. `.\.venv\Scripts\python.exe -m pytest -q --tb=short tests/test_backups.py tests/test_mvp.py -k "not junction" -x` passed 22, one deferred.
- Updated `storage/inventory.py`, `services/workshop.py` and `tests/{test_backups,test_workshop}.py`. New locations and their product preferences save together. `.\.venv\Scripts\python.exe -m pytest -q --tb=short tests/test_backups.py tests/test_workshop.py tests/test_workshop_ui.py -k "not junction"` passed 31, one deferred. Verified rollback, corrupt staged payload rejection, late destination creation and reduced package limits.
- Next, verify startup restore in the UI, scaling and full suites, then update documentation and review the diff.

## 2026-12-21 · Chooser recovery and scaling

- Extended `tests/test_mvp.py` with restore from Settings when no library is active. `.\.venv\Scripts\python.exe -m pytest -q --tb=short tests/test_mvp.py -k without_active -x` passed once. Verified that cancellation created nothing, the unselected theme stayed local and restore never probed the existing external target.
- `$env:QT_ENABLE_HIGHDPI_SCALING='0'; foreach ($factor in '1','1.5','2') { $env:QT_SCALE_FACTOR=$factor; .\.venv\Scripts\python.exe -m pytest -q tests/test_ui.py tests/test_catalog_ui.py tests/test_file_ui.py tests/test_upgrades.py tests/test_workshop_ui.py tests/test_mvp.py --tb=short; if ($LASTEXITCODE -ne 0) { exit 1 } }` passed all 25 tests at each of three simulated scales in 16.06 s, 15.66 s and 15.88 s. These are native Qt scale overrides, separate from a physical mixed-monitor or Narrator check.
- Next, collect both full native runs, check timing on disposable fixtures and finish the review notes.

## 2026-12-21 · Native Windows MVP verification

- `$env:MAKERHUB_DESKTOP_TEST='1'; .\.venv\Scripts\python.exe -m pip check && .\.venv\Scripts\python.exe -m pytest -q && .\.tools\verify\Scripts\python.exe -m pip check && .\.tools\verify\Scripts\python.exe -m pytest -q` found no broken requirements in either environment. All 135 tests passed in each, 21.34 s and 21.41 s respectively. No skips. Both used the Windows Qt platform with visible test windows. This included every previously deferred junction and alias case, the two full Light and Dark walkthroughs, empty-startup recovery and the transaction trace.
- No application files changed after this run. Remaining work is optional timing evidence on temporary data, review documentation and final Git checks. No system install, real library, cloud, printer, machine, real Desktop or external file handler involved.

## 2026-12-21 · Phase 4 timing, documentation and final handoff

**Acceptance** · MakerHub 0.4.0 implements INV-01, COST-01, BACK-01 and the remaining LIB-02 stock filter. The full offline scenario passed on the Windows development host in both themes. No Phase 5 work.

| Check | Result |
|---|---|
| Inventory | Opening 5 and using 2 left 3. Location and total checks refused underflow and overflow. Reversal restored 5 once. Posting retries were idempotent and changed requests were refused. Tested zero threshold, archive, rollback and posting history. |
| Costs | 150 g at 400/kg, 90 minutes of wear and energy, labor and extras yielded 114.50 CZK for four units, 28.63 each. Manual 26.00 retained the estimate. Tested unit conversion, missing inputs, known zero, all-inclusive rate, optional sale price, duplication and currency lock. |
| Recovery | Verified the SQLite snapshot, all managed history including hidden photos, file hashes, theme and views. Excluded external bytes. Tested changed or damaged archives, traversal, junctions, insufficient space, interrupted imports and settings, safety failure and separate activation of both copies. |
| Complete MVP | Product, chosen cover, two selected production files, restart, combined search and filter, redirected Desktop copy, stock and prices, safety backup, restore, second restart and source hash comparison passed. Full suite passed 135/135 in each environment with no skips. All 25 scale cases passed at each of three factors. |

**Additional checks** · `.\.venv\Scripts\python.exe -m pytest -q -s tests/benchmark_catalog.py tests/benchmark_backup.py` passed both measurements in 4.56 s. From 10,000 synthetic products, queries returning 120 rows across two pages took 30.9 ms median and 34.1 ms p95 over 30 warmed runs. With 16 managed revisions totaling 64 MiB, backup and verification took 0.23 s, preview 0.06 s and restore including safety and switch 1.16 s. These are local service timings on synthetic data. Repeated the exact temporary chooser startup check recorded in the Phase 3 final handoff. Output `entry ['Create library'] exit 0`.

**Files** · 48 changed since `d7c3472`, including 20 additions. No baseline file removed.

- `src/makerhub/` · `app.py`, `domain/{backup,catalog,costing,inventory}.py`, `integrations/publication.py`, `services/{backups,catalog,library,workshop}.py`.
- Persistence · `storage/{archive,backups,catalog,costing,database,inspection,inventory,libraries,profile}.py`, `storage/migrations/versions/0004_mvp.py`.
- Qt · `ui/{browser,costs,detail,graphics,inventory,pages,product_form,product_views,recovery,stock,window}.py`.
- Tests · `tests/benchmark_backup.py`, `tests/test_{backups,libraries,mvp,upgrades,workshop,workshop_ui}.py`.
- Project · `pyproject.toml`, `README.md`, `PROGRESS.md` and all seven documents under `docs/`. The guide covers the sample calculation, backup privacy, upgrades and switching back.

**Review** · Reviewed `git -c core.autocrlf=false diff --unified=0 -- src tests pyproject.toml`, new files and documentation. `git -c core.autocrlf=false diff --check` and `git -c core.autocrlf=false diff --no-index --check -- /dev/null <file>` found no whitespace issues. Local document references resolved. `git status --short --branch --untracked-files=all`, `git diff --cached --stat`, `git log -1 --oneline`, `git rev-list --count HEAD` and `git remote -v` confirmed one local commit, no staging and no remote.

**Limitations and next action** · No known acceptance blocker. Package v1 begins at schema `0004_mvp`. Existing library folders use the upgrade path. The code accepts three-letter currency codes with user-selected precision. It makes no currency lookup. Unencrypted backups include business data and external paths. Keep separate copies of linked files. Validation runs on a private read-only snapshot in the app worker. Use trusted packages. Preserve any interrupted transfer remnants for inspection.

Windows tests used private fixtures with substituted Desktop and file pickers. Actual cloud sync, removable media, live Desktop and external handlers, physical power loss, maximum-size packages, 50,000-revision/UI-stall budgets, Narrator, mixed physical monitors and a fresh Python-free install were not exercised. Release packaging remains a later milestone.

Suggested commit if later authorized · `feat: complete inventory, batch costing and verified local recovery`. Wait for owner feedback and explicit Phase 5 authorization. The future viewer choice remains D9.

## 2026-12-21 · Phase 5 intake and local MVP commit

- Reviewed the project instructions, design and progress log, all milestone prompts and the Phase 4 diff. Confirmed the handoff's 28 modified files and 20 additions. `git status --short --branch --untracked-files=all`, `git diff --cached --stat`, `git -c core.autocrlf=false diff --check`, `git -c core.autocrlf=false diff --stat` and per-addition `git -c core.autocrlf=false diff --no-index --stat -- /dev/null <file>` showed only expected files. `git add -- PROGRESS.md README.md docs pyproject.toml src/makerhub tests && git diff --cached --check && git diff --cached --shortstat` passed with Windows line-ending notices.
- `git commit -m "feat: complete inventory, batch costing and verified local recovery" && git log -2 --oneline && git status --short --branch && git remote -v` created `82178a7` on master, 48 files, 3,923 insertions and 83 deletions. The tree was clean afterward. No remotes or publication. Updated this log, `docs/DECISIONS.md` and `docs/ROADMAP.md` after the commit.
- `.\.venv\Scripts\python.exe -m pip check` reported no broken requirements. Windows 11 x64 on the test PC, CPython 3.14.11 and PySide6 6.12.1. Qt OpenGL widgets, Qt Quick Widgets and Qt Quick 3D are present. No NumPy, trimesh, VTK, PyVista or PyInstaller in the app environment.
- Next, run an isolated viewer compatibility spike with synthetic inputs. Report Windows wheel, event-loop, graphics, startup, memory, packaging and fallback evidence. D9 and optional 3MF remain undecided. No viewer implementation yet.

## 2026-12-21 · Phase 5 · Isolated dependency and graphics check

- Only ignored scratch files under `.tools\phase5-spike` and this log changed in this step. Two throwaway environments use the locked Windows runtime. No changes to MakerHub code, package pins or data. Exact setup commands, in order
  - `.\.venv\Scripts\python.exe -m venv --without-pip .\.tools\phase5-spike\env && .\.venv\Scripts\python.exe -m pip --python .\.tools\phase5-spike\env\Scripts\python.exe --disable-pip-version-check install -q --no-index --find-links .tools\wheels --require-hashes -r requirements/runtime.txt`
  - `.\.venv\Scripts\python.exe -m pip --python .\.tools\phase5-spike\env\Scripts\python.exe --disable-pip-version-check install --no-compile --no-cache-dir --only-binary=:all: --report .\.tools\phase5-spike\light.json numpy trimesh pyinstaller`
  - `.\.venv\Scripts\python.exe -m venv --without-pip .\.tools\phase5-spike\vtk-env && .\.venv\Scripts\python.exe -m pip --python .\.tools\phase5-spike\vtk-env\Scripts\python.exe --disable-pip-version-check install -q --no-index --find-links .tools\wheels --require-hashes -r requirements/runtime.txt`
  - `.\.venv\Scripts\python.exe -m pip --python .\.tools\phase5-spike\vtk-env\Scripts\python.exe --disable-pip-version-check install --no-compile --no-cache-dir --only-binary=:all: --report .\.tools\phase5-spike\heavy.json numpy==2.5.5 trimesh==5.2.6 pyinstaller==6.22.3 pyvista pyvistaqt vtk`
- `.\.venv\Scripts\python.exe -m pip --python .\.tools\phase5-spike\env\Scripts\python.exe --disable-pip-version-check check; .\.venv\Scripts\python.exe -m pip --python .\.tools\phase5-spike\vtk-env\Scripts\python.exe --disable-pip-version-check check; .\.tools\phase5-spike\env\Scripts\python.exe .\.tools\phase5-spike\mesh.py; git status --short --branch` reported no dependency errors in either environment. The local `mesh.py` assertions passed on generated one-triangle binary STL, ASCII STL and OBJ bytes with material lookup disabled. Both environments loaded NumPy 2.5.5 and trimesh 5.2.6. Only the second added PyVista 0.49.3, PyVistaQt 0.14.2 and VTK 9.7.3. PyInstaller 6.22.3 is a comparison tool only.
- `.\.venv\Scripts\python.exe .\.tools\phase5-spike\run.py 1 base/source light/source light/offscreen heavy/source` passed all four temporary-profile checks on Windows. The Qt widget and PyVistaQt probes drew the expected color and processed 22 timer callbacks each. The offscreen Qt run had no OpenGL context and drew the sample with a CPU image. These are isolated compatibility checks, not VIEW-01 acceptance tests. Packaging and repeat measurements are next. No renderer adopted.

## 2026-12-21 · Phase 5 · Packaging, fallback and D9 recommendation

- `.\.venv\Scripts\python.exe .\.tools\phase5-spike\run.py 1 light/build heavy/build` built two standalone one-folder probes inside the ignored scratch area. Qt took 64.81 s and occupied 170.6 MiB. PyVistaQt took 103.07 s and occupied 480.9 MiB. Neither was a MakerHub build. Reading both pip reports required explicit UTF-8 after a default Windows code page error. `.\.tools\phase5-spike\env\Scripts\python.exe -c "import json,pathlib;root=pathlib.Path('.tools/phase5-spike'); a,b=({i['metadata']['name'] for i in json.loads((root/(n+'.json')).read_text(encoding='utf-8'))['install']} for n in ('light','heavy')); print(len(a),len(b),sorted(b-a))"` found 9 and 38 installations including the common packaging tools, a difference of 29 packages.
- `$env:MAKERHUB_DESKTOP_TEST='1'; .\.venv\Scripts\python.exe -m pip check && .\.venv\Scripts\python.exe -m pytest -q` reported no dependency problems and **135 passed in 27.31 s**, no skips. This verifies the accepted MVP on the native Windows platform in temporary test libraries.
- `.\.venv\Scripts\python.exe .\.tools\phase5-spike\run.py 1 light/bundle light/bundle-offscreen`, `.\.venv\Scripts\python.exe .\.tools\phase5-spike\run.py 1 guard/offscreen` and `.\.venv\Scripts\python.exe .\.tools\phase5-spike\run.py 1 heavy/bundle` all passed. Both bundles drew the expected color on Windows. The Qt bundle also drew the CPU image offscreen. With no Qt context the guarded PyVista environment skipped VTK entirely and used the same CPU fallback.
- `.\.venv\Scripts\python.exe .\.tools\phase5-spike\run.py 3 base/source light/source light/offscreen heavy/source` passed 12 of 12 cases. Median first Qt timer event and peak working set were 233 ms and 54.2 MiB for a blank widget, 709 ms and 213.5 MiB for Qt OpenGL, 330 ms and 78.8 MiB for Qt CPU offscreen, 1,840 ms and 357.3 MiB for PyVistaQt. All processed 21–22 timer events. No clean-machine run or physical GPU failure simulation.
- Presented the D9 recommendation to the owner before implementation. Prefer Qt OpenGL with NumPy and trimesh, static CPU fallback and a separate decision to defer 3MF previews. Next, finish the comparison record and obtain the viewer and format decisions. No Phase 5 dependencies adopted.

## 2026-12-21 · Phase 5 · Owner decision checkpoint

- Updated `README.md`, `docs/ARCHITECTURE.md`, `docs/DECISIONS.md`, `docs/ROADMAP.md` and this handoff. Added [docs/VIEWER.md](docs/VIEWER.md) with the two options, independent 3MF recommendation, measured results, limitations and the implementation and test plan. Reviewed Qt, PyVistaQt, trimesh, 3MF and PyInstaller documentation linked there.
- After checking the scratch paths and confirming there were no reparse points, removed only this experiment's two test environments, temporary build directories and bytecode under `.tools\phase5-spike` (about 2.5 GiB). Local probe scripts, install reports and build logs are retained outside Git. Repeat the setup commands before rerunning these probes.
- `.\.venv\Scripts\python.exe -c "from pathlib import Path; import re; docs=[Path(x) for x in ('README.md','PROGRESS.md','docs/ROADMAP.md','docs/DECISIONS.md','docs/ARCHITECTURE.md','docs/VIEWER.md')]; refs=[d.parent/link.split('#')[0] for d in docs for link in re.findall(r'\]\(([^)]+)\)', d.read_text(encoding='utf-8')) if not link.startswith(('https://','http://','#'))]; missing=[str(ref) for ref in refs if not ref.exists()]; print(len(refs),'relative file references, missing',missing); assert not missing"` found all 86 relative file references and all 87 after adding this checkpoint. `.\.venv\Scripts\python.exe -c "from importlib.util import find_spec; print([m for m in ['numpy','trimesh','pyvista','vtk','PyInstaller'] if find_spec(m)])"; git diff --exit-code 82178a7 -- pyproject.toml requirements src tests` printed an empty module list and no source, test or dependency changes against the approved commit.
- Reviewed the diff and new file. `git -c core.autocrlf=false diff --check; git status --short --branch --untracked-files=all; git diff --cached --stat; git log -2 --oneline; git remote -v; git -c core.autocrlf=false diff --stat; git -c core.autocrlf=false diff --no-index --check -- /dev/null docs/VIEWER.md; if ($LASTEXITCODE -eq 1) {exit 0}` confirmed no whitespace issues, nothing staged and no remotes. Only the six documentation files above are pending. Suggested documentation-only commit if requested · `docs: record Windows viewer comparison and D9 options`.
- **Awaiting the owner's D9 viewer choice and separate 3MF answer.** No new app feature or acceptance claim yet. After approval, record the choices, implement and test VIEW-01 as described in the comparison. Verify real interactions, cover precedence, input limits, cancellation and fallback in MakerHub. Stop before Phase 6.

## 2026-12-21 · Phase 5 · D9 and embedded 3MF images approved

- The owner selected Qt OpenGL, NumPy and trimesh with CPU thumbnails, then approved using the designated embedded 3MF image or first available plate ahead of generated STL/OBJ covers. User photos retain priority. Confirmed Bambu Studio and 3MF package conventions in [viewer notes](docs/VIEWER.md). No full 3MF rendering. Updated decisions, roadmap, architecture, requirements, viewer notes, README and the current handoff.
- Pinned the two approved wheels from the probe reports in `requirements/runtime.txt` and `pyproject.toml`, bumped package and backup writer version to 0.5.0, kept schema 0004. `.\.venv\Scripts\python.exe -m pip --disable-pip-version-check download --only-binary=:all: --dest .tools\wheels --find-links .tools\wheels --require-hashes -r requirements/runtime.txt --no-deps --no-cache-dir -q` succeeded. Both offline installs and dependency checks passed
  - `$env:TMPDIR=(Resolve-Path .tools\build-temp).Path; .\.venv\Scripts\python.exe -m pip install --no-index --find-links .tools\wheels --require-hashes -r requirements/development.txt -q && .\.venv\Scripts\python.exe -m pip install --no-index --no-build-isolation --no-deps -e . -q && .\.venv\Scripts\python.exe -m pip check`
  - `$env:TMPDIR=(Resolve-Path .tools\build-temp).Path; .\.tools\verify\Scripts\python.exe -m pip install --no-index --find-links .tools\wheels --require-hashes -r requirements/development.txt -q && .\.tools\verify\Scripts\python.exe -m pip install --no-index --no-build-isolation --no-deps -e . -q && .\.tools\verify\Scripts\python.exe -m pip check`
- `.\.venv\Scripts\python.exe -I -c "import makerhub, numpy,trimesh;print(makerhub.__file__,numpy.__version__, trimesh.__version__)"` resolved the local editable project, NumPy 2.5.5 and trimesh 5.2.6. Next, implement bounded isolated processing, disposable cache and cover selection before UI work. No new UI tested yet.

## 2026-12-21 · Phase 5 · Preview pipeline integrated

- Added `domain/previews.py`, worker, process supervision, mesh, raster and plate image modules in `integrations`, `storage/preview_files.py` and `services/previews.py`. Wired product file presence and active lookups through catalog, attachments and library composition without a database change. All model reads and thumbnail cache hits require the current size and SHA-256. A restricted Windows job processes in-memory input with a 1 GiB limit and 15 s timeout. Cache additions stop at 256 MiB.
- `.\.venv\Scripts\python.exe -c "import subprocess,sys; p=subprocess.run([sys.executable,'-I','-m','makerhub.integrations.preview_worker','OBJ','view'],input=b'v 0 0 0\nv 1 0 0\nv 1 1 0\nf 1 2 3\n',capture_output=True,timeout=12);print(p.returncode,len(p.stdout),p.stdout[:16],p.stderr[:100]); assert p.returncode==0 and len(p.stdout)==76+int.from_bytes(p.stdout[:4],'little')"` returned exit 0 and a valid PNG frame plus 72 bytes of geometry. Further service, process, cache and malformed input tests remain. Next, test these layers and add the interactive viewer, asynchronous automatic covers and cancellation.

## 2026-12-21 · Phase 5 · Cover selection and first regression checks

- `.\.venv\Scripts\python.exe -m pytest -q tests/test_previews.py` passed **19 tests in 8.34 s** with no skips. `tests/test_previews.py` covers both STL encodings, OBJ, embedded 3MF images and missing parts, priority, cache integrity, source changes, invalid geometry, limits, timeout and lazy startup.
- Updated `ui/jobs.py`, `browser.py`, `detail.py`, `gallery.py` and `product_views.py` for low-priority automatic previews that yield to commands, cancel on navigation and ignore stale results. `$env:MAKERHUB_DESKTOP_TEST='1'; .\.venv\Scripts\python.exe -m pytest -q tests/test_catalog_ui.py tests/test_file_ui.py tests/test_mvp.py` passed **11 tests in 10.41 s** on native Windows with no skips.
- Added the lazy `ui/model_canvas.py` OpenGL surface and camera. Next, add the file preview dialog, verify keyboard and pointer actions, fallback and native frame capture. Full suite and documentation still pending.

## 2026-12-21 · Phase 5 · Native viewer and layout checks

- Added `ui/preview.py`, completed the OpenGL canvas, and wired `ui/attachments.py` and `ui/jobs.py` for Preview, static fallback, placeholders and cancellable reads. `tests/test_preview_ui.py` checks the grid and overview, Files command, 3MF static view, cancellation, navigation, native rendering and simulated loss in both themes. `$env:MAKERHUB_DESKTOP_TEST='1'; .\.venv\Scripts\python.exe -m pytest -q tests/test_preview_ui.py -x` passed **6 tests in 6.45 s** on Windows. The native tests checked actual framebuffer differences after rotation and equality after reset.
- Added `tests/benchmark_preview.py`. `.\.venv\Scripts\python.exe -m pytest -q -s tests/benchmark_preview.py tests/benchmark_catalog.py` passed **2 in 3.59 s**. A generated 327,680-triangle binary STL took 907 ms for its first cover, 41 ms on verified cache hit and 975 ms to prepare interactive data. Catalog lookup over 10,000 products returned 120 results in two pages, 29.9 ms median and 31.1 ms p95 on 30 warmed runs.
- `.\.venv\Scripts\python.exe .\.tools\phase5-spike\visual.py` opened and closed an isolated library with a synthetic 2,880-triangle gear. Inspected Overview, Files and the light and dark viewer captures at 150% scaling. The model was fully visible and controls fit without clipping. Only generated window captures and the local helper live under the ignored experiment folder.
- `$env:MAKERHUB_DESKTOP_TEST='1'; .\.venv\Scripts\python.exe -m pip check && .\.venv\Scripts\python.exe -m pytest -q` passed **160 tests in 33.51 s**, no skips or dependency conflicts. `$env:QT_QPA_PLATFORM='offscreen'; .\.venv\Scripts\python.exe -m pytest -q -rs tests/test_preview_ui.py tests/test_previews.py` passed **23 in 11.79 s** and skipped only the two native graphics checks already passed on Windows. Next, check edge cases, update the user guide and verify a second installation and the final diff.

## 2026-12-21 · Phase 5 · Acceptance and handoff

- Final refinements include high-DPI detail images, a 20 s automatic selection budget, a distinct 3MF limit message and support for ordinary XML comments. Extended `tests/test_previews.py` and `tests/test_preview_ui.py` for mid-process cancellation, bounded automatic work, restart after cache loss, Bambu-style root relationships with missing images and Enter activation. Updated `README.md`, `docs/ARCHITECTURE.md`, `DECISIONS.md`, `REQUIREMENTS.md`, `ROADMAP.md`, `SCHEMA.md`, `STORAGE.md`, `UI.md` and new `VIEWER.md` with the approved choices, operating limits, test walkthrough and future packaging caveat.
- `$env:QT_SCALE_FACTOR='1.25'; $env:MAKERHUB_DESKTOP_TEST='1'; .\.venv\Scripts\python.exe -m pytest -q tests/test_preview_ui.py tests/test_previews.py` passed **28 tests in 13.81 s** with no skips. `$env:TMPDIR=(Resolve-Path .tools\build-temp).Path; .\.venv\Scripts\python.exe -m venv .tools\phase5-spike\clean && .\.tools\phase5-spike\clean\Scripts\python.exe -m pip install --no-index --find-links .tools\wheels --require-hashes -r requirements/development.txt -q && .\.tools\phase5-spike\clean\Scripts\python.exe -m pip install --no-index --no-build-isolation --no-deps . -q && .\.tools\phase5-spike\clean\Scripts\python.exe -m pip check && .\.tools\phase5-spike\clean\Scripts\python.exe -I -c "import makerhub,importlib.metadata as m;print(makerhub.__file__,m.version('makerhub'))"` created a new offline environment with a regular installation of MakerHub 0.5.0 from the project and hash-checked dependencies. Confirmed imports from its site-packages directory.
- `$env:MAKERHUB_DESKTOP_TEST='1'; .\.tools\phase5-spike\clean\Scripts\python.exe -m pytest -q && .\.venv\Scripts\python.exe -m pip check && .\.venv\Scripts\python.exe -m pytest -q` passed **163 tests in 34.67 s** on the fresh installation and **163 in 34.32 s** on the prepared editable installation. Both ran native Windows tests with no skips. No dependency conflicts. After checking paths and reparse points, removed only the test environment `.tools\phase5-spike\clean`. To repeat the fresh check run the setup command above first. `.\.venv\Scripts\python.exe -m makerhub --help; .\.venv\Scripts\python.exe -m pip check; .\.venv\Scripts\python.exe -I -c "from importlib.metadata import version;print([(p,version(p)) for p in ('makerhub','numpy','trimesh')])"` verified the app entry point, no broken dependencies and versions 0.5.0, 2.5.5 and 5.2.6 in the prepared environment.
- **VIEW-01 met** on this machine. Generated binary and text STL, geometry-only OBJ and embedded 3MF previews, photo precedence, immutable source and revision checks, disposable caching, missing files, placeholders, read limits, timeout and cancellation are covered. Native controls include keyboard and pointer rotate, pan, zoom, fit and reset. The fallback stays usable on simulated graphics failure.
- **Limitations.** Used synthetic Bambu-style fixtures, no personal projects. The saved 3MF image may show one plate. No 3MF geometry or OBJ materials. A second GPU, physical graphics outage, separate clean PC and packaged MakerHub release were not tested. No schema change. Review the initial limits with representative files. No Phase 6 work.
- Reviewed tracked and new files using `git -c core.autocrlf=false diff -U1 -- src pyproject.toml requirements`, `git -c core.autocrlf=false diff --check`, `git ls-files --others --exclude-standard`, per-addition `git -c core.autocrlf=false diff --no-index --check -- /dev/null <file>` and `--shortstat`, `git status --short --branch --untracked-files=all`, `git diff --cached --stat`, `git log -2 --oneline` and `git remote -v`. Expected 23 modified files and 14 additions. No whitespace errors, staged changes or remotes. `.\.venv\Scripts\python.exe -c "from pathlib import Path; import re; docs=[Path('README.md'),Path('PROGRESS.md'),*Path('docs').glob('*.md')]; refs=[d.parent/link.split('#')[0] for d in docs for link in re.findall(r'\]\(([^)]+)\)',d.read_text(encoding='utf-8')) if not link.startswith(('https://','http://','#'))];missing=[str(ref) for ref in refs if not ref.exists()];print(len(refs),'relative file references, missing',missing);assert not missing"` checked relative documentation links.
- Suggested next commit if authorized · `feat: add interactive STL and OBJ previews and embedded 3MF covers`. Await the owner's Phase 5 review. Do not start Phase 6 or resolve D10 without owner input.

## 2026-12-21 · Phase 5 · Owner-supplied sample intake

- The owner authorized read-only testing of one Desktop sample folder and requested local project copies. No Phase 6 work, application feature expansion, commit or publication. Reviewed AGENTS, the Phase 5 prompt, existing documentation and log. `git status --short --branch --untracked-files=all` and `git log -2 --oneline` confirm the prior 37 pending paths on top of `82178a7`. No intervening code changes.
- Read-only PowerShell inventory with `Get-ChildItem -LiteralPath <approved folder> -Force -Recurse`, `Measure-Object -Property Length -Sum`, `Group-Object -Property Extension` and an attributes check found 117 files, 2,070,722,537 bytes, 11 extensions, no reparse points. Three 3MF projects, no STL or OBJ. `git check-ignore -v .tools/phase5-validation/samples/sentinel.3mf` confirmed the existing ignore rule. `.\.venv\Scripts\python.exe -m pip check` passed.
- Next, create a verified copy under the ignored `.tools/phase5-validation/samples` and test it using temporary profiles and libraries outside the project. Keep paths, personal file names, raw data, screenshots and file hashes out of tracked documentation.

## 2026-12-21 · Phase 5 · Verified copies and real 3MF thumbnails

- Local validation helpers and data are under Git-ignored `.tools/phase5-validation`. `.\.venv\Scripts\python.exe .\.tools\phase5-validation\intake.py copy "<approved Desktop sample folder>"` wrote new files only, verified relative paths, lengths and SHA-256 for 117 files (2,070,722,537 bytes) and found 116 unique payloads. One pair of SVGs shares bytes. Retained both names. No project filter or dependency changes.
- `.\.venv\Scripts\python.exe .\.tools\phase5-validation\plates.py` ran the normal worker and compared each output PNG with the declared package image. All three matched. Two designated 240 × 240 project pictures and one 512 × 512 first plate. The packages contained numbered thumbnails for one, two and three plates respectively. Visually inspected the three local preview images. No package extraction, machine file execution or external viewer.
- Next, validate managed import, identity and hierarchy on export, cache rebuilding and native UI behavior with the copies. Confirm original hashes again after all checks.

## 2026-12-21 · Phase 5 · Full sample round trip

- `.\.venv\Scripts\python.exe -X utf8 -u .\.tools\phase5-validation\workflow.py` passed in a disposable library using nine test products (three individual FDM projects, three SLA batches and three laser folders). Reviewed all 117 in 1.569 s and committed managed copies in 5.062 s. One duplicate warning, zero skipped. A second review marked all 117 duplicates. Czech query checks passed. All files were Ready, 1.302 s for the state checks.
- Real 3MF automatic images and explicit previews matched the worker comparison. 114 other attachments returned the expected unsupported result. Adding the two JPEGs via Images, pinning and removing them restored the correct automatic cover. Attaching JPEGs as files alone does not populate Images. The application labeled 62 files Other. No external viewers, printers, lasers or shell open actions.
- Exported all 117 to disposable paths and compared hashes and relative names, 7.5 s. A separate test with two CTBs marked production-ready exported only those two, leaving the project source out. Reopened nine products, created a verified temporary backup (2,073,410,496 bytes, 4.097 s), inspected and restored into a separate folder (5.829 s). All 117 current files reverified. All three cover caches regenerated and all nine cover states matched. Temporary library, exports, profile and package were removed by the harness.
- `.\.venv\Scripts\python.exe -X utf8 -c "import collections,json,pathlib;rows=json.loads(pathlib.Path('.tools/phase5-validation/manifest.json').read_text(encoding='utf8')); d=collections.defaultdict(list); [d[pathlib.Path(k).name.casefold()].append(v[1]) for k,v in rows.items() if v]; print(len(d),'different names,',sum(len(v)==2 for v in d.values()),'twice,',sum(len(set(v))>1 for v in d.values()),'different contents under same name');print(collections.Counter((k.split('/')[0],len(k.split('/'))) for k,v in rows.items() if v))"` found 89 distinct filenames and 28 same-name pairs with different contents. Next, check visibility of folder names, responsiveness, previews and link behavior on native Windows. No application changes.

## 2026-12-21 · Phase 5 · Native Windows validation

- `.\.venv\Scripts\python.exe -X utf8 -u .\.tools\phase5-validation\native.py` used the standard app, supplied copied paths at the file picker boundary, drove review, managed import and Preview in Qt, then closed the temporary windows and removed the disposable library. The first run failed the third raw pixel comparison because Qt premultiplied transparent pixels. The corrected helper compared both images as ARGB32 premultiplied. All three native images matched, including the transparent one. No app change.
- Nine imports, 117 files. Three 3MF previews, three overview covers and all three grid/table icons worked. Verified CTB, LightBurn and SVG placeholders with copying enabled and external opening disabled. Largest batch by bytes took 3.72 s including review and UI delay, with 119 timer callbacks. Observed maximum 47 ms between recorded callbacks over all imports on this machine.
- The 28 same-name pairs have indistinguishable table values. The selected path and multi-file copy retain the correct folder. The 62 generic labels span CTB, CHITUBOX, LightBurn, AI and CDR. Results are findings only.
- **Observed defect.** After changing a temporary linked duplicate, Files reported Changed and Overview removed the cover. The grid retained the old image after closing unchanged product details until the catalog reloaded. Next, isolate the affected actions and verify the copy guard, run the regression suite and perform the final original/copy comparison.

## 2026-12-21 · Phase 5 · Validation findings and review gate

- The owner confirmed that a recognizable image is sufficient. Keep the saved project photos and accept the first plate when appropriate. Exact pixel similarity is not an acceptance requirement. Added results, limitations, workarounds and proposals to `docs/VIEWER.md` and updated this handoff. No application, schema, project filter or dependency changes in the validation pass.
- `.\.venv\Scripts\python.exe -X utf8 -u .\.tools\phase5-validation\links.py` reproduced the stale catalog image with a same-size modification and a missing target. Used disposable duplicates only. Both Files state and explicit preview correctly rejected each invalid source. Previously prepared copy requests failed, new plans skipped the file and neither wrote any output. The old grid image and table icon remained after closing details. Entering a search and clearing it removed them in both cases. This case is outside the automated suite. Recommend a targeted refresh and regression tests before Phase 6.
- `$env:MAKERHUB_DESKTOP_TEST='1'; .\.venv\Scripts\python.exe -m pip check && .\.venv\Scripts\python.exe -m pytest -q -rs` found no dependency conflicts and passed **163 tests in 36.79 s** on native Windows. No skips. STL/OBJ used synthetic fixtures. Testing covers this PC and the provided samples, not a second GPU, physical manufacturing equipment or real printing.
- `.\.venv\Scripts\python.exe .\.tools\phase5-validation\intake.py verify "<approved Desktop sample folder>"` verified all 117 originals against the initial path, length, last-write time and SHA-256 inventory. The 117 project copies matched source file names, sizes and hashes. The local copies remain at `.tools/phase5-validation/samples` as requested. The manifest, screenshots and scripts stay outside Git. Only use the helper scripts in the original workspace. The copy step refuses an existing sample directory.
- Reviewed the validation changes and ran `git -c core.autocrlf=false diff --check`, `git -c core.autocrlf=false diff --no-index --check -- /dev/null <each addition>`, `git status --short --branch --untracked-files=all`, `git check-ignore -v .tools/phase5-validation/manifest.json`, `git ls-files -- .tools/phase5-validation`, `git diff --cached --stat`, `git log -2 --oneline` and `git remote -v`. Same 37 pending paths as intake, no whitespace issues, tracked sample data, staged changes or remotes. The existing relative-link check passed with 139 references.
- **Stop for owner review.** Suggested commit for the validation notes if authorized · `docs: record real-file preview validation and linked cover refresh issue`. Phase 5 remains uncommitted. No Phase 6 work.

## 2026-12-22 · Phase 5.5 planning

- The owner approved bulk import and workflow improvements for the milestone between viewer review and production. Updated README, this handoff, the requirements, architecture, UI, roadmap and decisions. Added `prompts/05.5-bulk-import.md` with four grouping modes, duplicate handling, photo and role suggestions, SVG previews, recovery and acceptance checks. D13 keeps advanced variants separate. No change to code, schema, dependencies, samples or prior validation work.
- Reviewed the documentation changes against the starting files. `git -c core.autocrlf=false diff --check -- PROGRESS.md README.md docs` and `git -c core.autocrlf=false diff --no-index --check -- /dev/null prompts/05.5-bulk-import.md` reported no whitespace problems. Checked section anchors and ran `.\.venv\Scripts\python.exe -c "import re,pathlib as p;docs=[p.Path('README.md'),p.Path('PROGRESS.md'),p.Path('prompts/05.5-bulk-import.md'),*p.Path('docs').glob('*.md')];refs=[d.parent/x.split('#')[0] for d in docs for x in re.findall(r'\]\(([^)]+)\)',d.read_text(encoding='utf-8')) if not x.startswith(('https://','http://','#'))];missing=[str(f) for f in refs if not f.exists()];print(len(refs),missing);assert not missing"` with no missing file targets. Application tests were not run for documentation-only planning.
- Phase 5 review, including the linked-cover refresh finding, is still pending. Await implementation authorization for 5.5. Suggested commit if authorized · `docs: plan Phase 5.5 bulk import and separate variant decisions`.

## 2026-12-22 · Phase 5.5 · Authorization and intake

- Reviewed the owner’s updated roadmap, numbered prompt, requirements, architecture, decisions, UI, storage and previous validation notes. Keep the three requested Phase 5 refinements and implement IMPORT-01–04 and VIEW-02 with editable category suggestions. D13 and Phase 6 remain out of scope.
- `git status --short --branch --untracked-files=all`, `git log -2 --oneline`, `git -c core.autocrlf=false diff --stat` and `git -c core.autocrlf=false diff --check` show the uncommitted viewer and planning files, including the new prompt. Base is `82178a7`. No whitespace errors. `.\.venv\Scripts\python.exe -m pip check` passed. The installed PySide6 already includes QtSvg with animation controls.
- Updated this handoff, roadmap and decisions. Inspected guarded intake, per-operation file and image journals, commit checks and the SQLite write transactions. Plan to share one transaction per product across product, asset and photo records. No schema or package change needed. Next, fix stale covers and file visibility, then implement grouping, import, safe SVG and the wizard.

## 2026-12-25 · Phase 5.5 · File refinements and SVG worker

- Resumed from the authorization checkpoint. Updated `domain/assets.py`, `ui/attachments.py`, `ui/browser.py` and `storage/asset_files.py` for the five additional format labels, folder lines, refreshed linked covers and empty-folder reporting.
- Added `integrations/svg.py`, extended the isolated worker, supervisor, preview service, type limits and dialog. Rebuild static shapes and local styling only, cap SVG input at 4 MiB, never resolve the known legacy header and forbid images, external references, scripting, entities and animation. Preserve the prior order with SVG last.
- Local read-only worker check over approved copies · `.\.venv\Scripts\python.exe -c "from pathlib import Path;from collections import Counter;from makerhub.integrations.svg import static_svg;from makerhub.integrations.preview_process import process;from makerhub.domain.assets import Meter;exec('counts=Counter()\nfor p in Path(\'.tools/phase5-validation/samples\').rglob(\'*.svg\'):\n try: static_svg(p.read_bytes()); process(p.read_bytes(),\'SVG\',False,Meter()); counts[\'Rendered\']+=1\n except Exception as e: counts[str(e)]+=1\nprint(counts)')"`. The first pass accepted 14. Recognizing the literal CSS type on legacy style elements raised this to **29 of 31**. Two inline raster images remain unsupported. No filter change, dependency or schema change. Next, implement immutable review plans, duplicate checks and recoverable product groups. Regression tests pending.

## 2026-12-25 · Phase 5.5 · Review and safe storage

- Added `domain/imports.py`, `services/imports.py`, `storage/imports.py`, `tests/test_imports.py`. Updated the catalog, gallery, attachments and library wiring plus storage catalog, assets, photos and asset intake. Proposals group bounded snapshots, infer editable categories, detect name and byte matches separately and preserve original paths. Existing journals now surround one SQLite transaction per group. No migration. Unfinished groups refresh their inputs and staging IDs on retry. Interrupted copies remain quarantined on restart.
- `.\.venv\Scripts\python.exe -m pytest -q tests/test_catalog.py tests/test_attachments.py tests/test_gallery.py tests/test_previews.py` · 46 passed, one intake message regression fixed. `.\.venv\Scripts\python.exe -m pytest -q --tb=short tests/test_imports.py tests/test_attachments.py::test_attachment_limits_and_empty_files` · 7 passed, one interrupted retry failure. Test the actual restart path with a fresh scan. `.\.venv\Scripts\python.exe -m pytest -q --tb=short tests/test_imports.py tests/test_attachments.py tests/test_catalog.py tests/test_gallery.py tests/test_previews.py` · first run exposed an obsolete export guard callback, corrected it, **54 passed in 12.80s** on Windows. Includes junctions, storage shortage, cancellation, reimport, transaction failure and restart before and after the joint commit.
- Next, connect Library and the four screens, test duplicate routing, static SVG and UI including responsive large imports. No commit or Phase 6 work.

## 2026-12-25 · Phase 5.5 · Library import workflow

- Added `ui/import_setup.py`, `ui/import_review.py`, `ui/import_wizard.py`, `tests/test_import_ui.py`. Updated `ui/browser.py`, `ui/product_form.py` and `domain/imports.py`. Library Import… / Ctrl+I / local drops open a four-step workflow. Attach files… and Files actions still use direct import. Original paths, role controls, file previews, name/content decisions, selected properties, storage estimates, a confirmation and a per-file receipt are available. Retry only proposes unfinished groups.
- `$env:MAKERHUB_DESKTOP_TEST='1'; .\.venv\Scripts\python.exe -m pytest -q --tb=short -s tests/test_import_ui.py -x` · the initial keyboard check read the name before Qt delivered its edit event. After processing the queued event, **5 passed in 4.48s** on native Windows. Both themes, keyboard edits, merge, exclusion, Back, mixed properties, attachment routing, retry and URL filtering. 300 generated files in one product took 0.40 s to review and 1.81 s to save, with 120 timer events during save.
- Next, verify approved private copies, appearance, SVG rejection, folder export and full regressions. Remaining risk is interaction with very large batches and unsupported preview content. No real library used.

## 2026-12-25 · Phase 5.5 · Private sample and regression checks

- Added `tests/test_svg_and_folders.py` and linked-cover regression cases in `tests/test_import_ui.py`. `$env:MAKERHUB_DESKTOP_TEST='1'; .\.venv\Scripts\python.exe -m pytest -q --tb=short -s tests/test_import_ui.py tests/test_imports.py tests/test_svg_and_folders.py` · **31 passed in 8.19s**, no skips. Generated 28 kerf filename pairs exported under their original relative names, all hashes verified. SVG rejection includes malformed XML, active markup, references, element/depth and byte limits.
- Ran `.\.venv\Scripts\python.exe -X utf8 .tools\phase5-validation\links.py` and `.\.venv\Scripts\python.exe -X utf8 -u .tools\phase5-validation\bulk.py` on native Windows. Both private helpers use disposable libraries, offline profiles and ignored copies only. Both same-size changes and missing 3MF links cleared the grid and table icons on return. Earlier copy plans failed safely. For the 117 files, four wizard selections produced three FDM, three SLA and three laser drafts. 1.29 s total scan, 4.26 s total save excluding operator review. All matched the local manifest, including 68 laser files verified again after export. One pair of identical contents surfaced. Re-scanning all files identified all 117 existing matches. All three 3MF and all three laser groups produced covers, with no generic Other format labels. No changes to owner originals, no filter changes.
- The dark theme showed a faint laser cover. `integrations/svg.py` and `storage/preview_files.py` now give static previews a contrasting background, enhance very thin strokes and invalidate only prior SVG previews. Recheck visually, refine duplicate navigation and finish full-suite verification and documentation.

## 2026-12-25 · Phase 5.5 · Usability and performance

- Updated `ui/import_review.py`, `ui/import_setup.py`, `ui/import_wizard.py`, `ui/browser.py`, `ui/product_form.py`, `domain/imports.py`, `services/imports.py`, library wiring and import tests. Jump between identical inputs, show the matching path, start with a possible preview, allow copy-only drops, suggest existing categories and report which file failed. A group can be cancelled during promotion. Added after-commit acknowledgement, in-group interruption and archived-target coverage.
- `.\.venv\Scripts\python.exe -X utf8 -u .tools\phase5-validation\bulk.py` · repeated the approved private Windows check. All 117 matched again, nine products, six eligible covers, all 68 files from the first group exported correctly. 1.27 s review, 4.69 s save. Visually inspected the light and dark screenshots at 150% scaling. Laser strokes now show on a contrasting background. Samples and captures stay ignored.
- `$env:MAKERHUB_DESKTOP_TEST='1'; .\.venv\Scripts\python.exe -m pytest -q --tb=short -s tests/test_import_ui.py tests/test_imports.py tests/test_svg_and_folders.py -x` · **33 passed in 16.43s**. 300 individual products took 0.42 s review and 7.79 s save with 518 UI timer events. A single folder of 300 took 0.41 s and 1.23 s with 82 timer events. Tiny generated files on this machine, excluding manual time. Further regression cases added since then.
- Set `pyproject.toml` and `domain/backup.py` to 0.5.5. `$env:TMPDIR=(Resolve-Path .tools\build-temp).Path; .\.venv\Scripts\python.exe -m pip install --no-index --no-build-isolation --no-deps -e . -q; if ($LASTEXITCODE -eq 0) { .\.venv\Scripts\python.exe -m pip check; .\.venv\Scripts\python.exe -c "from importlib.metadata import version;print(version('makerhub'))" }` · local editable install refreshed offline, no broken dependencies, version 0.5.5. Full native Windows suite in progress. Next, finish the user walkthrough, inspect results and review the diff.

## 2026-12-25 · Phase 5.5 · Regression suite and walkthrough

- Updated `README.md`, `docs/ARCHITECTURE.md`, `docs/DECISIONS.md`, `docs/REQUIREMENTS.md`, `docs/ROADMAP.md`, `docs/SCHEMA.md`, `docs/STORAGE.md`, `docs/UI.md` and `docs/VIEWER.md` with the four grouping choices, category clues, copy safety, cover priority, limits and recovery. The supplied `prompts/05.5-bulk-import.md` remains intact.
- `$env:MAKERHUB_DESKTOP_TEST='1'; .\.venv\Scripts\python.exe -m pytest -q -rs --tb=short` · first run 198 passed and one test failed because part of the restart test was misplaced in the archived-target test. Restored the test boundaries. `.\.venv\Scripts\python.exe -m pytest -q --tb=short tests/test_imports.py tests/test_import_ui.py tests/test_svg_and_folders.py -x` · **36 passed in 16.38s**. Repeated the full native command · **199 passed in 47.37s**, no skips.
- `.\.venv\Scripts\python.exe -m compileall -q src tests` and `git -c core.autocrlf=false diff --check` clean. Checked new files with `git -c core.autocrlf=false diff --no-index --check -- /dev/null <file>` for each entry in `git ls-files --others --exclude-standard`. All 25 clean. `git check-ignore .tools/phase5-validation/samples .tools/phase5-validation/bulk.py .tools/phase5-validation/bulk-library.png` confirmed private validation data is ignored. Next, complete the handoff and review gate.

## 2026-12-25 · Phase 5.5 · Owner review gate

- **IMPORT-01–04** implemented and exercised. Group by file, whole folder, immediate child or existing ID. Review original paths, metadata suggestions, roles, duplicate choices and gallery copies. Confirm before saving, cancel at safe points and retry unfinished groups. Direct attachments remain available. **VIEW-02** implemented. Repeated the SVG sweep from the file refinements checkpoint after contrast adjustments · 29 rendered and two unsupported out of 31. **VIEW-01** refinements verified for linked cover refresh, kerf folder labels and the five file types.
- No changes to the approved dependency stack, schema or original files. No product variants or production features. The wizard reports exact counts after scanning. If a session ends, unsaved edits are lost. Reopen for recovery and scan again. Suggestions remain editable because file formats can be shared by multiple processes. LightBurn and resin project formats remain attachments without native thumbnails.
- Verification limits · synthetic Windows drop events and direct picker selections, no physical Explorer drag or manual OS picker session. Native light and dark checks at the available display scale. No additional GPU, Narrator, high-contrast, alternate display scale, power-loss hardware or maximum-size batch run. Used generated STL/OBJ fixtures because the sample set has none.
- Reviewed `git -c core.autocrlf=false diff --stat`, transaction and UI changes, new source and test files, local documentation links, `git status --short --branch --untracked-files=all`, `git diff --cached --stat`, `git log -2 --oneline` and `git remote -v`. Branch `master`, 29 modified and 25 untracked files across Phases 5 and 5.5 including the supplied prompt. Nothing staged. Last commit `82178a7`. No remote, commit or push this phase. Private sample copies, test helpers and screenshots remain ignored.
- Proposed local commit · `feat: add offline file previews and recoverable bulk product import`. Wait for owner review and explicit authorization. **Phase 6 has not started.**

## 2026-12-25 · Phases 5 and 5.5 · Owner approval

- The owner accepted both phases, authorized the local commit only, and requested [Phase 6](prompts/06-production.md) with a D10 recommendation before implementation. Stop before Phase 7.
- Rechecked `git status --short --branch --untracked-files=all`, `git -c core.autocrlf=false diff --check`, `git diff --cached --stat`, `git log -2 --oneline` and `git remote -v`. The 54 approved paths matched the reviewed set. No staged work, private inputs or remotes. Updated handoff and approval status in README and the roadmap. The 199-test Windows result above applies to the unchanged application.

## 2026-12-25 · Phase 6 · Planning and D10 recommendation

- Staged only the 54 reviewed files. The first `git add` could not write the index, then the authorized retry succeeded. `git diff --cached --check` clean. `git commit -m "feat: add offline file previews and recoverable bulk product import"` succeeded as `4885467`. `git log -1 --oneline`, `git status --short --branch` and `git remote -v` confirmed a clean local master branch and no remote immediately after the commit.
- Reread the project instructions, [prompt](prompts/06-production.md), handoff and specifications. Inspected quantities, history, immutable costing, the SQLite migration chain, package verification and navigation. The Phase 4 schema constrains posting types and unit dimensions. Extend them through a bundled upgrade, retain historical rows and test a populated prior library, backups and rollbacks.
- Recommended D10 to the owner. Deduct actual inputs including waste, credit good units only, record all-reject costs with no unit cost, block location shortages, freeze history including revision and cost choices, correct jobs by one linked reversal, allow compatible conversions including mL and L. Later sales would snapshot effective costs at sale, cap returns with cumulative rounding, use transaction business dates and encode stable UUIDs in QR. No Phase 7 functionality in this milestone. No Phase 6 code changes yet.

## 2026-12-25 · Phase 6 · Compatibility baseline

- Recorded the [D10 recommendation](docs/DECISIONS.md#d10--production-and-historical-costs) with a 150 g worked example, pending owner choice. No schema, code, dependency or user data changes.
- `.\.venv\Scripts\python.exe -m pytest -q --tb=short tests/test_workshop.py tests/test_upgrades.py tests/test_backups.py` · **37 passed in 5.93s** on Windows in temporary libraries, no skips. `git -c core.autocrlf=false diff --check` clean. Only this log and the decision note follow the approved commit.
- Implementation sequence after D10 · extend the existing migration and package checks including 0.5.5 data. Add material profiles and their location history, machines, versioned recipes with pinned managed revisions, then jobs with confirmation, transactional completion, historical cost sheets and reversal. Connect the product and sidebar views, test conversions, all-reject output, shortage rollback, retries, correction and restore, and run the Windows suite. Stop for owner review before Phase 7.

## 2026-12-25 · Phase 6 · D10 approved

- Owner approved D10 including millilitres and litres for resin. Reread `AGENTS.md`, `prompts/06-production.md`, the progress log and project documentation. `git status --short --branch` showed only the planning entries since `4885467`. Recorded scope in the handoff, decisions, roadmap and requirements.
- Next, migrate the old posting and unit constraints on the guarded copy, preserve historical records and cover earlier backups. No further milestone or commit authorized.

## 2026-12-25 · Phase 6 · Upgrade and previous backups

- Added `storage/migrations/versions/0005_production.py` and `tests/test_production_upgrade.py`. Updated database, library, catalog, backup, archive, inspection and unit code plus upgrade fixtures in `tests/test_libraries.py`, `tests/test_upgrades.py`, `tests/test_workshop.py` and the package version. On the upgrade copy, preserve historical rows while widening the two check constraints. Include mL and L. Restore old packages through verified private staging and compare references and old counts after migration.
- `.\.venv\Scripts\python.exe -m pytest -q --tb=short tests/test_production_upgrade.py tests/test_upgrades.py tests/test_workshop.py -x` · **15 passed in 2.98s**. `.\.venv\Scripts\python.exe -m pytest -q --tb=short tests/test_production_upgrade.py tests/test_backups.py -x` · **25 passed in 4.87s**. Windows fixtures only. Earlier library retained its recovery snapshot, and the 0.5.5 package and source library remained unchanged after restore.
- Next, implement profiles, material history, recipe versions, jobs and production-aware backup checks. No real library was opened.

## 2026-12-25 · Phase 6 · Resources, recipes and job commands

- Added `domain/production.py`, `services/production.py`, `storage/resources.py`, `storage/recipes.py` and `storage/production.py`. Updated session wiring, inventory, costing and Stock UI to protect job-owned movements. Reuse shared locations, currency, material labels, managed revisions, stock postings and immutable cost sheets. Versioned recipes and planned jobs precede completion. Reprice and recheck all balances under the writer lock. Completed records have a separate reversal path.
- Changes saved for verification. No new test claims at this checkpoint. Next, exercise posting and correction boundaries, verify production history in backup inspection, then add UI. No Phase 7 work.

## 2026-12-25 · Phase 6 · Transaction and backup validation

- Updated `storage/inspection.py` and added `storage/production_checks.py` and `tests/test_production.py`. Check history, signed job movements, original and compensating lines, recipe ownership, actual steps, machine costs and material quantities against cost sheets. Permit zero-yield sheets only for the corresponding job. Old backups continue to use their original unit set.
- `.\.venv\Scripts\python.exe -m pytest -q --tb=short tests/test_production.py tests/test_workshop.py tests/test_production_upgrade.py` · **15 passed in 2.34s**. `.\.venv\Scripts\python.exe -m pytest -q --tb=short tests/test_production.py tests/test_production_upgrade.py tests/test_backups.py -x` · **32 passed in 5.29s**. Includes forced final-write failure, stale quotes, cross-step shortages, retry after reopening, all rejects, blocked reversal, pinning and production backup round trip. Next, connect native screens and test user flows.

## 2026-12-25 · Phase 6 · Native controls and end-to-end job test

- Added `ui/resource_forms.py`, `ui/resources.py`, `ui/recipes.py`, `ui/job_forms.py`, `ui/production.py` and `tests/test_production_ui.py`. Updated the sidebar, icons, picker and product details. New Materials, Machines and Production pages share the library queue. Product Production tab has ordered steps, file revision pinning and job planning. Review the cost and stock effects before completing. The separate estimate action preserves manual and sale prices.
- `$env:MAKERHUB_DESKTOP_TEST='1'; .\.venv\Scripts\python.exe -m pytest -q --tb=short tests/test_ui.py tests/test_workshop_ui.py tests/test_upgrades.py tests/test_mvp.py -x` · **17 passed in 12.81s**. `$env:MAKERHUB_DESKTOP_TEST='1'; .\.venv\Scripts\python.exe -m pytest -q --tb=short tests/test_production_ui.py -x` · **2 passed in 2.62s**. Native light and dark flows used 150 mL from 250 mL, recorded four good pieces and one reject, cost 116 CZK, verified Back/Cancel and reversal and switched libraries.
- `$env:MAKERHUB_DESKTOP_TEST='1'; .\.venv\Scripts\python.exe -X utf8 .tools\phase6_desktop.py` · private visual check with generated fixtures at a 900 × 600 main window, **1 passed, 1 light-theme case intentionally deselected**. Reviewed material stock, job history and confirmation. No personal data or real libraries. Next, address issues from review and the full Windows run.

## 2026-12-25 · Phase 6 · First complete Windows run

- `$env:MAKERHUB_DESKTOP_TEST='1'; .\.venv\Scripts\python.exe -m pytest -q -rs --tb=short` · **210 passed in 67.86s**, no skips. All three Phase 6 requirements have passing coverage. Production changes remain local and uncommitted. Next, polish reversal review for longer jobs, check missing inputs and unit changes, complete documentation, then rerun the suite before owner review.

## 2026-12-25 · Phase 6 · Confirmation and unit review

- Updated `ui/job_forms.py`, `ui/production.py` and `ui/resource_forms.py` for a scrollable reversal review with date, required reason, balances and an estimate notice. Blank output fields now require explicit numbers. Compatible unit changes convert prices and thresholds exactly, with a warning for unrepresentable rates. Enforced whole pieces in new manual cost lines without rewriting old cost sheets. Updated `domain/production.py`, `domain/costing.py`, the recipe row annotation and both workflow tests.
- `$env:MAKERHUB_DESKTOP_TEST='1'; .\.venv\Scripts\python.exe -m pytest -q --tb=short tests/test_production.py tests/test_production_ui.py tests/test_production_upgrade.py tests/test_workshop.py -x` · **19 passed in 6.34s**. Includes two locations, missing price after a later edit, cancelled reversal, changed balances between preview and reversal and L ↔ mL price conversion.
- Refreshed the editable package locally using `$env:TMPDIR=(Resolve-Path .tools\build-temp).Path; .\.venv\Scripts\python.exe -m pip install --no-index --no-build-isolation --no-deps -e . -q; if ($LASTEXITCODE -eq 0) { .\.venv\Scripts\python.exe -m pip check; .\.venv\Scripts\python.exe -c "from importlib.metadata import version;print(version('makerhub'))" }` · **0.6.0**, no broken dependencies. Next, finish the upgrade, recovery and owner documentation, then verify the final diff and Windows behavior.

## 2026-12-25 · Phase 6 · Upgrade and recovery review

- Updated `README.md`, `docs/{REQUIREMENTS,ARCHITECTURE,ROADMAP,DECISIONS,SCHEMA,STORAGE,UI}.md` with the approved D10 behavior, schema, recovery limits, navigation and [a reproducible review](README.md#review-production). Tightened the database check for timed machine work and indexed production relationships in `0005_production.py`. The location warning now mentions planned jobs.
- `.\.venv\Scripts\python.exe -m pytest -q --tb=short tests/test_production.py tests/test_production_upgrade.py tests/test_upgrades.py tests/test_backups.py -x` · **40 passed in 6.51s**. Includes upgraded stock and costs, original older package preserved, round-trip of active, reversed, all-reject and planned work, damaged history rejected.
- No changes to personal data or previous migrations. Next, check the sidebar route and review all tracked and new changes, then run the native suite for handoff.

## 2026-12-25 · Phase 6 · Sidebar and older packages

- Reviewed the diff and fixed an older-package restore label that always said “Current schema”. `domain/backup.py`, `storage/backups.py` and `ui/recovery.py` now include migration work space in the displayed and checked totals, including same-drive safety copies. Updated the schema constants in catalog and library selection, schema cache and correction validation. Extended production tests for sidebar search by ID, an old backup with a managed file, restore confirmation and a new file revision after job planning.
- `$env:MAKERHUB_DESKTOP_TEST='1'; .\.venv\Scripts\python.exe -m pytest -q --tb=short tests/test_production_ui.py tests/test_production_upgrade.py tests/test_mvp.py -x` · **7 passed in 10.26s**. `.\.venv\Scripts\python.exe -m pytest -q --tb=short tests/test_production.py tests/test_production_upgrade.py -x` · **10 passed in 2.63s**. The restored managed bytes match and the completed job still pins its original revision.
- Final native regression run in progress. Review changes and update this handoff with the result. No commit for Phase 6 unless separately approved.

## 2026-12-25 · Phase 6 · Ready for owner review

- **MAT-01 met** · Material profiles reuse catalog names. Compatible measurement units, including mL and L, convert exactly. Movement history, thresholds, whole pieces, split locations and shortage checks passed. The example used 150 mL and left 100 mL. Reversal restored 250 mL.
- **MACH-01 met** · Offline machine profiles support technology, model, nominal power, hourly wear, included or separate electricity, notes, archive and restore. Saved jobs retain their cost inputs after later changes.
- **PROD-01 met** · Tested versioned multi-step recipes, pinned managed revisions, actual times, settings, locations, output and consumption. Tested shortage and forced transaction rollback, matching retries across restart, stale previews, missing prices, all rejects, blocked individual corrections and one linked full reversal. Four good pieces and one reject cost 116 CZK for the resin example, or 29 CZK per good piece.
- **Final Windows verification** · `$env:MAKERHUB_DESKTOP_TEST='1'; .\.venv\Scripts\python.exe -m pytest -q -rs --tb=short` · **211 passed in 62.19s**, zero skipped. `.\.venv\Scripts\python.exe -m compileall -q src tests` · successful. Tests used temporary data, including an older library and a package with a managed revision. No personal libraries or desktop examples used.
- **Review** · Reviewed `git -c core.autocrlf=false diff --stat`, `git -c core.autocrlf=false diff -U0 -- src tests pyproject.toml`, documentation and all 15 new files. `git -c core.autocrlf=false diff --check` and `git -c core.autocrlf=false diff --no-index --check -- /dev/null <file>` for each new file found no whitespace issues. Local document references checked against `git ls-files --cached --others --exclude-standard` and Markdown headings. `git check-ignore .tools/phase6_desktop.py .tools/phase6-check/Materials.png` confirmed private diagnostics excluded. `git status --short --branch --untracked-files=all`, `git diff --cached --stat`, `git remote -v` and `git log -2 --oneline` confirmed 31 modified files and 15 new ones, no staged changes, no remote and HEAD `4885467`.
- **Implementation choices** · Recipe amounts scale per planned piece. Step time applies to the batch. The saved plan fixes date, quantity, destination and recipe version. There is no plan deletion or cancellation workflow. Backing out before completion leaves the job planned with no stock effects. Reversal preserves an explicitly adopted estimate. Select a different estimate or change Costs separately. The recipe archive field from the initial schema proposal was omitted. Every saved version remains available. No change to the approved stack or Phase 6 acceptance criteria.
- **Limits** · No open blocker. Physical power loss, a manual Narrator or high contrast review and the full Windows scaling matrix were not exercised. Use a disposable library for review. Keep a separate verified copy before any real upgrade. A recovery database snapshot alone cannot restore managed file bytes.
- **Stopped for review.** No Phase 7 implementation, Git commit for Phase 6, push or deployment.

## 2026-12-26 · Phase 7 · Approved Phase 6 commit and scope

- Confirmed the 46 approved files matched the reviewed working tree. `git -c core.autocrlf=false diff --check` clean. Initial `git add -- <46 approved paths>` could not write the index. The authorized retry succeeded. `git diff --cached --check` clean and `git diff --cached --name-only` matched. `git commit -m "feat: track material stock and reversible production jobs with frozen costs"` created **8e3d7d2**. `git status --short --branch`, `git log -1 --oneline` and `git remote -v` confirmed a clean master and no remote.
- Read the project instructions, refreshed the project documents and handoff, and reviewed the Phase 7 scope and D10. The requested `prompts/07-sales.md` does not exist. The only Phase 7 prompt is the roadmap's [07-sales-labels.md](prompts/07-sales-labels.md). It requires multi-line sales, returns, historical margins, stable ID lookup, printable labels and PDF preview. Exclude invoicing, payments and reporting.
- `.\.venv\Scripts\python.exe -m pip list --disable-pip-version-check` confirmed the prepared Qt and PDF environment. `.\.venv\Scripts\python.exe -m pip download --only-binary=:all: --disable-pip-version-check --no-deps --dest .tools\wheels --retries 1 qrcode zxing-cpp` failed on name resolution, then the authorized retry downloaded project-local QR generator and test-only scanner wheels. Inspected wheel metadata and hashes. Next, lock and test dependencies and implement the sale boundary on an upgrade copy.

## 2026-12-26 · Phase 7 · Schema and dependencies

- Added `storage/migrations/versions/0006_sales.py` for immutable sales and returns, preserving old posting identities. Updated backup version constants, database validation, catalog, libraries, archive, inspection, restore, production checks, recovery UI and older migration fixtures. Both 0004 and 0005 packages remain accepted on a verified staging copy.
- Updated `pyproject.toml`, `requirements/runtime.txt` and `requirements/development.txt`. Generator qrcode 8.3.1 (BSD-3-Clause) uses the existing colorama pin on Windows. The independent zxing-cpp 3.2.2 reader (Apache-2.0) is for tests only. Wheel metadata supports this interpreter. `.\.venv\Scripts\python.exe -m pip install --no-index --find-links .tools\wheels --require-hashes -r requirements/development.txt -q` and `$env:TMPDIR=(Resolve-Path .tools\build-temp).Path; .\.venv\Scripts\python.exe -m pip install --no-index --no-build-isolation --no-deps -e . -q; if ($LASTEXITCODE -eq 0) { .\.venv\Scripts\python.exe -m pip check; .\.venv\Scripts\python.exe -c "from importlib.metadata import version;print(version('makerhub'))" }` succeeded with 0.7.0 and no broken requirements.
- `.\.venv\Scripts\python.exe -m pytest -q --tb=short tests/test_production_upgrade.py tests/test_upgrades.py tests/test_backups.py tests/test_production.py -x` · **40 passed in 7.19s**. Next, explicitly upgrade populated 0005 history, implement and test the sale and return transactions, then labels and UI.

## 2026-12-26 · Phase 7 · Sale and return transactions

- Added `domain/sales.py`, `services/sales.py`, `storage/sales.py`, `storage/sales_checks.py` and `tests/test_sales.py`. Updated the catalog session, stock ledger, backup inspection, signed money display and Stock screen. Combine repeated product/location quantities before checking stock. Commit all lines, immutable cost sources, discounts and signed stock together. Linked returns use their own dates, original locations and cumulative refund rounding. Guard retries and prevent standalone stock corrections of posted sale and return lines.
- `.\.venv\Scripts\python.exe -m pytest -q --tb=short tests/test_sales.py -x` · **4 passed in 1.10s**. Includes 299 CZK net sale, 221 CZK estimated margin, refunds 99.67 + 99.66 + 99.67, failure on second line, restart, backup and tampered history. Next, run the populated Phase 6 upgrade and add label, lookup and sales screens.

## 2026-12-26 · Phase 7 · Upgrade of production history and label prototype

- `.\.venv\Scripts\python.exe -m pytest -q --tb=short tests/test_sales_upgrade.py -x` · **1 passed in 3.29s**. Both upgrade routes kept the original estimate, resin movements, completed and reversed job. The restored sale adopted the original 18.75 CZK unit cost.
- Added `domain/labels.py`, `integrations/labels.py`, `ui/labels.py`, updated services/catalog, storage/catalog, exports, delivery, product details and Library search. Current-library lookup uses the exact `makerhub:v1:product:<uuid32>` payload. PDF output goes through the guarded file publication path with no overwrite.
- `.\.venv\Scripts\python.exe -X utf8 .tools\phase7_label_check.py` · 4 synthetic PDFs rendered with Qt and decoded by zxing-cpp. `pdftoppm -r 200 -png -singlefile .tools\phase7-check\<index>.pdf .tools\phase7-check\check<index>` for 0, 1, 2 · visual inspection of normal, small and portrait pages, Czech characters, price and product ID. Private generated fixtures only. Next, automate label and isolated printer checks and complete Sales UI.

## 2026-12-26 · Phase 7 · Labels verified

- `$env:MAKERHUB_DESKTOP_TEST='1'; .\.venv\Scripts\python.exe -m pytest -q --tb=short tests/test_labels.py -x` · **5 passed in 1.61s**. New `tests/test_labels.py` measures PDF pages, extracts Czech text and hidden/visible prices, checks independent decoding for both saved PDFs and isolated QPrinter output, and exercises the scan → details → save workflow, missing and zero prices, rename, archive, foreign ID, no-overwrite and library exclusion. No physical printer used. Next, complete the sales and returns UI and run the complete Windows suite.

## 2026-12-26 · Phase 7 · Desktop sales workflow

- Added `ui/sale_forms.py` and `ui/sales.py`. Updated the sidebar and product tabs in `ui/window.py`, `ui/graphics.py` and `ui/detail.py`. The user can add products by search or scanner, edit quantities and discounts, review amounts and stock, read sale and return history, and return some or all remaining items.
- `$env:MAKERHUB_DESKTOP_TEST='1'; .\.venv\Scripts\python.exe -m pytest -q --tb=short tests/test_labels.py tests/test_production_ui.py tests/test_ui.py tests/test_workshop_ui.py tests/test_mvp.py -x` · **17 passed in 17.89s**. Next, exercise the entire sales path in both themes with isolated records and inspect the resulting screens.

## 2026-12-26 · Phase 7 · Desktop and full run

- Added `tests/test_sales_ui.py`. `$env:MAKERHUB_DESKTOP_TEST='1'; .\.venv\Scripts\python.exe -m pytest -q --tb=short tests/test_sales_ui.py -x` · **2 passed in 2.15s**. Light and dark themes exercised a two-product sale, Cancel, cost warning, partial return, product detail reversal, protected history and library switch.
- `$env:MAKERHUB_DESKTOP_TEST='1'; .\.venv\Scripts\python.exe -X utf8 .tools\phase7_desktop.py` · **2 passed, 5 intentionally deselected in 2.26s**. Reviewed synthetic sales screen, product history, sale, return and label preview captures at a 900 × 600 main window. The review showed a redundant unknown cost label to polish. Screenshots are outside Git.
- `$env:MAKERHUB_DESKTOP_TEST='1'; .\.venv\Scripts\python.exe -m pytest -q -rs --tb=short` · **223 passed in 65.69s**, no skips. Started the Phase 7 review walkthrough in README and updated the requirements, roadmap and decisions. Next, finish the documentation and final accuracy review and repeat affected tests.

## 2026-12-26 · Phase 7 · Presets and installation verification

- Found the named `label_preset` table in the schema during the acceptance review. Added library-scoped presets, exact saved micrometre dimensions and optional price preference in the Phase 7 migration, catalog, label form and backup verification. Saving a duplicate name is refused. Clarified unknown costs and added per-line known margin. Updated README, SCHEMA and STORAGE.
- `$env:MAKERHUB_DESKTOP_TEST='1'; .\.venv\Scripts\python.exe -m pytest -q --tb=short tests/test_sales.py tests/test_sales_upgrade.py tests/test_labels.py tests/test_sales_ui.py -x` · **12 passed in 5.34s**. Includes saved 70.5 mm width and price choice, switch isolation and backup restore.
- `.\.venv\Scripts\python.exe .tools\phase7_clean.py` · clean temporary project environment installed runtime and development locks separately via `pip install --no-index --find-links .tools/wheels --require-hashes -r requirements/<kind>.txt`, then the editable app without network access. Runtime imports of qrcode, QtPdf and QtPrintSupport succeeded without zxingcpp. All three `pip check` calls clean. Version 0.7.0. Temporary environment removed automatically.
- Added checks for earlier stock-only Sale and Return entries, zero cost and price, a forced second-line return failure and reconciliation of refunds against remaining revenue. Next, rerun native tests and finish handoff.

## 2026-12-26 · Phase 7 · Ready for owner review

- **SALE-01 met** · Multi-line sale and linked return transactions, repeated item/location checks, date, optional reference/notes, fixed line discount, cost source and amount frozen at sale, signed estimated margin and unknown costs. Repeated submissions do not post twice. A forced error midway through either a sale or return rolled back every line. Verified a three-piece sale at 100 CZK with a 1 CZK discount and 26 CZK unit cost. Revenue 299 CZK, estimated margin 221 CZK, refunds 99.67 + 99.66 + 99.67 CZK. Reversing the remainder returns stock to the original locations. Legacy stock-only entries create no financial history.
- **LABEL-01 met** · Keyboard scanner or paste lookup with a versioned product UUID, renamed and archived products, foreign library rejection, custom metric dimensions, saved presets, optional current price and actual PDF preview. Independent QR decoding, extracted text, price visibility and dimensions checked in saved PDFs and an isolated QPrinter PDF target. Native print requires an explicit user action.
- **Changed files** · 36 tracked modifications plus 14 new files. Updated the handoff, README, seven project docs, version and dependency locks, catalog, export, storage, backup, inventory, migration fixtures and desktop integration. Added `domain/{sales,labels}.py`, `integrations/labels.py`, `services/sales.py`, `storage/{sales,sales_checks}.py`, `storage/migrations/versions/0006_sales.py`, `ui/{sales,sale_forms,labels}.py` and `tests/test_{labels,sales,sales_ui,sales_upgrade}.py`. No changes to earlier migration scripts.
- **Final Windows verification** · `$env:MAKERHUB_DESKTOP_TEST='1'; .\.venv\Scripts\python.exe -m pytest -q -rs --tb=short` · **225 passed in 75.10s, zero skipped**. `.\.venv\Scripts\python.exe -m compileall -q src tests` succeeded. `$env:MAKERHUB_DESKTOP_TEST='1'; .\.venv\Scripts\python.exe -X utf8 .tools\phase7_desktop.py` · **2 passed, 5 intentionally deselected in 4.47s**. Reviewed the preset controls, label, price, line margin and missing cost warning. Private generated data and test helpers are ignored by Git.
- **Repository checks** · Reviewed `git -c core.autocrlf=false diff --stat`, `git -c core.autocrlf=false diff -U0 -- src tests requirements pyproject.toml`, new files and the documentation. `git -c core.autocrlf=false diff --check` and `git -c core.autocrlf=false diff --no-index --check -- /dev/null <file>` for each new file clean. Checked local documentation references against the file inventory and headings. `git status --short --branch --untracked-files=all`, `git diff --cached --stat`, `git remote -v` and `git log -2 --oneline` confirmed master, no staged changes, no remote and HEAD `8e3d7d2`.
- **Choices and limits** · Followed the only Phase 7 prompt, named `07-sales-labels.md` in the repository. Receipts also preserve product names. The product tab shows the full basket. Label defaults are 60 × 35 mm, price off, one label per page. Screen size depends on monitor calibration. Actual printer drivers, paper margins, a physical scanner, Narrator and the full Windows DPI matrix were not exercised. Test one physical label before printing a batch. No payment, invoicing, VAT accounting or reporting was added.
- **Stopped for owner review.** No outstanding implementation blocker. No Phase 7 commit or Phase 8 work.

## 2026-12-26 · Phase 8 · Local Phase 7 commit and reporting scope

- Rechecked the project instructions, README, all project documents, [Phase 8 prompt](prompts/08-reports.md) and handoff. Confirmed all 50 files matched the reviewed Phase 7 tree. `git -c core.autocrlf=false diff --check`, the untracked-file checks and `git diff --cached --check` were clean. Staged just those paths with `git add -- <50 approved files>`. `git diff --cached --name-only` matched. `git commit -m "feat: record sales and linked returns with printable QR labels"` created **84163cf**. `git status --short --branch`, `git log -1 --oneline` and `git remote -v` confirmed a clean master and no remote.
- The owner authorized REPORT-01. Use current balances for the dashboard, signed facts on each posting's business date for filtered reports, and safe CSV/XLSX exports. No summary tables or Phase 9 scheduling.
- `.\.venv\Scripts\python.exe -m pip show openpyxl et-xmlfile` found neither package installed. `.\.venv\Scripts\python.exe -m pip download --only-binary=:all: --disable-pip-version-check --dest .tools\wheels --retries 1 openpyxl` retrieved both project-local wheels. Inspected their metadata, licenses (MIT), tags and hashes. Next, lock, install and test in the project environment.

## 2026-12-26 · Phase 8 · Report snapshots and dependency lock

- Pinned openpyxl 3.1.5 and et-xmlfile 2.0.0 in requirements/runtime.txt. Updated pyproject.toml and domain/backup.py to 0.8.0. `.\.venv\Scripts\python.exe -m pip install --no-index --find-links .tools\wheels --require-hashes -r requirements/development.txt -q` and `$env:TMPDIR=(Resolve-Path .tools\build-temp).Path; .\.venv\Scripts\python.exe -m pip install --no-index --no-build-isolation --no-deps -e . -q; if ($LASTEXITCODE -eq 0) { .\.venv\Scripts\python.exe -m pip check; .\.venv\Scripts\python.exe -c "from importlib.metadata import version;print(version('makerhub'))" }` succeeded with no broken requirements and installed version 0.8.0.
- Added domain/reports.py, storage/reports.py, storage/report_events.py and services/reports.py. Wired services/catalog.py and storage/libraries.py. Read the existing ledgers in one transaction per view. A correction belongs to its own business date. Daily totals separate physical units and handle unknown costs by original line. No migration.
- `.\.venv\Scripts\python.exe -m pytest -q --tb=short tests/test_sales.py tests/test_production.py tests/test_workshop.py -x` passed 21 tests. Next, exercise the new reports directly, then add exports and the desktop screens.

## 2026-12-26 · Phase 8 · Ledger reconciliation

- Added tests/test_reports.py. `.\.venv\Scripts\python.exe -m pytest -q --tb=short tests/test_reports.py` passed 6. Verified leap-day boundaries, split refunds, unknown costs, multi-location and zero stock, archives, multi-step consumption, job corrections, mixed units, cancellation and closed handles in temporary libraries.
- `.\.venv\Scripts\python.exe .tools\phase8_clean.py` used an ignored, disposable virtual environment. Both hash-locked installs from .tools/wheels and the editable package passed all three pip checks. Confirmed runtime imports without the test decoder, then development imports and version 0.8.0. Next, implement and round-trip each export format with untrusted text and negative numbers.

## 2026-12-26 · Phase 8 · Safe report files

- Added integrations/report_export.py and tests/test_report_exports.py. Updated services/exports.py and storage/delivery.py to publish the displayed snapshot with the label path checks, staged byte verification, cancellation and non-replacing rename. CSV guards formula prefixes including hidden and full-width variants. XLSX writes explicit string cells and preserves numbers beyond Excel precision as literal digits.
- `.\.venv\Scripts\python.exe -m pytest -q --tb=short tests/test_report_exports.py tests/test_labels.py tests/test_exports.py` first returned 22 passed and 1 failure for the XML reader's carriage-return normalization. Standardized Excel in-cell breaks to LF, retained original CSV line endings and strengthened the snapshot test. Same command passed all 23, including readback, links, cancellation and oversized text. Desktop Excel itself has not been opened. Next, connect both read-only views to the worker queue and check Windows layout and interactions.

## 2026-12-26 · Phase 8 · Desktop wiring

- Added ui/report_views.py and ui/reports.py. Wired ui/window.py, ui/widgets.py, ui/theme.py and ui/graphics.py for Dashboard and Reports while retaining Library on startup. Switched views cancel stale work, current stock hides the date controls and export uses the captured view.
- `$env:MAKERHUB_DESKTOP_TEST='1'; .\.venv\Scripts\python.exe -m pytest -q --tb=short tests/test_sales_ui.py -x` passed both native Windows theme cases after sidebar changes. Next, exercise the new panels, layout, date ranges, file dialogs and library switches in disposable fixtures.

## 2026-12-26 · Phase 8 · Windows reporting review

- Added tests/test_reports_ui.py. `$env:MAKERHUB_DESKTOP_TEST='1'; .\.venv\Scripts\python.exe .tools\phase8_desktop.py` ran both light and dark Windows desktop tests twice with temporary screenshots of synthetic data, 2 passed per run. Inspected Dashboard, stock, sales entries and daily sales at 900 × 600 logical pixels. The Save dialog chooser was directed to a temporary path. Verified both real export writers, date errors, quick filter changes, all seven reports and switching to a new library.
- Replaced an ambiguous checkbox with Entries and Daily totals. Adjusted ui/report_views.py, ui/reports.py and storage/reports.py to fit all daily sales columns, label the business date and avoid presenting a posting ID as a note. Next, exercise additional edge cases, run the full suite and finish the review guide.

## 2026-12-26 · Phase 8 · Acceptance and timing

- Extended tests/test_reports.py for all rejects, unknown batch cost, a split multi-item return and an unrelated stock correction. `$env:MAKERHUB_DESKTOP_TEST='1'; .\.venv\Scripts\python.exe -m pytest -q --tb=short tests/test_reports.py tests/test_report_exports.py tests/test_reports_ui.py` passed 17. `$env:MAKERHUB_DESKTOP_TEST='1'; .\.venv\Scripts\python.exe -m pytest -q -rs --tb=short` passed all **242** in 73.97 s with no skips.
- Added tests/benchmark_reports.py. `.\.venv\Scripts\python.exe -m pytest -q --tb=short -s tests/benchmark_reports.py` passed 1. One synthetic local run with 10,000 products and 50,000 postings measured Dashboard 0.224 s, balances 0.226 s, 10,000-row XLSX 1.001 s, five daily groups 0.643 s, a 10,000-row date slice 0.137 s, 50,000 detail rows 0.699 s and CSV 0.507 s. Excludes UI painting, startup and fixture creation. These are observations on this host.
- Updated README, docs/DECISIONS.md, docs/REQUIREMENTS.md and docs/ROADMAP.md. Next, complete the architecture, schema, storage and UI notes. Review all changed paths, verify links and whitespace and hand back for review.

## 2026-12-26 · Phase 8 · REPORT-01 handoff

- **Acceptance** · Current product and material balances, combined low stock, planned jobs and recent postings reconcile with the source records. Reports cover production, use, both balances and movement histories, and sales with estimated margin. Dated entries and daily totals use each transaction’s business day. Partial returns, corrections, unknown costs and historical price changes are covered. CSV and XLSX round-trips verified Unicode, quotes, formula-like text, dates, currency, units, negative values and export protection. No outstanding implementation blocker.
- **Documentation** · Completed docs/ARCHITECTURE.md, docs/SCHEMA.md, docs/STORAGE.md and docs/UI.md. See the preceding checkpoints for all application, dependency and test paths. `.\.venv\Scripts\python.exe -m compileall -q src tests` succeeded. Reviewed `git -c core.autocrlf=false diff --stat`, `git -c core.autocrlf=false diff -U1 -- src requirements pyproject.toml`, documentation and each new file. Checked the local Markdown links and headings against `git ls-files --cached --others --exclude-standard`.
- **Repository** · `git -c core.autocrlf=false diff --check` and `git -c core.autocrlf=false diff --no-index --check -- /dev/null <file>` passed for tracked changes and all 11 new files. `git status --short --branch --untracked-files=all`, `git diff --cached --stat`, `git remote -v` and `git log -2 --oneline` show 20 modified and 11 new paths on master, no staged changes, no remote and HEAD `84163cf`. Proposed Phase 8 commit once approved · `feat: add workshop dashboard and ledger reports with safe CSV and Excel exports`.
- **Review choices and limits** · Library remains the landing page. Recent activity covers 12 postings. Current stock includes archived balances while alerts exclude archives. Use movements for date ranges. Export captures the visible report including offscreen columns. Excel uses LF line breaks and literal text beyond 15 numeric digits. Large detail views and compressed workbooks need memory. The native tests used temporary libraries, controlled Save destinations and programmatic CSV and XLSX readback. Desktop Excel, a real user library, Narrator and the full Windows scaling matrix were not exercised.
- **Stopped before Phase 9.** No Phase 8 commit or scheduled backup work.

## 2026-12-26 · Phase 9 · Phase 8 commit and D11 proposal

- Reviewed the instructions, refreshed README, PROGRESS, docs and prompts including [09-automatic-backup.md](prompts/09-automatic-backup.md). All 31 changed paths matched the reviewed Phase 8 content. `git -c core.autocrlf=false diff --stat`, `git -c core.autocrlf=false diff --check` and the untracked-file whitespace checks were clean. The first `git add -- <31 approved paths>` could not write the Git index. The permitted retry staged those paths only. `git diff --cached --check` passed and `git diff --cached --name-only` matched. `git commit -m "feat: add workshop dashboard and ledger reports with safe CSV and Excel exports"` created **825f2d6**. `git status --short --branch`, `git log -1 --oneline` and `git remote -v` confirmed a clean master and no remote.
- Presented D11 for owner approval before modifying code. Recommend initially disabled per library, opt in with a local destination, configurable daily time (suggest 18:00), one catch-up, and seven verified automatic backups by default. Retire only provably unchanged automatic copies after a new verification, with explicit in-app confirmation of destination and retention. Keep schedules out of restored libraries. Next, record the owner decision and reconcile the design. No Phase 9 implementation yet.

## 2026-12-26 · Phase 9 · Recovery baseline and open decision

- Reviewed the existing package writer, restore path, local folder checks, Windows file handles, application queue and backup tests. `$env:MAKERHUB_DESKTOP_TEST='1'; .\.venv\Scripts\python.exe -m pytest -q -rs --tb=short tests/test_backups.py tests/test_mvp.py` passed **26** in 10.10 s with no skips. This checks the existing manual and safety workflows. It does not test scheduled backups.
- Recorded the [D11 proposal](docs/DECISIONS.md#d11--automatic-backups) and approved Phase 8 status in docs/DECISIONS.md and docs/ROADMAP.md. Seven full backups need headroom for the next verified package. D11 is pending because it governs automatic removal of old files. No changes to application code or user libraries.

## 2026-12-26 · Phase 9 · D11 approved

- The owner approved D11 as recommended. Rechecked `git status --short --branch`, `git log -1 --oneline`, AGENTS, the project documents, [Phase 9 prompt](prompts/09-automatic-backup.md), existing shared worker queue, protective folder checks and manual backup and restore flows. Updated docs/DECISIONS.md, docs/ROADMAP.md, docs/REQUIREMENTS.md and docs/ARCHITECTURE.md.
- Use a per-library opt-in, daily at 18:00 and seven verified copies as editable defaults. Keep the library schema unchanged. Next, implement local due-time logic and proof of ownership before retention, then connect to Settings and exercise disposable libraries only.

## 2026-12-26 · Phase 9 · Schedule model and receipts

- Added domain/schedules.py and storage/schedule_records.py for local daily slots, explicit status, opt-in and a checked profile record bound to the physical profile and library. Updated domain/backup.py, storage/archive.py, storage/backups.py and pyproject.toml for 0.9.0. The v1 verifier accepts automatic packages and the writer records their identities and full hashes under the original lock. Existing manual receipts stay separate.
- Implementation is incomplete. No scheduled job is wired yet. Next, hold the destination and file handles during cleanup, integrate the scheduler and verify the proof checks under Windows.

## 2026-12-26 · Phase 9 · Verified scheduling and retention

- Added services/automatic.py and storage/automatic.py. Exposed the existing protected destination check in storage/backups.py and active link targets in services/attachments.py. Write a claim before work, then verify the archive, persist a separate automatic receipt and check its readback before retention. Hold the profile record, owner marker and destination and remove only a matching verified automatic package by handle.
- `$env:TMPDIR=(Resolve-Path .tools\build-temp).Path; .\.venv\Scripts\python.exe -m pip install --no-index --no-build-isolation --no-deps -e . -q; if ($LASTEXITCODE -eq 0) { .\.venv\Scripts\python.exe -m pip check; .\.venv\Scripts\python.exe -c "from importlib.metadata import version;print(version('makerhub'))" }` reported no broken packages and installed version 0.9.0. `.\.venv\Scripts\python.exe -m pytest -q --tb=short tests/test_backups.py -x` passed 23. `.\.venv\Scripts\python.exe -m pytest -q --tb=short tests/test_automatic.py` passed the first 3 integration cases for enable, missed days, restart, pause, clock changes, retention, manual and safety copies. Next, exercise failures, altered and linked files, restore identity and the desktop controls.

## 2026-12-26 · Phase 9 · Failure and ownership checks

- Extended tests/test_automatic.py. `.\.venv\Scripts\python.exe -m pytest -q --tb=short tests/test_automatic.py` passed **23** in 3.98 s. Verified same-size edits, byte-identical replacements, hard links, archived library links, rename races, locked files, missing and cloned folders, swapped junctions and a changed owner marker. Confirmed no pruning on failed verification, low space, cancellation or failed receipt persistence.
- A corrupt automatic package failed inspection. A good one restored through staging and a required safety backup. The restored library retained its UUID and had no schedule. Copied profile and moved or copied library tests also passed. Next, connect the Settings editor, timer, progress and warnings.

## 2026-12-26 · Phase 9 · Settings and automatic checks

- Wired app.py, ui/window.py, ui/jobs.py and new ui/automatic.py. The editor displays the actual private subfolder, daily time, retention and space estimate before confirmation. The active library checks the local clock, defers during other jobs and modal dialogs, runs on the one library queue, and shows attempt and verification times, failures and retry.
- `$env:MAKERHUB_DESKTOP_TEST='1'; .\.venv\Scripts\python.exe -m pytest -q --tb=short tests/test_mvp.py tests/test_reports_ui.py -x` passed 5 desktop workflows. Next, exercise the new Settings controls in light and dark themes, including restart, failures, retries and disabling.

## 2026-12-26 · Phase 9 · Desktop workflow and final safety checks

- Added tests/test_automatic_ui.py. `$env:MAKERHUB_DESKTOP_TEST='1'; .\.venv\Scripts\python.exe -m pytest -q --tb=short tests/test_automatic_ui.py -x` passed 3. `.\.venv\Scripts\python.exe -m pytest -q --tb=short tests/test_automatic_ui.py -x` passed 3 in hidden mode. Actual timer runs used a controlled clock, simulated days asleep and a renamed temporary folder for a disconnected drive. Verified manual retry, persistence, alert navigation and pause.
- `$env:MAKERHUB_DESKTOP_TEST='1'; .\.venv\Scripts\python.exe .tools\phase9_desktop.py` inspected synthetic 900 × 600 sessions. Fixed a signal argument mismatch in the ignored screenshot helper after its first run failed. Repeated light and dark runs passed 2 with the startup case deliberately deselected. Adjusted the path field, added the library name to the unique destination and used Qt's built-in Fusion style for readable hour and count controls in both themes.
- Tightened storage/automatic.py to pin and rehash the newly published package during cleanup. Added coverage for changes between publication and cleanup, managed revisions and link exclusions. Next, run the complete Windows suite, document limitations and review the diff.

## 2026-12-26 · Phase 9 · BACK-02 handoff

- **Acceptance** · Enabled scheduling, single missed-run catch-up, clock changes, restart, pause, disconnected destination, failure history, retry, verified retention and ownership checks passed. Verified safety copies, corrupt backup rejection, staging and interrupted restore behavior. A restored library stays off. A same-size edit after publication prevented retirement of the previous backup. Original manual workflows remain available.
- **Verification** · `$env:MAKERHUB_DESKTOP_TEST='1'; .\.venv\Scripts\python.exe -m pytest -q -rs --tb=short` passed **270** in **78.37 s**, no skips. `.\.venv\Scripts\python.exe -m compileall -q src tests` succeeded. Tests used only temporary Windows profiles, libraries, links and files. Sleep, time changes and removable-drive loss were simulated. No physical unplug, Windows power cycle, full display scaling or Narrator matrix was exercised.
- **Choices and limits** · Disabled by default, 18:00 local and seven copies suggested, 1–365 configurable. The timer checks about every 15 seconds and waits for active operations and dialogs. Full, unencrypted packages include external paths and exclude linked bytes. Allow room for the next copy and verification. An uncertain cleanup leaves extra files for owner review. The previous location is preserved when a new one is chosen. A profile that cannot persist status blocks further timed attempts until reloaded. No background service.
- **Review** · Updated README, docs/ARCHITECTURE.md, docs/DECISIONS.md, docs/REQUIREMENTS.md, docs/ROADMAP.md, docs/SCHEMA.md, docs/STORAGE.md and docs/UI.md. See preceding checkpoints for the source, packaging and test files. Reviewed `git -c core.autocrlf=false diff --stat`, `git -c core.autocrlf=false diff -U1 -- src pyproject.toml`, documentation and each new file. Checked local Markdown links and headings against `git ls-files --cached --others --exclude-standard`. `git -c core.autocrlf=false diff --check` and `git -c core.autocrlf=false diff --no-index --check -- /dev/null <file>` passed for tracked changes and all 7 new paths.
- **Stopped for owner review.** `git status --short --branch --untracked-files=all`, `git diff --cached --stat`, `git remote -v` and `git log -2 --oneline` confirmed master, 17 modified and 7 new paths, no staged changes, no remote and HEAD `825f2d6`. Proposed local commit once authorized · `feat: schedule verified per-library backups with guarded retention`. No remaining implementation blocker. No Phase 9 commit or Phase 10 work.
