# Windows release review · 0.10.0

**Private owner evaluation only.** The [D12 build](DECISIONS.md#d12--windows-release) predates the [GPLv3 source license](DECISIONS.md#public-source-license). The original ZIP retains the old notice. New builds use the updated license metadata and will have different checksums. This candidate is unsigned and local. The owner has not authorized distribution. See the [offline user guide](USER-GUIDE.md) and [verification history](../PROGRESS.md).

For the later GPL-licensed candidate and release drafts, see the [Beta 1 review](BETA-REVIEW.md). The measurements below describe the earlier private build.

## Candidate on 2026-12-28

- `dist\MakerHub-0.10.0-win-x64.zip` contains one folder with the same base name. It is 83,388,051 bytes compressed and 178,352,327 bytes extracted, including notices. Keep all 268 files together. Open `MakerHub.exe`. The app launches the second executable for previews.
- ZIP SHA-256 `e0d2c9eef95e5e405bd0518ab8f44d87fc33dd876ca6a9946d091c00fd159a5c`. Compare `Get-FileHash .\dist\MakerHub-0.10.0-win-x64.zip -Algorithm SHA256` with this value and the adjacent `.zip.sha256`. This identifies the tested file. It provides no publisher authentication. Rebuilding can change the checksum.
- The generated packages, developer tools and build evidence are ignored by Git. The project keeps the packaging recipe, tests, notices and guide. Production data and sample design files are excluded.

## Rebuild locally

Use a fresh Windows 11 x64 checkout with the [prepared development environment](../README.md#run-from-source). Run in PowerShell in the project directory. The download is only needed to populate a private wheel folder. Skip that line when all matching wheels are available. The final command runs native Windows test windows and closes them.

```powershell
.\.venv\Scripts\python.exe -m venv --without-pip .tools\release-env
.\.venv\Scripts\python.exe -m pip --disable-pip-version-check download --only-binary=:all: --require-hashes -r requirements/release.txt --dest .tools\wheels -q
.\.venv\Scripts\python.exe -m pip --python .\.tools\release-env\Scripts\python.exe install --no-index --find-links .tools\wheels --require-hashes -r requirements/release.txt -q
.\.venv\Scripts\python.exe -m pip --python .\.tools\release-env\Scripts\python.exe check
.\.tools\release-env\Scripts\python.exe -m release.build
```

[Build logic](../release/build.py) now stages the beta in a new `build\beta-*` directory and creates a separate `-beta.1-win-x64.zip` candidate. Preserve earlier ZIP and checksum files elsewhere before reusing a version. The build refuses to replace them. Use [the spec](../release/MakerHub.spec) with the hash-pinned [packaging dependencies](../requirements/release.txt). No extra dependency is required to run the extracted app.

PyInstaller reported three optional hidden imports on this machine. MakerHub uses the standard SQLite driver and local clock handling. It has no MySQL, legacy pysqlite2 or named timezone requirement. The missing `MySQLdb`, `pysqlite2` and `tzdata` imports did not block the checks below. Reassess warnings when dependencies change.

## Verification evidence

Windows 11 x64, CPython 3.14.11, PySide6 6.12.1, PyInstaller 6.22.3. All test data was generated in disposable directories. No user library was opened.

| Check | Result and boundary |
|---|---|
| Source regression | 283 Windows tests passed with no skips. Source UI cases cover the MVP with actual controls, backups, reports and interactive model navigation. |
| ZIP and installation | Checked the native Windows and image plugins, versions, icon, all six migration scripts and their bytes, file inventory, ZIP integrity and unchanged installation after testing. Extraction used a fresh folder with spaces and an accented character. |
| Actual GUI | [Launcher check](../release/smoke.py) supplied temporary profiles and a Windows-only PATH with no developer environment variables. Times to a visible window were 0.974 s for first run and 0.704 s and 0.731 s for two restarts into the restored library. These are individual runs on this host. OS caches were not cleared. |
| Packaged functions | A separate [verification entry point](../release/verify_runtime.py) uses the frozen modules and actual preview worker in an extraction. It is excluded from the ZIP. Verified confirmation before upgrades from 0001 through 0005, saved snapshots, every supported backup schema (0004–0006), new-folder restore and a safety backup. Older packages are synthetic fixtures. Checked an MVP round trip, copied files to a substitute Desktop, labels and report files. |
| Viewer | 3MF and SVG images, STL and OBJ meshes, native frame capture and forced static fallback passed. One earlier attempt timed out during STL preview across a host time gap. The same candidate and a fresh build both passed unchanged time limits. |
| Display and accessibility | Eleven native UI tests passed at each Qt scale factor of 1, 1.5 and 2. They check selected accessible names, keyboard activation, palette contrast, small screens and theme persistence. The extracted GUI also reopened at 1.5 in Light and 2 in Dark. |
| Performance | [Optional measurements](../tests/benchmark_catalog.py) against the source app used 10,000 products and 50,000 revision metadata rows. Two filtered pages (120 rows) took 27.8 ms median and 28.4 ms p95 over 30 warmed runs. This excludes painting and previews. A separate 256 MiB managed copy took 0.58 s and the longest gap between UI timer callbacks was 12.6 ms. Both met proposed targets. A 64 MiB verified backup took 0.18 s and restore with a safety copy took 0.98 s. |

## Checks still needed before distribution

1. **Clean machine.** Use a disposable Windows 11 x64 VM or PC without Python, Qt or developer tools. Record the build and graphics driver. Transfer only the local ZIP and checksum within the approved test environment. Disconnect networking and use a standard account. Verify the checksum, extract, start, close and restart. Confirm the icon and Windows style and check for missing DLLs. Record any Windows security prompt without disabling protections. The development PC lacked a clean guest. The process environment checks and Python socket guards do not prove fully disconnected operation.
2. **Workflows.** Follow the [user guide](USER-GUIDE.md) with disposable projects. Verify the stock total of three after restart, copy integrity and prices after restore. Test the viewer with and without working OpenGL, one automatic backup and a manual restore. Test a previous-version library copy, cancel the first upgrade and confirm the second. Retain the original for comparison. Check a printed label with a ruler if physical printing is required.
3. **Accessibility.** Try 100%, 150% and 200% Windows scaling, moving a window between different displays. Check readable text, no clipped dialogs, visible focus, contrast themes and keyboard-only operation with Narrator. Physical mixed-DPI, Windows contrast themes, a full screen-reader walkthrough, alternative drivers and hardware printing were not exercised here.
4. **Notices and permissions.** Finish the review below, resolve blockers and ask the owner before signing or sharing. Do not copy a trial build from the work folder.

## Component and rights review

[Inventory checks](../release/inventory.py) compare the actual Qt DLL set with Core, Gui, Widgets, Network, OpenGL, OpenGLWidgets, PrintSupport, Svg and Pdf. Qt Network is a transitive dependency. The bundle excludes WebEngine binaries, QML, Quick and Virtual Keyboard. WebEngine is present in the build environment through the locked PySide6 dependencies. The interface uses Windows fonts and [original icon artwork](../release/artwork.py).

The build recipe includes [application rights](../release/RIGHTS.txt), [third-party notes](../release/NOTICES.txt), build input versions, a file digest list, wheel notices, Python notices and the GNU LGPLv3 and GPLv3 texts. The [PyInstaller exception](https://pyinstaller.org/en/stable/license.html) applies to packaging. Keep Qt libraries separate and replaceable. Review [Qt licensing](https://doc.qt.io/qt-6/licensing.html), [LGPL obligations](https://www.qt.io/development/open-source-lgpl-obligations) and [Qt PDF third-party terms](https://doc.qt.io/qt-6/qtpdf-index.html) against the actual binaries before sharing. The local package omits a corresponding-source distribution. Resolve source availability, replacement instructions and remaining native notices, including PDFium, bundled codecs, OpenGL, cryptography and Windows runtime components. External distribution remains blocked pending that review and explicit owner approval.
