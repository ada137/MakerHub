# Try MakerHub 0.10.0 with your files

Sample names are anonymized. Substitute your own local files.

**Goal** · Create six products from 104 files, then check they survive a restart and restore. Leave your original folders as they are.

- [ ] Open `dist\MakerHub-0.10.0-win-x64\MakerHub.exe` in the project folder. If another library opens, choose **Library details → Switch library**.
- [ ] Choose **Create library**. Name it `MakerHub Test` and pick a local, unsynced parent folder outside the project and your samples. Confirm the test library is empty.

## Import two batches

Start each batch with **Ctrl+I**. Choose **Add folder…**. Pick the folder under `TestSamples`, select the grouping below and click **Review files**. Keep **Managed copy**. To finish each batch, choose **Properties → Review import → Import**.

- [ ] **`FDM` → One product per file.** Expect three **3D print · FDM** products. After import, check the three test products each show a picture. A static image of one plate is enough.
- [ ] **Repeat the FDM selection.** At **Review files**, expect three matches. Click **Cancel**. The library should still have three products.
- [ ] **`Laser` → One product per immediate subfolder.** Expect three **Laser** products. Expect one duplicate warning. `sample.svg` and `duplicate.svg` have identical contents. Choose **Import all matches anyway** to keep both filenames, then finish the import.

Open each laser product’s **Files** tab.

| Folder | Expected | Quick check |
|---|---:|---|
| `group-1` | 68 files | Both `kerf_0` and `kerf_0.15mm` appear in the paths. |
| `group-2` | 24 files | Select `design.svg` and press Enter to see the preview. |
| `group-3` | 9 files | Preview `drawing.svg` and find `drawing.dxf`. |

## Check that your work survives

- [ ] Search for `the first product` and open the product. Under **Stock → Record movement…**, record **Opening** 5, then **Use** 2 at Default. Expect **3 on hand**.
- [ ] Close and reopen MakerHub. Clear the search. Check **six products**, the cover pictures and **three units** in stock.
- [ ] In **Settings → Back up now…**, choose a separate private folder and create a verified backup. Use **Restore…** to open it in a new folder called `MakerHub Test Restored`. Choose a safety backup location when asked. Confirm the new path, six products and unit stock of three.

## Optional resin check

- [ ] Select `SLA\ResinSample` with **One product per folder**. Expect one **3D print · SLA** product. The CHITUBOX file should be **Source** and both CTB files **Production-ready**. A missing picture is normal. Cancel after review to save about 577 MiB, or import it for a seventh product.

If something looks wrong, note the step, filename, expected result and what appeared. A screenshot of the message helps. See the [user guide](USER-GUIDE.md) for recovery details.
