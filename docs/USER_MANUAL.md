# FileLister Portable User Manual

FileLister Portable is a desktop catalogue and recovery tool for video libraries. It scans folders, stores searchable records in SQLite, enriches records with movie metadata, creates visual previews and covers, and helps reconcile files after storage changes.

This manual describes the complete application workflow. The Help tab displays this same document, so it can be updated without changing the application UI code.

## Getting started

1. Launch FileLister. The application opens in the Files List tab.
2. Select or create a SQLite database when prompted, or use the database controls in the Files List tab.
3. Scan a folder to add video files to the active database.
4. Use the tabs across the top to search, enrich, inspect, export, recover, or visualize the catalogue.

The application accepts common video formats including MP4, MKV, AVI, MOV, MPG, MPEG, WMV, FLV, WEBM, M4V, 3GP, TS, and DIVX. The database stores file metadata and paths; it does not copy the video files.

## Files List

The Files List tab is the main catalogue view.

### Scan a folder

1. Choose a folder and whether subfolders should be included.
2. Start the scan.
3. Review the discovered files in the table.
4. Save or export the results when needed.

Scanning identifies file name, extension, size, creation date, category, storage ID, and full path. Re-scanning is safe: records are deduplicated using the database rules.

### Work with records

- Select a row to view its details and available actions.
- Double-click a file when you want to open it with the operating system’s associated application.
- Use category, year, storage, or text filters to narrow the list.
- Use the export actions to create Excel or SQLite copies of catalogue data.

## Folder Scan

Folder Scan is the focused scanning workflow for adding a directory to the active catalogue. Use it when you want a larger scanning workspace or want to keep the main file list visible while preparing a scan.

Before scanning removable media, give the storage a stable Storage ID. A stable ID helps FileLister find the same files later when a drive letter changes.

## Statistics

The Statistics tab summarizes the active catalogue. Use it to understand:

- Total file count and total size.
- Distribution by extension and category.
- Storage usage across Storage IDs.
- Changes after a new scan or database update.

If a chart is unavailable because an optional plotting package is missing, the underlying totals and tables remain useful.

## SQLite Viewer

SQLite Viewer is a searchable, paginated view of the database tables.

1. Select a table or view.
2. Enter search text or choose a Storage ID filter.
3. Refresh after an external database change.
4. Export selected database data when required.

Use Recreate DB (Clean) only when you intentionally want to rebuild database structures. Back up the database first if it contains important metadata.

## Gallery

Gallery shows visual cover thumbnails associated with catalogue records. Select a thumbnail to inspect the associated file and metadata. Missing or invalid cover paths appear without an image; use the Movie Details or Update workflow to repair them.

## Movie Details

Movie Details stores optional metadata for a selected file:

- Year and category.
- Description.
- Metadata URL.
- Cover 1 and Cover 2 image paths.

Use Browse to attach local cover images. Cover files are copied into the database’s covers folder when metadata is saved. Click a preview to open a larger view.

When a metadata URL is available, FileLister can fetch supported movie information and cover artwork. The TMDB workflow requires your own TMDB API Read Access Token; see TMDB_API.md for setup instructions.

## Update

The Update tab refreshes metadata for existing records. Use it when a source page has changed or when you want to replace older artwork.

Review the selected records and confirm the update scope before starting. Network-based metadata extraction depends on the source page and may return incomplete information.

## To Download

To Download lists catalogue items that still need an online metadata or download action. Use it as a work queue:

1. Filter the list to the desired category or status.
2. Open the source URL or use the available action.
3. Refresh the list after completing the external work.

## Contact Sheet

Contact Sheet creates a grid of representative video frames.

1. Select a video file or use the selected catalogue record.
2. Choose an output folder.
3. Set the number of rows and columns.
4. Generate the sheet.
5. Review the preview and save it.

Contact sheets are useful for quickly identifying scenes, comparing versions, and selecting a strong frame for a cover.

## Cover Creator

Cover Creator turns a generated snapshot into a designed cover image.

### Recommended workflow

1. Select a video and generate snapshots.
2. Choose the best snapshot from the Snapshot list.
3. Enter a title and optional subtitle.
4. Choose a canvas preset: Portrait 2:3, Square 1:1, or Landscape 16:9.
5. Choose a layout such as Center Title, Top Banner, Bottom Banner, Bottom Fade, or Minimal.
6. Tune the font family, alignment, title size, subtitle size, and text color.
7. Add a readability overlay, accent color, optional badge, and accent frame.
8. Preview the cover and save the final image.

The overlay improves text contrast without changing the original video frame. The badge is useful for labels such as “4K”, “Season 01”, or a collection name. Cover Creator saves the generated image in the selected output folder.

## Storage Recovery

Storage Recovery helps reconcile files after a damaged, replaced, or re-mounted storage device.

1. Select the damaged Storage ID.
2. Select the folder containing recovered files.
3. Enter a label for the new storage device.
4. Scan and review proposed matches.
5. Approve safe matches individually or in bulk.
6. Apply the approved reconciliation.
7. Verify the batch, or roll it back if necessary.

The matcher uses evidence such as hashes, normalized file names, sizes, and paths. Review lower-confidence proposals before approving them.

## Storage Capacity

Storage Capacity records physical used and free space for an attached storage volume.

1. Select a Storage ID.
2. Select the media root.
3. Scan the selected media.
4. Review saved capacity snapshots over time.

Capacity is physical volume information, not the size of only the files currently indexed in the catalogue.

## Duplicates

Duplicates analyzes the catalogue for possible duplicate video records. Review the matching evidence before deleting or moving anything. FileLister’s duplicate analysis is intended to support a decision; it does not replace a backup or a manual review of important media.

## Settings and data locations

FileLister remembers commonly used paths and VideoSnapper preferences in app_settings.json beside the application. The active SQLite database is also selected by the application and can be stored beside the executable or elsewhere.

Cover images are stored in a covers folder associated with the application or database workflow. In a packaged one-file build, read-only resources are bundled with the executable while user-writable databases, settings, covers, and logs remain beside it.

## TMDB metadata setup

To use the packaged application with TMDB, configure your own TMDB API Read Access Token as the Windows user environment variable TMDB_API_READ_ACCESS_TOKEN. Do not publish or share this token. See TMDB_API.md for the complete setup instructions.

## Troubleshooting

### A scan finds no files

Confirm that the selected folder exists, that subfolder scanning is enabled when needed, and that the files use a supported video extension.

### A selected video cannot be found

The storage may not be attached, its drive letter may have changed, or the stored Storage ID may not match. Attach the media and retry, or use Storage Recovery to reconcile the new location.

### A cover or gallery image is missing

Check that the referenced image still exists. Reattach the image from Movie Details, run an Update workflow, or generate a new cover from Contact Sheet and Cover Creator.

### Metadata fetching fails

Check the URL, network connection, source page availability, and required API token. Some websites change their HTML layout or restrict automated requests.

### The application starts with an old database

Choose the intended database in the database controls and verify the active path before editing records. Keep a backup before structural database operations.

## Safe operating habits

- Back up important video files and SQLite databases before bulk edits.
- Review recovery matches and duplicate candidates before approving or deleting.
- Keep Storage IDs stable for removable media.
- Treat downloaded metadata as suggestions and verify titles, years, and artwork.
- Do not share API tokens or private media paths.

## Version information

The application version shown in the status bar is FileLister Portable v1.0. The manual is bundled with the application and should be updated together with feature changes.
