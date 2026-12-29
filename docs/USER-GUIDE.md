# MakerHub for Windows

0.10.0 Beta 1 · Windows 11 x64 · English · Works offline

## Open MakerHub

1. Close any running MakerHub window. This beta is unsigned. Check the ZIP's SHA-256 against the checksum from the trusted release source before extracting. If the values differ or Windows blocks the app, stop and report the issue. Leave Windows protections enabled.
2. In File Explorer, right-click the ZIP and choose Extract All. Pick a new, short local path outside synced folders and libraries. Keep the whole versioned folder together.
3. **Setup ZIP** users should follow `docs/SETUP.md` and run **Install MakerHub.cmd** with an internet connection. Afterwards, open the installed shortcut offline. **Portable ZIP** testers can double-click **MakerHub.exe** offline. Keep MakerHubPreview.exe and the _internal folder beside the portable app.
4. Choose Create library. Enter a new name such as Workshop test and choose an existing parent folder on a fixed local NTFS drive. Store it separately from the program, Windows settings, OneDrive and other sync locations. Use a disposable library for your first run.

Open library expects a complete library folder. Keep the database, marker, lock file, assets and photos together. Never edit these files directly. Only one session can use the library at once. Library details shows the active path. Switch library lets you change it.

## Try a project

- Press Ctrl+N to create a product. Add a name and a tag. Use Images to add a cover. If there are no photos, a saved 3MF image can supply the cover, followed by a generated STL or OBJ preview. One plate may represent a larger project. A static image is available when interactive graphics cannot start.
- For a batch, choose Library → Import… or press Ctrl+I. Select one product per file for independent designs. Select one product per folder for grouped plate files, or one per immediate subfolder for a parent containing multiple laser projects. Check skipped files, names, duplicates, roles and suggested technologies before confirming. You can also add files to an existing product.
- In Files, choose Add files… and try two designs as Managed copy and Production-ready. This preserves the originals. Add revision… keeps older versions. An External link depends on the original path. Use Check files and Relink… if it moves. Snapshot… captures a managed copy.
- Restart. Press Ctrl+F and search for the tag. Open the product and choose Copy production set…. Inspect the destination, especially if Windows syncs your Desktop. Use Change folder… to select an empty export folder. Check both files there.
- Use Settings to select System, Light or Dark. Tab and Shift+Tab move focus. Space operates buttons. In an interactive model use the arrow keys to rotate, Shift+arrows to pan, + or − to zoom, F to fit and R to reset.

## Stock, costs and sales

1. Check Settings → Library currency first. The default is CZK with two decimal places. Saving the first money value, even zero, locks the currency.
2. In Stock → Record movement…, enter Opening 5 at Default, then Use 2 there. Expect 3 on hand. To correct a mistake, use Reverse… and record the right movement. History stays visible.
3. In Costs → Edit costs…, enter a manual unit cost of 26 and sale price of 100. Use Batch estimate for material, machine and labor estimates. Blank can mean unknown. Enter zero only for an actual zero.
4. For manufacturing, set up Materials and Machines before recording a Production job. Review the quantities, units, finished stock and cost effect before posting. Use Sales for revenue and returns. A stock movement alone changes the quantity without booking revenue.
5. Label… previews a product label and can save a PDF. Print at 100% and check dimensions on a sample. Dashboard shows current activity. Reports can save CSV or Excel copies. Keep exports private.

## Make a backup

Choose Settings → Back up now… and a private local folder, preferably on another drive. Check the estimated size and exclusions. Select Create backup and wait for verification. Keep a separate copy of every externally linked file.

A .mhbackup file is unencrypted. It includes business records, prices, external paths, saved theme, photos and managed file history. Anyone who can access the package may read these. Use only trusted backups.

For scheduled copies, open Settings → Automatic backups → Set up…. Choose a separate folder, local time and number to keep. Scheduling starts off. It runs only with MakerHub open and this library active. A missed time triggers one catch-up. Check Last verified after Run now. A failed run leaves older copies available. Pausing preserves existing copies. A restored library needs its own setup.

## Restore or recover

1. Preserve the original folder. Select Settings → Restore…, including from the opening screen if the original cannot open. Select the trusted .mhbackup file, an existing local parent and a new folder name.
2. Review the counts, linked file exclusions, space and optional theme. With an active library, choose a safety backup destination and select Back up current and switch. If that safety backup fails, resolve the issue before retrying. Without an active library, select Open restored library.
3. Confirm the new path under Library details, then check a cover, file versions, stock, costs and history. Restart to confirm. The original and restored folders share an ID but change independently. Check links and enable a new schedule if needed.
4. If interrupted, preserve both folders and any recovery files. Confirm which folder you are opening. Never delete a lock file to force access. If a package fails verification, try a separate verified copy.

## Update or remove the app

If you ran **Install MakerHub.cmd**, follow the update and removal steps in `docs/SETUP.md`. Removing the extracted setup files leaves the installed app in place. The backup and database precautions below apply to both editions.

### Portable edition

Make and test a backup in the previous version before updating. For an older version without backups, close it and keep a complete separate copy of the library folder. Close MakerHub, keep the old program folder and extract the new ZIP to a different folder. Open the new executable. If prompted about a database upgrade, check the path and backup first. Cancelling leaves the original database alone.

Upgrading saves a database snapshot in recovery. That snapshot alone cannot restore the photos or files. To roll back, use the previous executable with a compatible pre-upgrade library copy or a backup made by that version. Do not open an upgraded library in an older version.

To remove the app, close it and remove only the extracted program folder after checking your library and backup paths. Settings and logs remain under %LOCALAPPDATA%\MakerHub. Replacing the program does not reset them. For a failed launch, check that the full ZIP was extracted. Note the build version, the last action and the error message. Review local logs for private details before sharing anything.
