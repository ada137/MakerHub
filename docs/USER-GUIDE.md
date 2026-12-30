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
4. For manufacturing, start with a product. Add Materials and Machines when you want to track inputs. Review the quantities, units, finished stock and cost effect before posting. Use Sales for revenue and returns. A stock movement alone changes the quantity without booking revenue.
5. Label… previews a product label and can save a PDF. Print at 100% and check dimensions on a sample. Dashboard shows current activity. Reports can save CSV or Excel copies. Keep exports private.

## Plan and record production

The Production Refresh applies to the updated source. Make a verified backup before accepting the library upgrade. Older builds may be unable to open the upgraded library.

1. Open Production → Plan job or the product's Production tab. Enter a target of 5, check the date and stock location and choose No recipe. You can add details later. Plan with any unarchived product. Start is optional. Before starting, More actions → Change product lets you choose another product and review its stock location, recipe and estimate.
2. Select the job and enter 3 accepted and 1 rejected. Save progress. The three accepted pieces are already available in Inventory. Progress is 60% with two more needed. These fields are totals so far. Repeating the save adds nothing. Reducing accepted output requires a reason and enough stock in the original location.
3. Save 5 accepted to reach 100%. The job stays open until you choose Complete. Verify the completion date and both counts, including zeros. Reports use the posting date of each inventory change and count the batch on its completion date. Review actual quantities including waste and batch time, then confirm. Explain any difference between accepted and target. Finish early keeps the original target. Extra pieces enter stock. All rejects have no unit cost.
4. To record work without a plan, choose Record production. The review uses the accepted total as its target, or the processed quantity if everything was rejected. Cancelling leaves no job. Insufficient stock blocks the whole confirmation and preserves earlier saves.
5. Under More actions, Cancel job preserves progress. Delete job permanently removes an unfinished job without stock history. Delete from list archives one with stock history. Find these jobs under Show to restore them. Reverse job corrects an entire completed batch once. Sales are independent and may prevent reversal.

**Recipes.** Edit job switches or detaches a version. Edit recipe starts with This job only. To reuse the steps, publish a version and check any other plans to update. Review their estimates and pinned files. Save as recipe opens actual work for editing. Check the per-piece allocation of waste and the batch time. Quantity suggestions round up at material precision, including whole pieces.

**Settings → Production.** By default, planning needs neither a recipe nor an estimate. Cost tracking and direct recording are on. You can require a saved recipe, an estimate, actual material use or production time. Planning rules affect new plans. Turning off tracking hides production prices, pauses the estimate requirement and preserves past costs. Batches made while tracking is off stay unpriced until you add a cost.

**Costs.** Choose calculation, enter a full batch amount or skip. A manual total includes all inputs. Missing prices can leave a partial calculation. Enter a manual zero for a free batch. Add cost or Correct cost records a dated revision and reason. Calculation for a revision uses recorded quantities and times with current profile rates. Reports and exports show the latest amount once. Use as estimate separately to adopt a known cost for future sales. Earlier sales stay unchanged.

**Inventory.** Use Remove from stock with a reason or select Personal use, Gift or Prototype / testing. Only Record sale creates revenue. It deducts stock itself. Never remove the same pieces in advance.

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
