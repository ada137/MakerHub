# MakerHub progress

## Current handoff

**Phase 4 complete and awaiting owner review.** The owner accepted Phases 1–3 and approved D1–D8 on 2026-12-21. Run `.\.venv\Scripts\python.exe -m makerhub` from the project root and follow the [MVP walkthrough](README.md#review-the-mvp). See the final Phase 4 checkpoint for verification and remaining limitations.

Commit `d7c3472` records the approved Phase 3 baseline. Phase 4 changes are local and unstaged. **Stop before Phase 5.** No further commit, push or publication authorized. D9–D12 remain open.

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
