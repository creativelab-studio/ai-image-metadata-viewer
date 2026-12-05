# AI Image Metadata Viewer

A fast, lightweight Windows desktop image viewer and offline metadata inspector for both everyday photos (EXIF / HEIC / AVIF / TIFF / JPEG / PNG / WebP) and AI-generated images (Stable Diffusion / ComfyUI / Automatic1111).

Runs fully offline. No telemetry. No internet connection required.

![AI Image Metadata Viewer](screenshots/hero-banner.png)

---

## Screenshots

### Grid browsing with real-time metadata search & filters

![Grid View](screenshots/grid-view.png)

### Distraction-free image viewer

![Image Detail View](screenshots/main-panel.png)

### Collapsible metadata inspector

![Metadata Panel](screenshots/metadata-panel.png)

### Drag & drop start view with Recent Folders

![Drop Interface](screenshots/drop-view.png)

---

## Download

Prebuilt Windows packages are available on the [Releases](https://github.com/creativelab-studio/ai-image-metadata-viewer/releases) page:

- **Windows Installer (`AI_ImageViewer_v2.1.0_Setup.exe`, Recommended)**: Fast-startup installation with automatic Windows Default Apps registration (`.png`, `.jpg`, `.webp`, `.heic`, `.heif`, `.avif`, `.tif`, `.tiff`, `.gif`, `.bmp`, and more) and clean uninstaller.
- **Portable Executable (`AI_ImageViewer_v2.1.0_Portable.exe`)**: Single-file standalone executable with no installation required.

---

## Features

### Viewing & Daily Image Workflow
- Fast daily desktop image viewer with instant single-image launch (defers grid thumbnail generation and full-folder metadata indexing until you switch to Grid view)
- In-memory neighbor prefetcher (`next`, `previous`, `next+1`) with a RAM LRU cache for smooth, lag-free browsing across high-resolution photos
- Broad format support (**22 extensions**): `PNG`, `JPG/JPEG/JFIF`, `WebP`, `HEIC/HEIF/HIF` (Apple photos), `AVIF`, `TIFF/TIF`, `GIF`, `BMP`, `ICO`, `TGA`, `DDS`, `QOI`, `JP2/J2K` (JPEG 2000), `PPM/PGM/PBM`
- Automatic EXIF orientation handling across detail view, thumbnails, slideshow, and clean export
- Distraction-free image detail view with metadata collapsed by default (configurable in Settings; toggle anytime via the floating `i` button or `I` shortcut)
- Bottom status & zoom bar displaying image format, resolution, file size, 90° Rotate Left/Right controls, Fit-to-Window, and smooth `100%–800%` zoom slider
- **Smart Rotate & Save-on-Leave**: rotate with `R` / `Shift+R` or bottom bar buttons; changes save automatically in the background when switching images or closing the app (if net rotation is non-zero), preserving original Windows timestamps (`CreationTime` / `LastWriteTime`), EXIF/AI metadata, and original JPEG quantization tables without file bloat. HEIC/AVIF and animated images rotate safely in preview-only mode without modifying the file on disk
- Quick actions via context menu and shortcuts: **Copy Image** (`Ctrl+C`), **Copy File Path** (`Ctrl+Shift+C`), **Reveal in File Explorer**, and **Export Clean Image**
- High-DPI grid thumbnail browsing with WebP disk caching (~10× smaller than PNG), configurable disk cache cap (`Off / 256 MB / 512 MB / 1 GB`), and automatic stale-cache cleanup
- Fullscreen slideshow mode with configurable intervals and antialiased floating playback controls
- Animated GIF and animated WebP playback in the detail view
- Centered drag-and-drop start view with quick open actions and **Recent Folders** history
- Floating sort (`Name` / `Creation Time`) and folder refresh controls
- Keyboard navigation (`Arrow keys` / `Enter` / `R` / `Shift+R` / `Ctrl+C` / `Ctrl+Shift+C` / `I` / `Esc` / `Delete`)
- Safe delete (moves images to system Recycle Bin) with themed confirmation dialog and optional "Don't ask again"

### AI Metadata & Camera EXIF Inspection
- View embedded AI generation metadata from Stable Diffusion, ComfyUI, and Automatic1111 images (PNG, WebP EXIF, JPEG)
- Automatic **Camera** and **Shooting Info (EXIF)** cards for regular camera/phone photos (Camera model, Lens, Software, Focal Length with 35mm equivalent, Aperture, Shutter Speed, ISO, Exposure Bias, White Balance, Flash, and Date Taken)
- Real-time metadata search across folders plus structured field filtering (Model, LoRA, Sampler, Positive/Negative prompts, Camera/EXIF, and more)
- Card-based metadata panel with dedicated sections for Model, LoRA, Positive, Negative, Parameters, and Camera EXIF, plus one-click prompt copy
- **Export Clean Image**: strip embedded AI metadata / EXIF data cleanly when sharing images

### Settings, Interface & Privacy
- Lightweight themed **Settings** dialog: mouse wheel action (Zoom vs. Navigate), slideshow interval, default metadata panel state, delete confirmation toggle, configurable WebP disk cache limit with live stats & one-click clear, and Windows Default Apps shortcut
- Modern frameless Windows 11 top bar with native window snap, resize, rounded corners, and hover-to-expand vector toolbar buttons
- Refined Dark and Light themes with crisp HiDPI vector icons throughout
- Multi-language interface:
  - English
  - Simplified Chinese
  - Traditional Chinese
  - Japanese
  - Korean
- Remembers language, theme, preferences, sort order, and recent folders across sessions
- Fully offline, zero telemetry, no internet connection required

---

## Installation (Source)

Requires Python 3.10+

Clone the repository and install dependencies:

```bash
pip install -r requirements.txt
```

Dependencies:

- PyQt6
- Pillow
- pillow-heif
- Send2Trash

---

## Usage

Run the application:

```bash
python main.py
```

You can also pass an image or folder path directly:

```bash
python main.py path/to/image.png
```

---

## Build Executable & Installer (Optional)

To build both the fast-startup Windows installer (requires Inno Setup 6) and the standalone portable executable into `release/`:

```powershell
powershell -ExecutionPolicy Bypass -File .\installer\build_release.ps1 -Version "2.1.0"
```

Or build only the standalone portable executable with PyInstaller:

```bash
pyinstaller --noconsole --onefile --icon=app.ico --add-data "app.ico;." --collect-all pillow_heif --version-file=version.txt --name=AI_ImageViewer main.py
```

---

## Version

### v2.1.0

Major daily image viewer upgrade: broad photo format support, Camera EXIF inspection, save-on-leave rotation, Settings dialog, Windows installer, and modern viewer loading/caching architecture.

New:
- **Broad 22-Format Support**: added Apple `HEIC/HEIF/HIF` (via `pillow-heif`), `AVIF`, `TIFF/TIF`, `JFIF`, `ICO`, `TGA`, `DDS`, `QOI`, `JPEG 2000`, and `PPM/PGM/PBM`
- **Camera EXIF Panel**: displays `Camera` (Make/Model, Lens, Software) and `Shooting Info (EXIF)` (Focal Length with 35mm eq., Aperture, Shutter Speed, ISO, Exposure Bias, White Balance, Flash, Date Taken) for regular photos
- **Daily Viewer Actions**: Copy Image (`Ctrl+C`), Copy File Path (`Ctrl+Shift+C`), Reveal in File Explorer, and 90° Rotate Left/Right (`R` / `Shift+R` and bottom bar buttons)
- **Smart Rotate & Save-on-Leave**: rotates instantaneously in view and automatically persists to disk in the background only when switching images or closing the app (if net rotation is non-zero), preserving original Windows timestamps, EXIF/AI metadata, and original JPEG quantization tables without file bloat. HEIC/AVIF and animated images rotate safely in preview-only mode
- **Themed Settings Dialog**: mouse wheel mode (Zoom vs. Navigate), slideshow interval, default metadata panel visibility, delete confirmation toggle, configurable WebP disk cache cap (`Off / 256 MB / 512 MB / 1 GB`) with live cache stats & clear action, and Windows Default Apps shortcut
- **Windows Installer (`Setup.exe`) + Portable (`Portable.exe`)**: fast-startup Inno Setup 6 Windows 11 installer with automatic file association registration in Windows Default Apps alongside the standalone portable executable

Improvements:
- **Instant Single-Image Launch**: defers grid thumbnail generation and full-folder metadata indexing until entering Grid view, eliminating unnecessary disk writes when browsing photos across folders
- **In-Memory Neighbor Prefetching**: background-decodes adjacent images (`next`, `previous`, `next+1`) into a 6-item RAM LRU cache for instant sequential browsing
- **WebP Grid Thumbnail Cache**: switched disk thumbnails from PNG to WebP (~10× smaller on disk) with configurable size limits
- **Automatic EXIF Auto-Orientation**: respects camera EXIF orientation tags consistently across detail view, thumbnails, slideshow, and clean export
- Updated all 5 UI languages (`EN`, `ZH-CN`, `ZH-TW`, `JA`, `KO`) for all new features and settings

---

### v2.0.0

Major architecture and UI overhaul unifying the viewer into a modern daily image viewer and AI metadata workspace.

New:
- Modern frameless Windows 11 titlebar with native Aero Snap, edge resize, rounded corners, and hover-to-expand vector toolbar buttons
- Distraction-free default detail view with a collapsible metadata side panel (floating `i` toggle button, `I` shortcut, and `Esc` to collapse)
- Windows-Photos-style bottom status & zoom bar (format, resolution, file size, Fit button, zoom percentage, and `100%–800%` slider)
- Real-time metadata search bar and structured filter menu across the loaded folder
- Fullscreen slideshow mode with configurable playback intervals and antialiased floating controls
- Clean image export dialog to strip embedded AI metadata before sharing
- Recent Folders quick-access section on the start screen
- Fast CLI single-image opening with asynchronous background folder thumbnail & metadata loading
- Modularized codebase (`app/core`, `app/services`, `app/ui`, `app/utils`) with automatic settings migration from previous versions

Improvements:
- Dynamic HiDPI thumbnail rendering for crisp previews on 150%–250%+ displays
- Replaced raster/glyph UI controls with native DPI-aware vector drawing for crisp edges at any display scale
- Simplified the metadata drawer header and improved visual hierarchy in both Dark and Light themes
- Updated all 5 UI languages (`EN`, `ZH-CN`, `ZH-TW`, `JA`, `KO`) for every new feature

---

### v1.2.3

Metadata parsing accuracy and detail-view interaction update.

New:
- Added floating previous and next controls in the image detail view for faster mouse navigation
- Added responsive layouts for long prompts and long parameter values
- Added structured model and LoRA details from Civitai resource metadata

Improvements:
- Improved ComfyUI metadata parsing for newer workflows, including Krea2 and Z-Image output
- Fixed Positive and Negative prompt extraction when a workflow uses conditioning passthrough or empty-conditioning nodes
- LoRA information now reflects the active generation path and does not show a LoRA disabled by a workflow switch
- Improved Model, LoRA, and parameter presentation with cleaner structured cards and consistent row heights
- Improved detail-view navigation, selection restoration, and metadata layout updates during resizing

---

### v1.2.2

Image format and loading performance update.

New:
- Added GIF image support
- Added animated GIF and animated WebP playback in the detail view
- Added WebP metadata reading for ComfyUI generation data stored in EXIF

Improvements:
- Improved Positive and Negative prompt parsing for ComfyUI WebP images
- Improved thumbnail loading performance with memory and disk caching
- Improved thumbnail cache cleanup for externally deleted or replaced images
- Improved multi-instance cache safety when running more than one viewer
- Refined drag-and-drop responsiveness and large-folder loading behavior

---

### v1.2.1

Minor UX refinement update.

New:
- Added a custom delete confirmation dialog styled to match the application UI
- Added a "Don't ask again" option for delete confirmation

Improvements:
- Set Delete as the default confirmation action for faster keyboard workflow
- Refined delete dialog layout, spacing, colors, and button proportions
- Continued UI polish and quality-of-life refinements

---

### v1.2.0

Major UI refinement update.

New:
- Redesigned metadata details with a new card-based panel
- Added a summary section for filename, resolution, and current image position
- Added dedicated sections for Model, LoRA, Positive, Negative, and Parameters

Improvements:
- Improved parameter readability with a clearer structured layout
- Updated empty-state experience for a cleaner startup view
- Refined light and dark theme styling
- Improved thumbnail loading and refresh behavior
- Improved overall UI polish and metadata viewing experience

---

### v1.1.1

Quality-of-life update.

New:
- Added folder refresh support
- Added loading status feedback for thumbnail generation
- Added load-complete feedback after thumbnail loading

Improvements:
- Updated floating action menu with sort and refresh actions
- Updated sorting from Modified Time to Creation Time
- Improved window startup behavior and centered launch
- Improved overall UI polish and state handling
- Improved thumbnail loading and selection restore behavior

---

### v1.1.0

Major usability update.

New:
- Grid thumbnail browsing
- Folder loading support
- Floating sort menu (Name / Modified Time)
- Keyboard navigation (Arrow keys / Enter / Delete)
- Safe delete (images moved to system Recycle Bin)

Improvements:
- Improved browsing workflow
- Automatic grid layout based on window size
- UI refinements and smoother navigation

Dependencies:
- Added `send2trash` for safe file deletion

---

### v1.0.1

Updates:
- Added Traditional Chinese, Japanese, and Korean UI languages
- App now remembers language and theme settings after restart

---

### v1.0.0

Initial release.

Basic functionality:
- Drag & drop image support
- View embedded AI image metadata
- Minimal offline interface

---

## Support

If you find this tool useful, you can support future development:

☕ https://buymeacoffee.com/creativelax
