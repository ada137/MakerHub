# MakerHub

MakerHub is an offline Windows app for makers who want to keep their design files, production costs and stock in one place. It supports 3D printing, laser cutting and engraving, CNC work and custom processes. One person manages a local library without an account or cloud service.

Imagine a customer reorders a set of coasters. Open the product to find the design revision you used, check how many sets are left and estimate the cost of another batch. When you finish the batch, record the materials used and the pieces produced. A later sale updates stock and shows up in your margin report.

| Library in light mode | Dashboard in dark mode |
|:---:|:---:|
| [![Empty library with import, search and product controls](docs/screenshots/library.png)](docs/screenshots/library.png) | [![Empty dashboard showing stock and job counts](docs/screenshots/dashboard.png)](docs/screenshots/dashboard.png) |

Both screenshots show a new, empty library. Select an image for a full-size view.

## What you can do

- **Organize designs.** Import folders in bulk, tag products, preview supported files and keep revisions or read-only links to originals.
- **Plan and record production.** Estimate batch and unit costs, track material use and keep historical job costs when prices change.
- **Manage stock and sales.** Track quantities by location, spot low stock, print QR labels and record sales and returns.
- **Review results.** Check the dashboard and export reports to CSV or Excel.
- **Protect your library.** Create verified backups manually or schedule them while the library is open.

MakerHub tracks workshop activity. You still use your own design, slicing and machine-control software.

## Project status

**Version 0.10.0 Beta 1** targets Windows 11 x64. Use a test library and copies of your designs while evaluating the beta. Back up any existing library before opening it.

Look for **MakerHub-0.10.0-beta.1-setup-win-x64.zip** under [Releases](https://github.com/ada137/MakerHub/releases). Follow the [Windows setup guide](docs/SETUP.md) to verify the checksum, extract the ZIP and run **Install MakerHub.cmd**. This unsigned script downloads a private copy of Python and the required packages for your account, then offers a desktop shortcut. Allow several hundred MB of downloads and 2 GB of disk space. MakerHub works offline after setup.

## How MakerHub was built

The project owner defined the workshop workflows, chose features and reviewed milestones. **ChatGPT 6.3 Astra wrote application code, tests and documentation** as part of that development process. MakerHub runs offline and does not require ChatGPT or an API key.

## License

Copyright (C) 2026 ada137 and MakerHub contributors.

MakerHub is free software under the [GNU General Public License, version 3 only](LICENSE) (GPL-3.0-only). You can use it in a commercial workshop and sell the things you make. You can also share, modify or sell copies of MakerHub. When distributing covered versions, keep the license and notices, license covered modifications under GPLv3 and provide corresponding source as required by the license.

MakerHub comes without warranty to the extent permitted by law. [Third-party components](release/NOTICES.txt) retain their own licenses.

## Run from source

On Windows 11 x64, install standard CPython 3.14 x64 and open PowerShell in the repository root. These commands create a new development environment. The wheel download needs package access once. Omit it when the hash-matched wheel directory is already available.

```powershell
py -3.14 -m venv .venv
.\.venv\Scripts\python.exe -m pip download --only-binary=:all: --require-hashes -r requirements/development.txt --dest .tools\wheels
.\.venv\Scripts\python.exe -m pip install --no-index --find-links .tools\wheels --require-hashes -r requirements/development.txt
.\.venv\Scripts\python.exe -m pip install --no-index --no-build-isolation --no-deps -e .
.\.venv\Scripts\python.exe -m pip check
.\.venv\Scripts\python.exe -m makerhub
```

## First steps

Choose **Create library** and select a new folder on a local NTFS drive outside the repository and synced folders. Try a sample product and a small batch before importing your collection.

Automatic backups start off. Backup files are unencrypted and include managed files. Back up the originals of linked files separately. See the [user guide](docs/USER-GUIDE.md) for setup and recovery. The [test checklist](docs/TEST-CHECKLIST.md) walks through an import, stock changes and a restore.

## Further reading

- [User guide](docs/USER-GUIDE.md) and [preview formats and limits](docs/VIEWER.md)
- [Architecture](docs/ARCHITECTURE.md), [roadmap](docs/ROADMAP.md) and [design decisions](docs/DECISIONS.md)

<details>
<summary>Private build instructions and detailed workflow walkthroughs</summary>

Try the [short test checklist](docs/TEST-CHECKLIST.md) with your own samples or use the worked examples below.

## Start the Windows app

In this prepared workspace, open `dist\MakerHub-0.10.0-win-x64\MakerHub.exe`. The app and preview worker are already extracted. Keep the whole folder together. If using the ZIP, first choose **Extract All** into a new local folder. Python is included. The generated files stay local and are excluded from Git.

For a first test, choose **Create library** in a separate local folder. Before opening an existing library, review [upgrade and recovery instructions](docs/USER-GUIDE.md#update-or-remove-the-app). Phase 9 libraries require no schema change. To avoid reopening a previous session, run this from the project directory in PowerShell.

```powershell
$reviewProfile = [System.IO.Directory]::CreateTempSubdirectory("makerhub-review-")
.\dist\MakerHub-0.10.0-win-x64\MakerHub.exe --profile $reviewProfile.FullName
```

Try [bulk import](#review-bulk-import) or [automatic backups](#review-automatic-backups). Earlier walkthroughs cover [Dashboard and Reports](#review-reports), [sales, returns and labels](#review-sales-and-labels), [production](#review-production), [file previews](#review-file-previews), [the MVP](#review-the-mvp), [file management](#review-file-management) and [the catalog](#review-the-catalog).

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

## Review automatic backups

Phase 8 libraries open without a database upgrade. Automatic backups start **off**. Use a disposable library for your first test.

1. Open **Settings → Automatic backups → Set up…**. Choose a private local parent folder outside libraries and sync folders, preferably on another drive. MakerHub shows the new subfolder with the library name and a unique suffix. Check both the path and the estimated space.
2. Keep the suggested **18:00** local time and **7** copies, or change them. For a quick test, set the time two minutes ahead and **Keep** to **2**. Choose **Enable backups**. Return to Library and leave it open with no dialog active. The app checks about every 15 seconds and shows progress while creating and verifying the backup.
3. Check **Last attempt** and **Last verified** under Settings. Choose **Run now** twice. With a limit of two, only the newest two verified automatic packages should remain in that test folder. **Back up now…** under **Backup and restore** creates an independent manual copy. Manual and restore safety copies are always excluded from automatic cleanup.
4. To check a missed time, schedule a future run, close MakerHub before it is due and reopen that library afterward. Expect one catch-up. To check failure handling, rename the disposable backup folder while idle and choose **Run now**. The warning should keep the prior verification time. Restore the original folder name and choose **Retry now**.
5. To test recovery, use **Settings → Restore…** with a trusted automatic `.mhbackup` file. Follow the [restore steps](#backup-and-restore), choose a new folder and save the required safety copy. The restored library starts with scheduling off. Use **Turn off** in the original library when your test is over.

### What the schedule does

- A daily run needs MakerHub running with that library open. There is no Windows background service. An overdue run waits for other operations and dialogs to finish. A missed period results in a single catch-up. After a failed attempt, retry explicitly or wait for the next daily time.
- Each backup is a **full, unencrypted copy** with business data, file paths, the portable theme and all managed originals and revisions. Back up linked files separately. Allow room for the retained copies, one additional full copy and temporary verification space. The estimate changes as your library grows.
- **Edit schedule…** changes the time or retention (1–365 copies). Reducing the limit takes effect after a new successful backup. Choosing a new destination starts a fresh folder and leaves the previous one intact. Turning off scheduling preserves files.
- Keep the original folder and its ownership marker together. A missing, changed or replaced folder stops scheduled writes. Reconnect it or select a new destination. A cleanup warning means older copies were preserved when ownership could not be established. Check available space before the next backup.
- Schedules belong to the local profile and the specific library folder. Moving, copying or restoring a library requires a new opt-in. Use MakerHub 0.9.0 or later to restore the new automatic package type.

## Review reports

The app still opens in **Library**. Phase 8 uses the Phase 7 database unchanged. For a self-contained check, create a new test library and keep CZK with two decimal places.

1. Create **Coaster set**. In **Stock → Stock settings…** set **Reorder at** to **3**. Record an opening of **5** pieces. In **Costs → Edit costs…** set manual unit cost **26** and sale price **100**.
2. In **Sales → New sale**, sell **3** pieces with a **1 CZK** discount on the line. Set the sale date to yesterday. Record a return of **1** piece today through **Return items…**.
3. Open **Dashboard**. Expect one product, three pieces on hand, one low stock alert and a return at the top of recent activity. Alerts combine all locations. An archived product keeps its balance and history and drops out of alerts.
4. Choose **View reports → Sales and margins**. Switch between **Entries** and **Daily totals**. Select **Today**, then try **Custom dates** with both dates set to yesterday. The endpoints are included.

| Business dates | Net pieces | Net revenue | Cost | Estimated margin |
|---|---:|---:|---:|---:|
| Yesterday | 3 | 299.00 CZK | 78.00 CZK | 221.00 CZK |
| Today | −1 | −99.67 CZK | −26.00 CZK | −73.67 CZK |
| All dates | 2 | 199.33 CZK | 52.00 CZK | 147.33 CZK |

A price change leaves the saved sale and refund intact. An outstanding sale with no saved cost shows **Unknown** for cost and margin. Check **Entries** to find the affected lines. The **Sale** and **Return** movement reasons under **Stock** only adjust inventory. Record money through **Sales**.

### Check the other reports

- **Stock on hand** and **Material stock** show current balances by location. Each row repeats the item's overall status and threshold. Use **Stock movements** and **Material movements** for signed changes over a date range.
- Follow the [production walkthrough](#review-production). In **Production**, the **Good** column shows each accepted stock change on its posting date. Check the completion row for rejects, time in seconds and the latest batch cost. A reversal removes the net output and offsets the completed batch on the reversal date.
- **Material use** shows consumption as positive and corrections as negative. Job steps and standalone use count once each. Daily totals keep g, mL, mm² and pieces separate. Current material stock uses the unit chosen for each material.

### Save a report

Choose **Export CSV…** or **Export Excel…** and a new filename outside the library. You get the displayed table, including columns to the right, with the selected dates and grouping. Use **Entries** for references, notes and posting IDs. Existing files are protected.

Excel files preserve text as text. For CSV, import as UTF-8 with a comma delimiter and double-quote text qualifier. A protective apostrophe precedes text that could start a spreadsheet formula. Real negative amounts stay numeric. To test, enter `=2+2` as a sale note and export the entries. Expect literal text in Excel and `'=2+2` in the CSV. Keep exports private if notes or prices are sensitive.

## Review sales and labels

Use a **new test library** with default CZK and two decimal places. For an existing library, [keep a verified backup before upgrading](#review-production). The refreshed source asks for approval to upgrade older folders to `0007_job_progress`. You can also restore an older backup from Phase 4 onward to a separate folder. Only the restored copy is upgraded.

### Test a label

1. Create a product such as **Coaster set**. In the product's **Stock** tab record an opening of **5** at Default. In **Costs → Edit costs…**, set manual unit cost **26** and sale price **100**.
2. Open **Label…** in the product window. Start with **60 × 35 mm**. Tick **Include price** if you want it printed. Change the dimensions or try **Actual size on screen**. Choose **Save preset…** to reuse these dimensions and price setting in this library. A preset uses each product’s own price. The preview comes from the PDF itself. A long name may need more room.
3. Choose **Save PDF…** and a new filename outside any library. No existing file is replaced. Each page contains one label. Print at **100%** without page fitting. For **Print…**, check the selected printer and paper first. Screen calibration and printer margins vary. Test a single label before printing more.
4. Scan the QR into **Library** search and press Enter. Alternatively, in **Sales → Open product…**, use the scanned text, the UUID shown in Overview or the full `MH-000001` style number. A keyboard-style scanner works. Without a scanner, prefix the product's UUID without hyphens with `makerhub:v1:product:`. Use lowercase hexadecimal digits. Rename the product and try the same code again. It still finds that product. MH numbers are local to the open library.

### Test sales and returns

1. Choose **Sales → New sale** or use a product's **Sales** tab. Select the product or scan its label into the sale. Enter quantity **3**, unit price **100** and a **1 CZK** discount for the entire line. Set the date and optional reference or note.
2. Choose **Review sale**. Expect 5 → 2 pieces, 299 CZK revenue, 78 CZK cost and 221 CZK estimated gross margin. Cancel to check the basket without saving. Review again and choose **Record sale**. Change the product cost, then use **View sale…** to check the saved cost.
3. Use **Return items…** for one piece. Expect a **99.67 CZK** refund and three pieces on hand. Return the next two individually for **99.66** and **99.67 CZK**. Alternatively, **Reverse sale…** returns all remaining pieces in one step. With everything returned, the balance is five and no further return is allowed.
4. Try a basket with a second product. Insufficient stock on either line blocks the whole sale. Leave the second product's cost blank to check the warning and unknown estimated margin. Enter a price on the line if the product has no saved sale price.

**Stock-only entries** marked Sale or Return in the Stock tab affect quantities only. Use Sales for revenue, margins and linked refunds. The amounts are local records. MakerHub does not invoice, handle payments, calculate VAT or send money.

## Review production

Use a **new test library** and a product with no finished stock. No printer connection or real files are required. The example uses the default currency of CZK with two decimal places. Check **Settings → Library currency** before saving prices.

**Upgrading an existing library** requires approval in the app. Before upgrading, keep a separate complete copy of the closed library or make a verified backup in the previous version. The upgrade saves a database snapshot under `recovery`. This snapshot excludes photos and files. Earlier versions may no longer open an upgraded library. To try an existing backup without upgrading the original, use **Settings → Restore…** and choose a new folder.

### Quick jobs in the refreshed source

These changes are for source review. Previously packaged builds retain their original workflow. See the [production guide](docs/USER-GUIDE.md#plan-and-record-production) and [approval plan](docs/PRODUCTION-PLAN.md).

- Plan five pieces with **No recipe**. Save three accepted and one rejected twice. Expect 60% progress and three on hand. Increase rejects alone and verify progress is unchanged. At five accepted the job stays open. Correct to four with a reason.
- Plan 100 of another product. Save 25, record a sale of ten from Inventory, then save 45. Expect 35 on hand. Finish early without changing the target. Check the differences in Reports, then review the batch cost history. Use **Show** to find closed or cancelled jobs.
- In **Settings → Production**, try requiring a recipe or estimate, toggling cost tracking and requiring actual consumption or time. Try **Record production** with a third product. Test a private recipe edit before publishing to selected plans.

### Resin example

1. In **Materials → New material**, enter **Grey resin**, type **UV resin**, unit **L**, price **500**, low at **0.1** and location **Default**. Save, then choose **Record movement… → Opening**. Enter **250 mL**. The available stock is now **0.25 L**.
2. In **Machines → New machine**, enter **Resin printer**, technology **SLA**, power **100 W** and hourly rate **20**. Leave **Hourly rate includes electricity** clear.
3. Open the product in **Library → Production → New recipe…**. Name it **Resin batch**. Add a **Print** step using the printer for **2 h**. Add **25 mL** of Grey resin per piece. If you have a managed file, you can tick a specific revision here. Add a second, manual **Wash** step. Save the recipe.
4. Choose **Plan job…** for **5** pieces at Default. Check the date before saving. Planning leaves stock unchanged. Return to the job from the **Production** sidebar or the product tab.
5. Choose **Complete…**. Enter **4** accepted and **1** rejected. Explain the shortfall, for example **One failed print**. Leave extras at zero. On **1. Print**, enter electricity **5** CZK/kWh. Select the resin line and **Edit…** the planned **125 mL** to **150 mL** to include waste.
6. Choose **Review completion**. Expect **100 mL** of resin left, **4** pieces in stock, **116 CZK** per batch and **29 CZK** per accepted piece. The batch includes 75 CZK resin, 40 CZK machine time and 1 CZK electricity. **Cancel** returns to the form without posting. Choose **Complete job** to record everything together.
7. Check **Materials** for the low-stock alert. Change the resin price, then choose **Production → Show → Completed → View record…**. The original costs stay the same. **Use as estimate…** is optional. It selects a known unit cost while keeping the manual cost and sale price.
8. To correct the example, choose **Reverse job…**, check each balance and give a reason. Expect 250 mL of resin and zero finished pieces. Reversal retains the record and any estimate you separately selected. If needed, change that choice under **Costs**. Record a replacement as a new job.

A shortage blocks all changes, including a reversal that would take finished stock below zero. Missing prices give an unknown cost. If all pieces are rejected, record zero accepted and five rejected. The job still uses the recorded materials and has no cost per accepted piece. A different accepted count from the target needs a note.

## Review bulk import

Open **Library → Import…** or press **Ctrl+I**. Add files or folders from the picker, or drop them into Library or the selection screen. Keep the original structure. The grouping choice controls how many products you get.

| Your selection | Choose | Result |
|---|---|---|
| Several independent 3MF, STL or DXF designs | One product per file | One editable draft per file. A folder in this mode includes every nested file separately. |
| A resin project with a CHITUBOX file and two CTBs | One product per folder | One draft with all three attachments. Select several project folders to make several drafts. |
| A parent containing three laser projects with nested thickness and kerf folders | One product per immediate subfolder | Three drafts. Nested folders stay with their project. Check **Skipped** for loose files at the root and any empty or unreadable folders. |
| New files for a saved product | Add to an existing product | Search by name or ID. The product keeps its ID, metadata, revisions and chosen cover. |

1. Select the grouping mode and name cleanup options. **Review files** scans and hashes the selection. Nothing is imported yet. Choose the folder mode explicitly when dropping a project folder.
2. Check suggested names, categories and roles. 3MF usually suggests FDM, CHITUBOX and CTB suggest SLA, and DXF, SVG and LightBurn suggest Laser. A plain STL or OBJ suggests general 3D printing unless the folder or project gives a stronger clue. Press **F2** to rename. Select several product rows to **Merge into first** or **Exclude**. Merging keeps the first row’s details. Original names and bytes stay unchanged.
3. Select a file to see its preview and path. Change roles for selected files, or flag JPEG, PNG or WebP files with **Add to gallery**. The gallery needs an extra managed copy, even for links. Use **Next match** to find identical contents. Choose **Skip**, **Import anyway** or **Attach to existing…**. You can decide all matches together. Matching product names have a separate choice to keep distinct IDs.
4. **Properties** starts with all included products selected. Edits check the affected fields. Use **Apply to selection**, then select a smaller set for overrides. **Review import** also applies pending edits. Managed copies are the default. External links rely on the originals staying accessible in their current locations.
5. Check the file mapping, skipped items, required space and any extra image copies. **Back** and **Cancel** are available before **Import**. During import, Cancel keeps completed products and rolls back the current group. The result lists product IDs and errors per file. Fix source problems, then use **Review unfinished** to retry only incomplete groups.

After an interruption, reopen the library for recovery and scan the selection again. Review matching content before importing. Completed products persist, but unsaved wizard edits live only in the open dialog. For direct additions, **Library → Attach files…** and the product’s **Files** tab remain available.

## Review file previews

1. Create a test product without photos. In **Files → Add files…**, import a small STL or OBJ as a managed copy. Select it and choose **Preview…**, double-click the row or press Enter.
2. Drag to rotate, right-drag to pan and scroll to zoom. **Fit** recenters the current angle. **Reset** also restores the starting angle. With the model focused, use the arrows to rotate, Shift + arrows to pan, + / − to zoom, F to fit and R to reset. Escape closes the preview.
3. Check **Overview** and the library card for an automatic image. Add a Bambu Studio 3MF with a saved image to the same product. Its designated picture, or the first available plate, should replace the generated cover. The 3MF preview is static and may show only one plate. MakerHub reads it directly from the file. Bambu Studio need not be installed.
4. In **Images**, add two photos. The first takes priority over all file previews. Choose the second with **Use as cover**. Remove the chosen photo to return to the first, then remove the remaining photo to see the automatic preview again.
5. Try a simple SVG. Its static image can supply a cover when there is no photo, embedded 3MF image or mesh preview. Thin vector strokes may be emphasized for visibility. Use the original for manufacturing.
6. Try a file with no supported preview. It remains available for file management. If a link changes, use **Check files** and review the change before relinking. With no working OpenGL support, a readable model still has a static preview.

Preview limits are **64 MiB per STL/OBJ**, **500,000 triangles**, **128 MiB per 3MF** and **4 MiB per SVG**. Very complex models can reach the processing limits sooner. OBJ previews show geometry without textures or external materials. You can still attach larger files within the normal file limits. See [viewer notes](docs/VIEWER.md) for compatibility and limits.

## Review the MVP

Create a new test library and a product. For the full walkthrough, give the product a tag and a cover in **Images**, then [import two production-ready files](#review-file-management). Restart, search for your tag and copy the production set to an empty test folder. Check the original files afterward.

### Stock

1. Open a product and choose **Stock → Stock settings…**. Keep Default or type a location such as Bench. Set **Reorder at** to 4. A blank threshold disables the alert.
2. Choose **Record movement…**. Post an **Opening** of 5, then **Use** of 2. Expect 3 on hand and a low-stock indicator. Try using 4 more. The form should prevent it.
3. Check **Inventory → Low stock** and **Library → Filters → Stock**. Filters use the combined total. Each withdrawal must fit the selected location's balance.
4. To test a correction, select the Use row and choose **Reverse…**. The total returns to 5 while the original stays visible. Record another Use of 2 to return to 3. **Sale** in this movement dialog only changes stock. Use **Sales** to record revenue.

### Costs

Before entering any money, check **Settings → Library currency**. CZK with two decimal places is the default. **The first saved monetary value, including zero, locks this choice for the library.**

In **Costs → Edit costs…**, set the optional sale price to 299 and select **Batch estimate**. Enter the following sample for four good units.

| Input | Value |
|---|---|
| + Material | PLA, 150 g at 400 per kg |
| + Machine | Printer, 90 minutes, 12 per hour, 200 W, 5 per kWh. Leave the energy checkbox clear. |
| Labor, consumables, other | 30, 5, 0 |

Expect **114.50 CZK per batch** and **28.63 CZK per unit**. Choose **Unit prices**, set the manual cost to 26, select **Manual** and save. Both amounts remain visible. Choose **Batch estimate** again to use the calculated value. Blank costs or rates mean unknown. Enter 0 for an unused extra. Empty material and machine lists contribute zero.

### Backup and restore

1. In **Settings**, choose **Back up now…**. Select a private local folder outside the library, preferably on another drive. Review the space estimate and link exclusions, then choose **Create backup**. Wait for verification. The local timestamp records the last verified creation. Check the file is still available before relying on it.
2. **The .mhbackup file is unencrypted.** It contains the database, prices, business information, external paths, saved theme, original photos and every managed revision. Keep separate copies of linked files. Store backups away from synced folders. Only restore packages you trust.
3. Choose **Settings → Restore…**, select your backup, choose an existing parent and enter a new folder name. If a library is active, choose where to save its safety backup. Review the verified counts and paths. Choose whether to apply the saved theme, then confirm **Back up current and switch**. A failed safety copy stops the switch.
4. Check the active path in **Library details**. Restart, open the product and compare the cover, current versions, stock, history, estimate, manual cost and sale price. **Switch library** lets you reopen the original. The two copies have the same library ID and independent contents.
5. If the original cannot open, choose **Settings → Restore…** from the chooser and use **Open restored library**. An interrupted switch returns to the chooser. Keep both folders and verify their paths before opening either one.

**Older libraries** prompt before upgrading to `0007_job_progress` in the refreshed source. Cancel leaves the database unchanged. See [the upgrade instructions](#review-production) before opening an existing library.

## Review file management

Use a new test library and two separate local folders outside the library and project, one for test files and one for exports. Avoid synced locations. Two text files with different contents and a subfolder containing a sample design are enough to try the workflow.

1. Choose **New product**, enter a name and save. Open **Files** between **Overview** and **Images**. For an existing product you can also use **Attach files…** on the Library screen and choose the product first.
2. Choose **Add folder…**, select your sample folder, then choose **Managed copy** and **Production-ready**. Review the selection and choose **Import selected**. The folder is read once. Adding the same files again should flag duplicates. Cancel that second import.
3. Select a text file and choose **Revisions… → Add revision…**. Pick a different text file and enter a note. In **Revisions…**, select the earlier version and choose **Make current**. Both versions should remain listed. **File details…** lets you change a role or archive and restore the file.
4. Choose **Add files… → External link** for a disposable document. Rename that document outside MakerHub, then choose **Check files**. The link should show **Missing**. Use **Relink…** to select the renamed document. A change to its contents needs explicit acceptance. **Snapshot…** creates a separate managed file and keeps the link.
5. Choose **Copy production set…** and check the proposed Windows Desktop path. A redirected Desktop may sync. Use **Change folder…** to select your empty export folder. Expect the current versions of active production-ready files, including verified links, under a product folder with the original subfolders. **Copy selected…** puts a single file directly in the chosen folder.
6. Repeat the copy to the same folder. Conflicts default to **Skip**. Select a row, then choose **Rename** below the list to keep both. **Overwrite…** requires a verified, unchanged previous export from this library and profile. Each replacement needs its own confirmation. Check the per-file results, then restart with the same profile to verify the current revision and its history.

**Open copy** opens a separate working file for supported TXT, PDF, JPEG, PNG and WebP files. Edits stay under `working-copies` in the active profile. To keep an edit in the library, use **Save As** in your editor to save it outside the profile, then add that file as a revision. **Reveal in Explorer** selects the actual original. Leave it unchanged. Machine files are available to copy or reveal only.

## Review the catalog

Use an empty profile and a new test library for the walkthrough.

1. Choose **New product** or press **Ctrl+N**. Only the name is required. Try two products with the same name and compare the IDs. Use **Organization** to enter or reuse labels, then **Source and notes** for attribution. Quote a label containing a comma, such as `"Oak, light"`.
2. Saving opens product details. In **Images**, choose **Add photos** or drop local files. Review each selection and any skipped or duplicate items. Import copies of single-frame JPEG, PNG or WebP files up to 50 MiB and 40 megapixels each. Use ordinary local files outside synced folders and MakerHub libraries. Photo sources can be on removable media.
3. Move photos up or down. **Auto cover** follows the first remaining photo. **Use as cover** pins the selection through reordering. **Remove** hides the photo and retains its managed original. Removing a pinned cover returns to automatic selection.
4. Close details and use **Ctrl+F**. Search by name, ID, author, description or tag. In **Filters**, select any matching values within a group and combine groups to narrow the results. **Collections** applies a collection directly. **Clear filters** also clears the search.
5. Select a product and press **Enter** or choose **Open product**. Try **Edit product**, **Favorite** and **Duplicate**. A duplicate starts as a new draft with the descriptive fields and labels. It starts without photos, files, links, balances, prices or a favorite flag. **Archive** hides a product. Use **Filters → Archived only** to reopen and restore it.
6. Switch to **Table**, select a heading to sort, resize a column, then restart with the same profile. The library remembers the view, sort direction and widths. Search and filters start clear.

The app never fetches a source URL. Photo sources remain unchanged. Keep independent copies of important data.

</details>

<details>
<summary>Development environment, verification commands and planning documents</summary>

### Local development notes

In this prepared workspace the base Python lives under `.tools\cpython`. The virtual environment depends on it. Do not move or remove it while using this environment. If the Python launcher is unavailable, the exact local interpreter and setup commands appear in [the progress log](PROGRESS.md). When the temporary build path contains braces, set `$env:TMPDIR = (New-Item -ItemType Directory -Force -Path .tools\build-temp).FullName` for the editable installation.

## Verify MakerHub

```powershell
.\.venv\Scripts\python.exe -m pytest -q
```

Tests use temporary profiles and library fixtures. Windows needs permission to create hard links and a junction in the temporary directory. To run with visible native windows, set `$env:MAKERHUB_DESKTOP_TEST = '1'` in the test shell before running pytest. Test windows close automatically. Check the [roadmap](docs/ROADMAP.md) and [approval record](docs/DECISIONS.md) before further work.

Run `.\.venv\Scripts\python.exe -m pytest -q -s tests/benchmark_preview.py` for a disposable 327,680-triangle model and repeated cache read. The two interactive graphics checks in the main suite require the visible native window setting above.

Run `.\.venv\Scripts\python.exe -m pytest -q -s tests/test_import_ui.py -k hundreds` for two 300-file workflows. The timings cover review and import in disposable libraries.

Run `.\.venv\Scripts\python.exe -m pytest -q -s tests/benchmark_reports.py` for Dashboard, a 10,000-row workbook, daily totals and 50,000 stock movements in a temporary library.

For a measurement of two pages of filtered results from 10,000 synthetic products with 50,000 file revision records and a separate 256 MiB UI copy test, run `.\.venv\Scripts\python.exe -m pytest -q -s tests/benchmark_catalog.py`. The measurement excludes UI rendering and thumbnail work.

Run `.\.venv\Scripts\python.exe -m pytest -q -s tests/benchmark_backup.py` for a separate, disposable 64 MiB snapshot, verification and restore timing. The [progress log](PROGRESS.md) records the current Windows checks.

## Planning guide

| To review | Read |
|---|---|
| Original product baseline, proposed clarifications and worked examples | [Requirements](docs/REQUIREMENTS.md) |
| Platform options, package compatibility and component boundaries | [Architecture](docs/ARCHITECTURE.md) |
| Windows viewer comparison and preview limits | [Viewer](docs/VIEWER.md) |
| Data types, relationships, invariants and rollout by phase | [Schema](docs/SCHEMA.md) |
| Library selection, interrupted imports, upgrades and recovery | [Storage](docs/STORAGE.md) |
| Windows screen layouts, navigation and accessibility | [Wireframes](docs/UI.md) |
| Phase 5.5 bulk import modes and acceptance checks | [Requirements](docs/REQUIREMENTS.md#bulk-import) · [Development prompt](prompts/05.5-bulk-import.md) |
| Phase 6 materials, machines, jobs and reversals | [Production](docs/REQUIREMENTS.md#production) · [Development prompt](prompts/06-production.md) |
| Phase 7 sales, returns and labels | [Workflow](docs/UI.md#sales-and-labels) · [Development prompt](prompts/07-sales-labels.md) |
| Phase 8 dashboard, reports and exports | [Workflow](docs/UI.md#dashboard-and-reports) · [Development prompt](prompts/08-reports.md) |
| Phase 9 automatic backups | [Workflow](docs/UI.md#automatic-backups) · [Development prompt](prompts/09-automatic-backup.md) |
| Phase 10 private Windows build | [Guide](docs/USER-GUIDE.md) · [Release checks](docs/RELEASE.md) · [Development prompt](prompts/10-release.md) |
| Risks, acceptance checks and order of work | [Roadmap](docs/ROADMAP.md) |

Use [the progress log](PROGRESS.md) and [agent instructions](AGENTS.md) at the start of every session. Follow one numbered prompt per approved phase, beginning with [planning](prompts/00-planning.md). After an interruption use [the resume prompt](prompts/RESUME.md). Keep libraries, backups and private data outside the repository.

</details>
