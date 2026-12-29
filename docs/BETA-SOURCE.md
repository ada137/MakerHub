# MakerHub 0.10.0 Beta 1 — Source preview

MakerHub is a single-user, offline Windows application for organizing 3D printing, laser and CNC projects. Keep design revisions, material costs, production jobs, stock and sales in one local library.

**This pre-release contains source code only.** GitHub’s ZIP and tarball contain the project files. There is no ready-to-run Windows executable in either archive.

## Getting started

1. Download the source ZIP and extract it to a local folder.
2. Use Windows 11 x64 and standard CPython 3.14 x64. Follow **Run from source** in the included README. The first dependency download requires internet access.
3. Create a disposable library on local NTFS storage outside the checkout and synced folders. Try the steps in `docs/TEST-CHECKLIST.md` with copies of your designs.

You can try bulk import, file previews, production costing, inventory, sales and returns, QR labels, spreadsheet reports and backup recovery. The application does not control machines.

## What to watch for

Use test data first. Back up existing libraries before opening them. Backups are unencrypted and do not include linked originals. Automatic backups require an open library. Native graphics, printing and accessibility may vary between PCs. Some filesystem tests require permissions to create junctions and hard links.

[Report an issue](https://github.com/ada137/MakerHub/issues) with the steps to reproduce it. Please remove private paths and business data first.

MakerHub is licensed under GPL-3.0-only. The project owner directed development and reviewed milestones. ChatGPT 6.3 Astra wrote application code, tests and documentation.
