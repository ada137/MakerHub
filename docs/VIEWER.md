# D9 · Windows viewer comparison

**D9 approved on 2026-12-21.** [VIEW-01](../prompts/05-3d.md) uses the existing Qt Widgets interface with [QOpenGLWidget](https://doc.qt.io/qt-6/qopenglwidget.html), NumPy and trimesh. Generate small static thumbnails on the CPU so the library stays usable without a graphics context. Use the GPU only when opening an interactive model. The alternative, [PyVistaQt with VTK](https://qt.pyvista.org/api_reference.html), provides established camera interactions. It carries a larger package and a higher startup and memory cost on the test PC.

## Approved format boundary

| Attachment | Preview |
|---|---|
| ASCII or binary STL | Triangle geometry. No assumed physical units. |
| OBJ | Face geometry. Ignore material libraries, textures and other external references. Do not fetch resources. Point and line files without faces get a placeholder. |
| 3MF | Show the [package thumbnail](https://github.com/3MFConsortium/spec_core/blob/master/3MF%20Core%20Specification.md#61-package-thumbnail-and-object-thumbnail) or the first available [Bambu Studio plate image](https://github.com/bambulab/BambuStudio/blob/master/src/libslic3r/Format/bbs_3mf.cpp#L6952). This static image can depict just one plate. No 3MF geometry, machine instructions or texture loading. |
| STEP, archives, machine instructions and other types | Keep existing attachment actions. Show a placeholder when there is no supported preview. |

## Comparison on 2026-12-21 UTC

Two separate temporary project environments used Windows 11 x64 build 26300, CPython 3.14.11, the same [locked runtime](../requirements/runtime.txt) with PySide6 6.12.1, NumPy 2.5.5 and trimesh 5.2.6. Both installed from wheels and passed dependency checks. PyVista 0.49.3, PyVistaQt 0.14.2 and VTK 9.7.3 added 29 packages including their dependencies. Qt OpenGL was already available. Packaging tools were identical.

| Standalone probe | Median time to first timer callback | Median peak working set | Directory bundle |
|---|---:|---:|---:|
| Empty Qt widget | 233 ms | 54.2 MiB | Not built |
| Qt OpenGL | 709 ms | 213.5 MiB | 170.6 MiB |
| Qt CPU, offscreen | 330 ms | 78.8 MiB | Same Qt bundle |
| PyVistaQt and VTK | 1,840 ms | 357.3 MiB | 480.9 MiB |

- Three fresh source processes per case followed the initial checks. Times start just before importing Qt and end at the first 20 ms timer event after the widget is shown. Memory is the Windows process peak working set through frame capture. Each test got 21–22 callbacks in about 440 ms after display. These numbers measure the small probes on this machine. They do not predict launch time for the whole application or interaction speed on large models.
- Each renderer read one generated triangle from each of three in-memory files and checked the vertices. The [OBJ reader](https://trimesh.org/trimesh.exchange.obj.html) received no resolver and skipped materials. A 280 × 220 widget drew the triangle. A center pixel and a background pixel verified the frame. The Qt shader used OpenGL 4.6 on an NVIDIA GeForce RTX 5090. Both native tests closed normally.
- With Qt's offscreen platform, creating a graphics context failed as intended on this PC. A CPU image passed the pixel checks. The guarded PyVista trial bypassed VTK and used the same CPU path. This tests early fallback. It does not show VTK rendering without a GPU, loss of a running context, or compatibility with a different driver.
- Separate local [PyInstaller one-folder](https://pyinstaller.org/en/stable/operating-mode.html) builds with 6.22.3 passed the Windows draw checks. The Qt bundle also passed the offscreen check. Sizes include shared runtime components. They are neither incremental download sizes nor release estimates. This was a renderer trial. The later [D12 decision](DECISIONS.md#d12--windows-release) and [Windows release checks](RELEASE.md) cover the full application.
- [Progress](../PROGRESS.md) records the exact commands. Local scripts and pip reports remain in the ignored `.tools/phase5-spike` folder and are absent from a fresh checkout. The disposable environments and test bundles were removed after verification. No real library or owner model was used.

## Phase 5 implementation limits

| Resource | Current limit and behavior |
|---|---|
| Source | 64 MiB per STL/OBJ, 128 MiB per 3MF. Other attachment operations retain their existing limits. |
| Mesh | 500,000 triangles, finite geometry, valid indices and at least one usable surface. The thumbnail renderer processes up to 45 million projected bounding-box samples to bound work for overlapping surfaces. Thin or unusually complex models may fail to produce a preview. |
| 3MF | Up to 4,096 ZIP entries. Read at most 64 KiB of root relationships. Look first for a local thumbnail relationship, then conventional Metadata thumbnail names, then numbered Bambu plate PNGs in numerical order, preferring full size to small for a given plate. Limit image reads to 8 MiB each, 16 MiB combined and 16 megapixels per candidate. Accept single-frame PNG/JPEG. No file extraction, remote targets or external XML entities. |
| Work | A single Windows child process per uncached render, 1 GiB process commit limit, 15 s timeout per request. Automatic selection has a 20 s cooperative time budget across candidates. A user command can interrupt it. |
| Result | A PNG up to 512 × 512 pixels. The worker also returns packed normalized triangle positions and normals on interactive requests. The [cache](STORAGE.md) is disposable and capped at 256 MiB for models. |

These are initial engineering limits. A skipped model remains attachable, copyable and eligible for backup under the separate file rules. No file conversion, real-world measurements or editing is performed.

## Verification checklist

1. Check the hashed dependencies with a fresh installation. Avoid viewer imports at startup and keep the catalog usable when rendering fails.
2. Use the existing guarded file access and revalidate linked inputs. Parse bounded bytes in a separate process with memory and time limits. Reject invalid indices, non-finite coordinates, empty geometry and excessive complexity. Send back validated data only. Test cancellation, timeout, stale requests, damaged and oversized inputs.
3. Keep the chosen cover first, followed by the first remaining photo, an embedded 3MF image, a supported mesh thumbnail, a static SVG and the placeholder. Key disposable previews by source hash, renderer version and output size. Check changes of revision, links, photos and library. Cache loss must never modify catalog data.
4. Exercise mouse and keyboard rotate, pan, zoom, fit and reset. Check camera math, shaders and cleanup. Validate both themes and verify a useful static view and clear message if graphics fail.
5. Exercise the full app with generated models, verify UI responsiveness and safe shutdown, run the regression suite and stop for review before Phase 6. A second Windows graphics configuration and large representative files would improve coverage.

## Phase 5.5 · Static SVG and file workflow

The [SVG worker](../src/makerhub/integrations/svg.py) accepts UTF-8 input up to 4 MiB, 25,000 elements, 48 nested levels and 65,536 characters per style element. It rebuilds supported paths, polygons, lines, circles, ellipses, rectangles and groups with a limited set of local attributes and styles. The known legacy SVG 1.0 header is discarded without fetching it. Reject other declarations, entities, resource references, events, scripts, animation and embedded images. Unsupported features can give a placeholder or simplified rendering. No external tool opens the design.

The existing isolated Windows worker uses the installed Qt SVG module with animation disabled. The same process, timeout and output limits apply. A contrasting background and extra visibility for very thin strokes help at thumbnail sizes. This preview is for identification. The original design remains unchanged. Cache under the SVG renderer version only after import.

The Windows validation used the approved local copies in a disposable library. **29 of 31 SVGs** rendered. Two contained raster images and retained their attachments. All three laser project folders supplied automatic covers. The three 3MF files kept their embedded images. LightBurn, CTB and CHITUBOX receive file labels and roles. Their native previews remain outside this release.

The three earlier findings below were addressed. Returning from a product with external cover candidates triggers a catalog refresh. Same-size changes and missing links both cleared stale grid and table images in native tests. The Files table shows the folder on a second line. Export checks preserved 28 matching filename pairs under different kerf folders. The five added labels identify all 62 previously generic files in the sample. See the [verification log](../PROGRESS.md).

## Phase 5 validation with real files

The following records the original Phase 5 baseline before the refinements above.

The owner clarified that a recognizable image is sufficient. Keep the saved project picture when present. A first available plate is a useful fallback. There is no requirement to match Windows Explorer pixel for pixel or to preview every plate.

| Windows 11 check | Observed result |
|---|---|
| 3MF projects | All three displayed in the catalog, Overview and Preview. Two had saved project photos. A project with three plates designated the first plate. All three are useful as supplied. |
| Cover selection | Choosing a gallery photo superseded the file preview. Removing photos brought back the automatic cover. JPEGs attached through Files can be added separately through Images to become covers. |
| Folder imports | Nine test products held 117 files. No skipped imports. One pair of SVGs shared the same bytes and retained both names. Czech names and searches worked. |
| Copy and restore | All 117 exports matched source hashes and relative filenames. The selected production set omitted the source project. All 117 current files reverified after restore, and the three 3MF covers rebuilt from the package contents. |
| Unsupported previews | The other 114 attachments have no automatic model preview. CTB, LightBurn and SVG examples showed the placeholder and remained copyable. No manufacturing file was executed. |
| Scope | The sample set had no STL or OBJ. Generated fixtures exercised those formats in the regular native suite. See the [validation log](../PROGRESS.md) for measurements and test coverage. |

### Findings for owner review

1. **Stale catalog image after a linked file changes.** Load a link with an automatic cover, replace or remove the target outside the app, visit **Files** and return to the catalog without editing. Files reports Changed or Missing, Overview clears the preview and copying is blocked. Grid and table can still display the old image. Enter a search and clear it to refresh. The [browser](../src/makerhub/ui/browser.py) normally reloads after creation or a saved edit. A file check alone does not trigger a refresh. Recommend clearing and rechecking the affected product's automatic cover on return, with regression cases for both a same-size change and a missing target. Preserve the user's selection and any chosen photo.
2. **Identical-looking laser variants.** Across two kerf folders, 28 pairs had the same filename but different contents. All five visible table fields matched in each pair. The selected row's detail line shows its folder. Keep the structure. Recommend showing the relative folder in each row to make multi-selection safer.
3. **Generic file labels.** 62 attachments showed Other. Recognizing the extensions for 19 LightBurn, 15 AI, 15 CDR, seven CTB and six CHITUBOX files would improve identification without changing which files the app can preview or open. For laser projects with a suitable existing JPEG, adding it via **Images** already provides a cover.

The findings above are recommendations. This validation pass changed no application behavior.
