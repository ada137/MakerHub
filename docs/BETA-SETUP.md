# MakerHub 0.10.0 Beta 1 for Windows

Organize your 3D printing, laser and CNC projects in one local library. Preview designs, estimate production costs, track stock and sales, print QR labels and export reports. MakerHub runs offline after installation.

## Install on Windows 11 x64

1. Under **Assets**, download **MakerHub-0.10.0-beta.1-setup-win-x64.zip** and its `.sha256` file. GitHub's automatic source archives are for developers.
2. In the download folder, run `Get-FileHash .\MakerHub-0.10.0-beta.1-setup-win-x64.zip` in PowerShell. Compare the SHA-256 with the value below. Stop if it differs.
3. Choose **Extract All**, open the extracted folder and double-click **Install MakerHub.cmd**. The script is unsigned. If Windows blocks it, leave security protections enabled and report the issue.
4. Press **Y** to install for your account. Choose whether to create a desktop shortcut and open MakerHub. Start with a new test library on a local NTFS drive outside synced folders.

```text
fa43906652cdcf191a829956a8f69b738d946fb5257ffadf1ebaac0b66431677
```

Allow 2 GB of free space and several hundred MB of internet downloads for the first installation. Setup obtains a private copy of Python and the required packages. No separate Python or Git installation is required.

## Beta precautions

Use copies of your designs. Back up existing libraries before opening them. Backups are unencrypted and omit linked originals. Scheduled backups require the library to be open. See the [setup and removal guide](https://github.com/ada137/MakerHub/blob/v0.10.0-beta.1/docs/SETUP.md) and [user guide](https://github.com/ada137/MakerHub/blob/v0.10.0-beta.1/docs/USER-GUIDE.md).

[Report an issue](https://github.com/ada137/MakerHub/issues) with your Windows version and steps to reproduce it. Remove personal paths and business data first.

MakerHub is licensed under GPL-3.0-only. The project owner directed development and reviewed milestones. ChatGPT 6.3 Astra wrote application code, tests and documentation.
