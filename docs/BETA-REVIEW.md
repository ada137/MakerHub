# Beta 1 release review

The owner approved publication of `v0.10.0-beta.1` with the [source setup](BETA-SETUP.md) and its checksum. The portable Windows binaries below remain private. The base is `9d272b9` plus the reviewed release changes. Never publish a private ref, a mirrored repository, local build evidence or an entire dist folder.

## Candidate built on 2026-12-28

| Item | Evidence |
|---|---|
| Local file | `dist/MakerHub-0.10.0-beta.1-win-x64.zip` |
| SHA-256 | `1045ad9879c5cd48c597b35bf8d33d8e5b58fa108724facccc41739867a3a370` |
| Contents | 82,290,956 bytes compressed, 175,919,415 extracted, 224 files including 2 executables, 46 DLLs and 58 Python extensions |
| Versioning | Both launchers use 0.10.0-beta.1. Application and backup format version stays 0.10.0. No schema change. |
| Integrity | ZIP CRC, unique entries and root, per-file inventory before and after the packaged checks, migration bytes, GPL text and new rights notice verified |
| Privacy | Scanned raw files and paths, base library ZIP and both frozen Python archives. No matches for the tested profile, private email, email local part, project paths or sample markers. This cannot identify all private data. |
| Packaged UI | Native window appeared after 1.267 s, then reopened the restored library in Light at 1.5 scale and Dark at 2 scale after 1.098 s and 0.941 s. These are individual runs on the build PC. |
| Packaged workflows | Five upgrades, prior backups, safety copy, restore, inventory round trip, PDF label, CSV and XLSX, 3MF, SVG, OBJ and STL, OpenGL frame and static fallback passed in disposable folders. |
| Source verification | The owner reported **287 passed in 91.61 s** on 2026-12-29. This resolves the ten earlier fixture failures under restricted Windows permissions. See the [progress log](../PROGRESS.md). |

The old private ZIP retained its earlier hash. A rebuild with updated notices will have a different hash. Preserve this local candidate separately before rebuilding. Use the [build instructions](RELEASE.md#rebuild-locally) on a fresh checkout. The ZIP is unsigned. A checksum alone cannot authenticate its origin.

## Follow-up on 2026-12-29

The Windows candidate remains local. The owner has not confirmed a Visual Studio redistribution entitlement. The binary inventory includes ten Microsoft runtime files. Two NumPy extensions import a renamed MSVCP library directly. Simply dropping these DLLs and installing the standard redistributable would leave that specific dependency unresolved. Review the applicable rights or agree on another delivery method before rebuilding.

The independent ZIP audit matched 76 of the 104 DLLs and Python extensions byte for byte to the pinned wheels and 28 to the build interpreter. The two MakerHub executables are separate. See the local review evidence in `build/beta-l9pirlec/native-provenance.csv`.

All five source archives passed the pinned digest checks on the owner's machine and in the local follow-up. Module configuration files identify Qt Base, SVG and Image Formats 6.12.1, PySide 6.12.1 with Chromium 140, and Qt WebEngine 6.140.0 including PDFium. These versions align with the observed package metadata. Exact build options and any downstream patch sets are still unverified.

An internal review archive in `build/beta-l9pirlec/notice-candidates.zip` collects 54 candidate attribution records plus license and related files, including Chromium, PDFium and the license files identified under PDFium's third-party tree. It contains optional and platform-specific material. Reconcile this set against enabled features and dependencies, including native dependencies outside Qt. Do not attach this review archive to a release. The existing ZIP was not modified.

## Dependency review

The exact file hashes are in `FILES.sha256`. `BUILD-INPUTS.txt` lists build dependencies as well as shipped components. Do not equate the two lists. The Python and wheel licenses are in `licenses/`. The remaining review concerns binary redistribution.

| Component in the candidate | Evidence and remaining work |
|---|---|
| MakerHub, PyInstaller 6.22.3 | GPL-3.0-only text and notice included. Keep matching project source and build scripts downloadable alongside the binary. PyInstaller's [exception](https://pyinstaller.org/en/stable/license.html) applies to the bootloader. |
| Qt 6.12.1, PySide6 and Shiboken | Separate dynamic libraries and plugins remain replaceable. LGPLv3 and GPLv3 texts included. The wheels supplied commercial reference files. Supply matching sources and build details, including any downstream changes. Review [Qt obligations](https://www.qt.io/development/open-source-lgpl-obligations) and [component notices](https://doc.qt.io/qt-6/licenses-used-in-qt.html) for the actual modules and plugins. |
| Qt PDF | The Python wheel is 6.12.1.140 and Qt6Pdf.dll reports 6.140.0.0. Verify the [6.140.0 source](https://download.qt.io/official_releases/qtwebengine/6.140/6.140.0/src/) against the binary. Include the [PDFium and third-party notices](https://doc.qt.io/qtpdf/qtpdf-licensing.html). No WebEngine browser binaries are present. |
| Windows runtime | This candidate omits Windows 11 [system UCRT](https://learn.microsoft.com/en-us/cpp/windows/universal-crt-deployment?view=msvc-170) copies. MSVCP and VCRUNTIME files remain, including a renamed NumPy runtime. Verify [redistribution rights](https://learn.microsoft.com/en-us/cpp/windows/redistributing-visual-cpp-files?view=msvc-170) and file origins, or redesign packaging around an installed prerequisite and retest. |
| Other native code | CPython 3.14.11 license included. Pillow notices cover multiple codecs and NumPy includes OpenBLAS notices. Reconcile the actual binary inventory against these files. Verify remaining notices for software OpenGL, SQLite 3.55.0, libffi and OpenSSL 3.5.10. |

### Collect upstream sources for review

To reproduce the source check from the project root, use the following command. The first download needs roughly 630 MiB of network traffic.

```powershell
.\.venv\Scripts\python.exe -m release.qt_sources
```

The [collector](../release/qt_sources.py) reads only the five specified upstream archives. It compares each download with a pinned SHA-256 from the official Qt mirror list, skips matching copies and refuses conflicting files. See [Qt modules](https://download.qt.io/official_releases/qt/6.12/6.12.1/submodules/), [bindings](https://download.qt.io/official_releases/QtForPython/pyside6/PySide6-6.12.1-src/) and the Qt PDF source above. Downloads stay in ignored `build/qt-sources`. The collector does not extract files or publish anything. The separate local review read the downloaded archives without executing their contents. Keep source availability and build instructions under review before distributing a binary.

## Source setup trial on 2026-12-29

The [per-user setup](SETUP.md) ZIP contains the project's own source and installation instructions. Users fetch uv, Python and the locked dependencies directly. No third-party binaries or separate Qt source archives are included. Keep the portable ZIP on hold.

The owner reported successful installation and launch with the setup ZIP. Its SHA-256 matches the [setup release notes](BETA-SETUP.md). The trial did not establish whether the machine had a clean account or preinstalled Python. Additional beta checks include installation on a second Windows 11 x64 PC without Python, offline relaunch from the desktop shortcut and library preservation after removal. Rebuild and repeat the trial for changed package inputs.

## GitHub handoff

- **Source-only option.** Use the [source preview notes](BETA-SOURCE.md) with the reviewed source commit. The source at 9d272b9 was exported with git archive and installed in a fresh virtual environment from cached, hash-checked wheels. Dependency checks, startup and normal shutdown passed. This covers the current public source baseline, not the pending local packaging changes. Mark the release as a pre-release and attach no Windows package. Reserve a new tag for any later, changed build.
- **Source setup option.** After a successful connected trial, publish only the reviewed `-setup-win-x64.zip` asset and its checksum with the matching source tag. Include first-install requirements and the unsigned script warning from the setup guide.
- **Portable Windows option.** Resolve the binary review items above and finish the [Windows checks](RELEASE.md#checks-still-needed-before-distribution). Repeat the native suite if packaging or application code changes. Rebuild with the final notices and source instructions. Verify the exact replacement ZIP and regenerate its checksum. Use the [Windows notes](BETA-WINDOWS.md) only after the package is cleared. Attach the verified ZIP, checksum, corresponding source and any required build or relinking information.
- Obtain the owner's approval before publishing. Use one immutable tag per release. Do not move an existing tag or overwrite a published asset.
