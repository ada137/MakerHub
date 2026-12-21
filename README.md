# MakerHub

MakerHub is an offline Windows desktop application for organizing manufacturing libraries. **Phase 3 is ready for review.** You can run the app now to test the product catalog, galleries and [file management](#review-file-management). Stock, costing and manual backups are planned for Phase 4. Use disposable test data and keep independent copies of anything important.

## Run the prepared workspace

Open PowerShell in this project. The prepared workspace needs no further installation.

```powershell
.\.venv\Scripts\python.exe -m makerhub
```

Choose **Create library**, enter a new folder name and select an existing parent on a fixed local NTFS drive. Choose a location outside the project, app installation, existing libraries and synced folders. MakerHub checks common sync paths, but custom sync roots can be invisible to the app. **Open library** expects the library folder, including its marker, database and lock file. **Library details → Switch library** keeps the previous session available until the new selection passes validation.

Settings and rotating diagnostic logs live under `%LOCALAPPDATA%\MakerHub`. To try the app without reading a previous session, supply a new, empty profile folder.

```powershell
$profileFolder = [System.IO.Directory]::CreateTempSubdirectory("makerhub-review-")
.\.venv\Scripts\python.exe -m makerhub --profile $profileFolder.FullName
```

Reuse the same profile to check restart behavior. A profile holds preferences separately from the library. Keep test libraries in a different temporary folder. If an open fails, preserve the folder and choose another. Never delete a lock file to force access. A closed library can retain its lock file.

## Review file management

Use a new test library and two separate local folders outside the library and project, one for test files and one for exports. Avoid synced locations. Two text files with different contents and a subfolder containing a sample design are enough to try the workflow.

1. Choose **New product**, enter a name and save. Open **Files** between **Overview** and **Images**. For an existing product you can also use **Import files…** on the Library screen and choose the product first.
2. Choose **Add folder…**, select your sample folder, then choose **Managed copy** and **Production-ready**. Review the selection and choose **Import selected**. The folder is read once. Adding the same files again should flag duplicates. Cancel that second import.
3. Select a text file and choose **Revisions… → Add revision…**. Pick a different text file and enter a note. In **Revisions…**, select the earlier version and choose **Make current**. Both versions should remain listed. **File details…** lets you change a role or archive and restore the file.
4. Choose **Add files… → External link** for a disposable document. Rename that document outside MakerHub, then choose **Check files**. The link should show **Missing**. Use **Relink…** to select the renamed document. A change to its contents needs explicit acceptance. **Snapshot…** creates a separate managed file and keeps the link.
5. Choose **Copy production set…** and check the proposed Windows Desktop path. A redirected Desktop may sync. Use **Change folder…** to select your empty export folder. Expect the current versions of active production-ready files, including verified links, under a product folder with the original subfolders. **Copy selected…** puts a single file directly in the chosen folder.
6. Repeat the copy to the same folder. Conflicts default to **Skip**. Select a row, then choose **Rename** below the list to keep both. **Overwrite…** requires a verified, unchanged previous export from this library and profile. Each replacement needs its own confirmation. Check the per-file results, then restart with the same profile to verify the current revision and its history.

**Open copy** opens a separate working file for supported TXT, PDF, JPEG, PNG and WebP files. Edits stay under `working-copies` in the active profile. To keep an edit in the library, use **Save As** in your editor to save it outside the profile, then add that file as a revision. **Reveal in Explorer** selects the actual original. Leave it unchanged. Machine files are available to copy or reveal only.

## Review the catalog

For a review, use an empty profile and a new test library. Opening an existing Phase 1 or 2 library asks permission to upgrade from `0001_library` or `0002_catalog` to `0003_files`. Cancel leaves the database unchanged. An approved upgrade saves a verified copy under `recovery`. Older versions may no longer open the upgraded library.

1. Choose **New product** or press **Ctrl+N**. Only the name is required. Try two products with the same name and compare the IDs. Use **Organization** to enter or reuse labels, then **Source and notes** for attribution. Quote a label containing a comma, such as `"Oak, light"`.
2. Saving opens product details. In **Images**, choose **Add photos** or drop local files. Review each selection and any skipped or duplicate items. Import copies of single-frame JPEG, PNG or WebP files up to 50 MiB and 40 megapixels each. Use ordinary local files outside synced folders and MakerHub libraries. Photo sources can be on removable media.
3. Move photos up or down. **Auto cover** follows the first remaining photo. **Use as cover** pins the selection through reordering. **Remove** hides the photo and retains its managed original. Removing a pinned cover returns to automatic selection.
4. Close details and use **Ctrl+F**. Search by name, ID, author, description or tag. In **Filters**, select any matching values within a group and combine groups to narrow the results. **Collections** applies a collection directly. **Clear filters** also clears the search.
5. Select a product and press **Enter** or choose **Open product**. Try **Edit product**, **Favorite** and **Duplicate**. A duplicate starts as a new draft with the descriptive fields and labels. It starts without photos, files, links or a favorite flag. **Archive** hides a product. Use **Filters → Archived only** to reopen and restore it.
6. Switch to **Table**, select a heading to sort, resize a column, then restart with the same profile. The library remembers the view, sort direction and widths. Search and filters start clear.

The app never fetches a source URL. Photo sources remain unchanged. A manual backup tool is planned for Phase 4. Keep independent copies of important data.

## Set up another Windows 11 x64 checkout

Use standard CPython 3.14 x64. These commands create a new development environment. The wheel download needs package access once. Omit it when the hash-matched wheel directory is already available.

```powershell
py -3.14 -m venv .venv
.\.venv\Scripts\python.exe -m pip download --only-binary=:all: --require-hashes -r requirements/development.txt --dest .tools\wheels
.\.venv\Scripts\python.exe -m pip install --no-index --find-links .tools\wheels --require-hashes -r requirements/development.txt
.\.venv\Scripts\python.exe -m pip install --no-index --no-build-isolation --no-deps -e .
.\.venv\Scripts\python.exe -m pip check
```

In this prepared workspace the base Python lives under `.tools\cpython`. The virtual environment depends on it. Do not move or remove it while using this environment. If the Python launcher is unavailable, the exact local interpreter and setup commands appear in [the progress log](PROGRESS.md). When the temporary build path contains braces, set `$env:TMPDIR = (New-Item -ItemType Directory -Force -Path .tools\build-temp).FullName` for the editable installation.

## Verify the foundation, catalog and files

```powershell
.\.venv\Scripts\python.exe -m pytest -q
```

Tests use temporary profiles and library fixtures. Windows needs permission to create hard links and a junction in the temporary directory. To run with visible native windows, set `$env:MAKERHUB_DESKTOP_TEST = '1'` in the test shell before running pytest. Test windows close automatically. Check the [roadmap](docs/ROADMAP.md) and [approval record](docs/DECISIONS.md) before further work.

For a separate measurement of two pages of filtered results from 10,000 synthetic products, run `.\.venv\Scripts\python.exe -m pytest -q -s tests/benchmark_catalog.py`. The measurement excludes UI rendering and thumbnail work.

## Planning guide

| To review | Read |
|---|---|
| Original product baseline, proposed clarifications and worked examples | [Requirements](docs/REQUIREMENTS.md) |
| Platform options, package compatibility and component boundaries | [Architecture](docs/ARCHITECTURE.md) |
| Data types, relationships, invariants and rollout by phase | [Schema](docs/SCHEMA.md) |
| Library selection, interrupted imports, upgrades and recovery | [Storage](docs/STORAGE.md) |
| Windows screen layouts, navigation and accessibility | [Wireframes](docs/UI.md) |
| Risks, acceptance checks and order of work | [Roadmap](docs/ROADMAP.md) |

Use [the progress log](PROGRESS.md) and [agent instructions](AGENTS.md) at the start of every session. Follow one numbered prompt per approved phase, beginning with [planning](prompts/00-planning.md). After an interruption use [the resume prompt](prompts/RESUME.md). Keep libraries, backups and private data outside the repository.
