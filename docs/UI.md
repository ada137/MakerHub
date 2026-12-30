# Windows desktop wireframes

The [approved foundation](DECISIONS.md) implements the chooser, library details, theme selection and Settings. These sketches illustrate the flows. Screens through Phase 9 are available for review. Each screen shows only actions supported in the indicated phase. Keep the primary action close to the user's current task. Preserve list selection and scroll position when returning from a product.

## Phase 1 · First launch and library selection

```text
MakerHub                                                     [Settings]

  Choose a library

  A library keeps your catalog, photos and managed files together.
  Use a local folder that is not synced or shared.

  [Create library…]    [Open library…]

  Last library     Workshop                       [Open Workshop]
  Location         D:\Workshop

  Theme            (•) System    ( ) Light    ( ) Dark
```

Hide the last library block on first use. Create asks for parent and new folder name and previews the full location. Open asks for an existing MakerHub root. Cancel leaves the chooser or current library unchanged. On a normal restart reopen the last verified library. A moved or missing root returns to the chooser with **Locate library**. A busy root offers **Retry** and **Choose another**. A newer schema explains the version conflict and never offers to reset.

```text
MakerHub    Workshop
─────────────────────────────────────────────────────────────────────
 Library    │ Library details
 Settings   │
            │ Workshop
            │ D:\Workshop
            │ Library is open.                   [Switch library…]
```

Show the current name, path and schema status in Phase 1. Settings changes the theme and confirms persistence errors. Avoid disabled catalog buttons, sample records and empty navigation for future modules. If switching fails, show which library is still open. In Phase 2 the catalog becomes the Library landing view.

## Phase 2 · Browse and find

```text
MakerHub    Workshop
────────────────────────────────────────────────────────────────────
 Library     │ [Search products…               ]      [+ New product]
 Collections │ [Filters (2)]  [Name ↑ ▾]              [Grid] [Table]
 Settings    │  3D printing  ·   PLA                   [Clear filters]
             │
             │  24 products
             │  ┌─────────────────────┐   ┌─────────────────────┐
             │  │     Cover photo     │   │      No photo       │
             │  ├─────────────────────┤   ├─────────────────────┤
             │  │ Jig clamp         ☆ │   │ Jig clamp         ★ │
             │  │ MH-000041           │   │ MH-000058           │
             │  │ 3D printing         │   │ 3D printing · CNC   │
             │  └─────────────────────┘   └─────────────────────┘
```

The same query drives grid and table. Use a Qt list with a painted delegate for the grid and a table view with sortable headers. Share selection by UUID. Include ID and technology with the name to distinguish duplicates. Filters include technology, category, collection, tag, status, material, favorite and archive visibility. Empty library offers **New product**. Zero matches offers **Clear filters**. A slow query preserves the last results with a loading status until the matching request completes.

**New product** focuses Name. The form groups fields under Overview, Organization, and Source and notes. Type labels as a comma-separated list or reuse values from **Choose**. Inline validation retains the draft. Cancel prompts before discarding changes. Save assigns the display number and opens product details. **Collections** opens the Library with the chosen filter applied.

The detail dialog has an overview, favorite toggle, metadata editor, duplicate and archive or restore actions. **Images** supports the picker and local file drops. Review results before importing the checked photos. A keyboard-accessible list offers **Move up**, **Move down**, **Use as cover** and **Remove**. The first remaining photo is marked **Auto cover** until the user pins one. Archiving makes edits unavailable until restore.

**Library details** retains the name, path, schema and switch command. Table headings and the sort selector offer the same sort keys. Grid cards reflow at the available width. Both views keep the selection when toggled. Results use Previous and Next for pages beyond 60 products. Restart restores mode, sort and column widths for this library with a fresh query.

## Phase 3 · Product files

```text
[‹ Library]     Jig clamp     MH-000041     Active
 Overview   Files   Images

 [Add files…]  [Add folder…]             [Preview…]   [Check files]
 Name               Role                Storage       Version  State
 clamp.stl          Source              Managed       r3       Ready
 clamp.gcode        Production-ready    Managed       r2       Ready
 notes.pdf          Documentation       Link          —        Missing

 [File details…] [Revisions…]     [Open copy] [Reveal in Explorer]
 1 selected                  [Copy selected…] [Copy production set…]
```

The Library shortcut **Attach files…** first asks for the target product. In Files, review a one-time folder selection or individual files, check sizes and duplicate warnings, then choose a storage mode and role. A managed file offers **Revisions…** with **Add revision…** and **Make current**. A link offers **Relink…** and **Snapshot…**. **File details…** changes the role and archive status. Archiving retains history and excludes the file from copies.

The first visit checks the active files. **Check files** refreshes states after an external change. A different hash requires confirmation before relinking. **Open copy** is available for supported files in the Ready state. **Reveal in Explorer** selects the original.

```text
Copy production set
Destination  C:\Users\Example\OneDrive\Desktop\Jig clamp MH-000041  [Change folder…]
A redirected Desktop or other folder may sync outside this computer.

 File                  Bytes    State       Action
 clamp.gcode           1,536    Conflict    Skip
 fixture.nc              512    Ready       Copy

 [Skip ▾]    Existing name. Choose Rename to keep both copies.
                                               [Cancel] [Copy 1 file]
```

Select a row to change its action. The copy button shows how many files will be copied and stays disabled when all files are skipped. All eligible overwrites require individual confirmation before copying begins. The progress dialog supports cancellation at safe points. Afterward select each result to see the destination or the reason for a failure. See the [walkthrough](../README.md#review-file-management).

## Phase 4 · Stock and costs

```text
[‹ Library]    Jig clamp     MH-000041                   [Edit] [More ▾]

 Overview   Files   Images   Stock   Costs
 Stock       3 on hand       Reorder at 4 • Low         [Record movement]
 Location    [All locations ▾]

 Date          Location      Reason          Change     Balance
 18 Dec 2026   Bench         Use                −2           3   [Reverse…]
 17 Dec 2026   Bench         Opening            +5           5
```

**Inventory** opens a searchable table of finished products, lowest stock first. Use **Manage stock…** to open the selected product's Stock tab. **Stock settings…** picks a default location, creates one by typed name or sets the reorder threshold. Use the location selector to filter the running balance. Cards and table now show total on hand and effective unit cost. Display **Unknown** separately from **0.00 CZK**. The movement form previews the resulting balance for the chosen location and explains insufficient quantity. Distinguish a stock-only sale from a sales transaction. Offer corrections through the owning workflow. Label running balances by posting order and scope.

**Costs → Edit costs…** provides Unit prices and Batch estimate tabs. Keep the saved estimate when using a manual override. A material line has an amount unit and a compatible price unit. Enter machine minutes plus any extra seconds. The editor shows the batch total and unit cost or lists missing inputs. Configure precision under Settings before saving a price. Show whether the hourly rate includes energy. Keep optional sale price separate. Use the [worked examples](REQUIREMENTS.md) for UI and domain checks.

## Phase 4 · Recovery in Settings

```text
Backup and restore                           [Back up now…] [Restore…]
Latest manual backup     18 Dec 2026 · Verified

Restore preview                              Verified • Format 1
Source              Workshop • 18 Dec 2026
Contents            82 products · 95 images · 284 managed revisions
External links      4 files excluded                         [View list]
Active library      D:\Workshop
New location        D:\Workshop-restored                     [Choose…]
Safety backup       E:\Backups                                [Change…]
Space required      D drive 3.2 GB     E drive 2.9 GB

[ ] Apply the saved theme
Your current library will remain in place.
[Cancel]                                [Back up current and switch…]
```

The [walkthrough](../README.md#review-the-mvp) uses the current labels. Select folders before the final preview. The review shows both ends of long paths and exposes full paths as tooltips. Show last-success only from a verified local receipt. Block switching if the target is unsafe, a check failed or safety backup cannot complete. Where there is no active library, remove the safety step and label the action **Open restored library**. Display the active path and recovery option after switching. See [Automatic backups](#automatic-backups) for scheduled runs and retention.

## Phase 5 · File preview

Product cards, table icons and Overview share one selection order. A chosen photo wins, followed by the first remaining photo, an embedded 3MF thumbnail, a generated STL or OBJ view, a static SVG and finally a placeholder. Automatic images do not enter the Images tab or change its count.

In **Files**, select one active row and choose **Preview…**, double-click or press Enter. Loading is cancellable. A read-only viewer shows the filename, format and triangle count for geometry. Drag or use arrows to rotate. Right-drag, middle-drag or Shift + arrows pan. Scroll or use + / − to zoom. **Fit** (F) preserves orientation while centering the whole model. **Reset** (R) restores the initial view. Close with Escape or **Close**.

The saved 3MF image is static. A graphics failure shows a static mesh image. Hide interactive controls in either case. Unsupported files or failed reads show **No preview** with an explanation and no launch or extraction.

## Bulk import wizard

Open **Library → Import…** with Ctrl+I or a local file drop. Keep the existing product’s Files tab available for direct additions. Use accessible controls in both themes and allow keyboard navigation throughout.

1. **Select** a [grouping mode](REQUIREMENTS.md#bulk-import) and choose or drop local files or folders. Show the selected path count and the grouping rule. Report exact product counts after the guarded scan.
2. **Review** thumbnails, original relative paths, editable product names, file counts, technologies, roles and warnings. Let users edit, merge proposed groups, or remove proposals from the plan. Show folders on each row so identical names across kerf folders stay distinguishable. Use F2 for names and Ctrl or Shift for multiple rows. **Next match** visits identical content. An explicit choice for duplicate names keeps separate IDs. Preview the selected file on demand.
3. **Apply common properties** to selected proposals. Preserve individual edits unless explicitly replaced. Only checked fields apply. **Apply to selection** saves changes to the draft plan, as does leaving this step. Returning to an unchanged selection reuses the plan. Changing inputs, grouping or cleanup starts a new scan.
4. **Confirm and import** after showing the final mapping, duplicate actions, skipped items, byte totals and available space. Show progress and Cancel. Report created product IDs, updated targets, skipped files, failures and remaining work. Offer **Review unfinished** for incomplete groups while the wizard stays open. After a restart, reopen and scan again. See the [walkthrough](../README.md#review-bulk-import).

## Production

With a library open, **Materials**, **Machines** and **Production** are sidebar destinations. Open a product's **Production** tab for recipes and its jobs, or use **Production → Choose product…** to search without going back to Library.

| Screen | What to check |
|---|---|
| Materials | See the total, price unit, status, supplier and balances by location. **Record movement…** previews the selected location. The history shows a running total for the material. **Reverse…** is for independent movements. A job entry points back to Production. |
| Machines | Enter a technology, model, nominal power, hourly rate, electricity option and notes. Archive and restore keep past records available. |
| Product → Production | Choose a version, create another recipe or start a **New version…**. Use **Add step…**, **Edit step…**, **Up**, **Down** and **Remove**. Each step offers per-piece material inputs and specific managed revisions. |
| Plan job | Select a product, positive target, date and stock location. Choose **No recipe** or a saved version. Review the optional estimate. Use **Edit job** to change the plan. |
| Selected job | Enter cumulative accepted and rejected quantities. Review the signed inventory change and remaining target. Save, discard or stay on the row when leaving edited totals. **Start** permits zero accepted. |
| Edit recipe | Default to **This job only**. Review estimates and pinned revisions. A new shared version can update explicitly selected untouched plans. |
| Complete or Record production | Check **Output**, each step or **Actual inputs**, and **Costs** if enabled. Verify time, actual consumption and split locations. **Finish early** suggests an editable reason. |
| Review completion | Read the balance changes and actual settings. **Cancel** returns to the edited values. **Complete job** saves all remaining effects together. |
| More actions | Change product before starting. Cancel or delete an unfinished job after confirmation. Stock history changes the delete option to recoverable **Delete from list**. Use **Show** to find cancelled, archived or reversed records. |
| View record | Read frozen inputs and dated price revisions. **Use as estimate** asks before adopting a unit cost. **Reverse job** previews net changes and requires a reason. **Save as recipe** opens a draft for review. |
| Inventory | Remove with a reason, record personal use, gifts or testing, or open the sale form for the selected item. |
| Settings → Production | Configure the six library preferences in the [approved plan](PRODUCTION-PLAN.md). |

Try the [resin walkthrough](../README.md#review-production) in a disposable library.

## Sales and labels

**Sales** opens transaction history, newest first. **Open product…** resolves a scanned MakerHub code, UUID or full MH number in this library. A product's **Sales** tab shows the complete baskets that contain that product. Both views show the business date, return state, net sales and estimated gross margin in the library currency. Use **View sale…** for saved names, quantities, original prices, discounts, historical cost sources and linked refunds. Unknown costs are explicit.

| Action | Workflow |
|---|---|
| New sale | Enter a date and optional reference or note. Add each line with **Choose product…** or **Add by ID…**. From a product's Sales tab the first line starts with that product. Review the location balance, quantity, unit price and fixed discount. Edit or remove lines before saving. |
| Review sale | Inspect the entire basket, margin warnings and combined balances. Cancel to continue editing. **Record sale** commits the transaction once. |
| Return items | Enter a quantity for each line to return. The screen shows remaining quantities and refunds before submission. The review shows stock effects and the resulting sale totals. |
| Reverse sale | Show all remaining quantities as read-only. Confirm through the same linked return workflow. Both return actions become unavailable after a full return. |
| Label | Choose **Label…** in product details. Set the page width and height in mm. Price is off by default and unavailable without a saved price. Save a named preset to reuse the size and price preference in this library. |
| Preview and output | Fit the actual PDF to the window or select **Actual size on screen**. Check the paper size and driver margins before **Print…**. **Save PDF…** requires a new filename. The name must fit without clipping. Only the newly generated PDF is previewed. |

Scan a label into **Library** search and press Enter to open the product. A code missing from this library gives an error. The **Sales** lookup also accepts the human number and raw UUID. See the [walkthrough](../README.md#review-sales-and-labels).

## Dashboard and reports

**Library** remains the landing page. In an open library, **Dashboard** shows four totals, low stock across all locations and recent activity. The activity date is the business date. The last entry appears first even if it was backdated. A multi-line posting shows its first item.

Choose **View reports** or **Reports** in the sidebar. Switch between sales and margins, production, material use, two stock views and their movements. For dated reports, choose **All dates**, **Today**, **Month to date**, **Last 30 days** or **Custom dates**. The first and last day both count. Choose **Entries** for individual records or **Daily totals** for date and unit groups. Current balances hide the date and grouping controls.

Summary cards follow the filter. Scroll sideways to see references, notes and source IDs. The two export actions use the current table. During loading or an invalid date range the old rows disappear and saving is unavailable. Each new library starts with all dates and individual sales entries. See the [worked example](../README.md#review-reports).

## Automatic backups

**Settings → Automatic backups** appears for the open library. The [walkthrough](../README.md#review-automatic-backups) includes a short test with two retained copies.

| Action | Result |
|---|---|
| Set up… | Check the current library and storage estimate. Choose a private local parent and review the actual generated folder, the daily local time and the number of automatic copies to keep. Creation waits for **Enable backups**. |
| Edit schedule… | Confirm changes with **Save schedule**. Choosing another parent starts a separate backup set. Existing files are preserved. |
| Run now | Use the automatic workflow immediately, including its retention policy. The separate **Back up now…** action still creates a manual copy. |
| Review backups | Jump from the warning above the workspace to Settings. Show the prior verified time separately from the latest attempt. After reconnecting a missing destination, use **Retry now**. |
| Turn off | Stop the timer without requiring access to the destination or removing copies. Enabling again requires confirmation. |

The schedule waits for an idle command queue and for open dialogs to close. Show progress with cancellation during backup. Preserve the last confirmed success on failure. A restored library starts with scheduling off. Use the existing **Restore…** action for all three kinds of package.

## Accessibility and growth

- Use standard Qt controls and accessible names for icons, state changes and card actions. Offer keyboard alternatives to drag, reorder and context menus. Tab order follows the reading order. Ctrl+F focuses search, Ctrl+N creates a product when available, Enter opens selection and Escape dismisses a transient panel safely. Return focus to the initiating control.
- Use System, Light and Dark palettes with shared spacing, semantic colors and visible focus. Use text plus icons for missing files, stock warnings and validation. Target at least 4.5:1 body-text contrast. Test Windows high contrast, keyboard-only operation, Narrator and 100%, 150% and 200% scaling. At narrow widths collapse navigation to a labeled menu, wrap the toolbar and reflow cards. Allow horizontal scrolling in the table.
- Preserve the Library context when switching to Dashboard or Reports.
