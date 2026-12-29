# MakerHub 0.10.0 Beta 1 for Windows

MakerHub keeps design files, production costs and stock together in a local workshop library. It works offline on Windows 11 x64 and requires no account.

## Try it

1. Download `MakerHub-0.10.0-beta.1-win-x64.zip` and the matching `.zip.sha256` file. No Python installation is needed.
2. Run `Get-FileHash .\MakerHub-0.10.0-beta.1-win-x64.zip -Algorithm SHA256` in PowerShell. Compare the entire hash with the checksum file before extracting. This beta is unsigned. Keep Windows security protections enabled.
3. Choose **Extract All** into a new local folder and open `MakerHub.exe`. Leave the other files beside it.
4. Choose **Create library** on a local NTFS drive, outside OneDrive and other synced folders. Start with copies of a few designs.

## What to explore

- Import folders, preview 3D models and organize revisions.
- Estimate a batch, record materials used and check the new stock balance.
- Record a sale or return, print QR labels and export CSV or Excel reports.
- Make a backup and test restoring it to a new folder.

## Before using your own collection

This is a single-user beta. Make a verified backup before opening an existing library. Keep the previous application and a compatible copy of your library for rollback. Automatic backups start off and run only while the library is open. Backups are unencrypted. Save externally linked files separately.

Graphics performance can vary. A static preview may appear if interactive rendering is unavailable. Physical printing, accessibility and mixed-DPI displays need more testing.

[Report an issue](https://github.com/ada137/MakerHub/issues) with your Windows version, steps, expected result and actual result. Remove personal paths, customer information and proprietary designs from attachments.

MakerHub is licensed under GPL-3.0-only. The project owner directed development and reviewed milestones. ChatGPT 6.3 Astra wrote application code, tests and documentation.
