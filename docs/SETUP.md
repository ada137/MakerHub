# Install MakerHub on Windows 11 x64

This beta installs for the current Windows user. No administrator access, preinstalled Python or Git is needed. The setup package contains MakerHub source code and setup scripts. The first run downloads several hundred MB. Allow 2 GB of free space on the system drive.

## First use

1. Download the setup ZIP and its checksum from a trusted source. Check the SHA-256 with PowerShell using `Get-FileHash .\MakerHub-0.10.0-beta.1-setup-win-x64.zip`. Stop if the hash differs.
2. Choose **Extract All** into a new local folder. Open the extracted folder and double-click **Install MakerHub.cmd**. Keep the subfolders together. The script is unsigned. If Windows or organizational policy blocks setup, leave protections enabled.
3. Review the destination and press **Y** to install. Leave the window open until the checks finish. You can choose a desktop shortcut and whether to open MakerHub now.
4. Choose **Create library** and make a test library on a fixed local NTFS drive outside the program, installation, download and sync folders. Try copies of your designs first. See the [user guide](USER-GUIDE.md) for the application workflows.

After installation, launch offline with the desktop shortcut. If you declined it, open `%LOCALAPPDATA%\Programs\MakerHub\0.10.0-beta.1` in Explorer. Read `installed.txt` for the active environment folder. Inside that folder use the MakerHub shortcut or `Scripts\makerhub.exe`. The extracted setup folder is no longer needed.

## What setup changes

- Setup checks uv 0.14.0 from PyPI, uses it to obtain a private CPython 3.14.11 from Astral, and verifies the Python launcher. It requests no PATH change or Python registry entry. The private interpreter must remain in place.
- Python creates a separate virtual environment. pip checks the pinned wheel hashes and installs from PyPI. The MakerHub package is built locally from the included source. The program itself remains offline. Your network must allow PyPI and Astral downloads and their file hosts during setup.
- Installed files stay under `%LOCALAPPDATA%\Programs\MakerHub`. The optional desktop shortcut may sync if Windows redirects the desktop. Existing desktop shortcuts are preserved. No existing library is imported by setup. When opened, MakerHub uses its normal profile and may reopen the previous library.
- MakerHub is licensed under GPL-3.0-only. See the included LICENSE. Independently downloaded packages have their own licensing terms. The project owner directed development and reviewed milestones. ChatGPT 6.3 Astra wrote application code, tests and documentation.

## Retry, update or remove

If setup fails, note the first error. Check storage and network access. Rerunning the same release verifies an existing successful installation or starts a fresh environment. Failed attempts can leave unused folders. A checksum mismatch requires investigation. Do not ignore it or substitute arbitrary downloads.

Before an update, close MakerHub and make a verified backup. Keep the previous version and a compatible library copy for rollback. New versions use separate folders.

To remove this version, close MakerHub, remove its own shortcut and remove only its version folder under `%LOCALAPPDATA%\Programs\MakerHub`. Remove the shared private runtime and uv file only after all versions have been removed. Keep your library, backups and the separate `%LOCALAPPDATA%\MakerHub` settings folder.
