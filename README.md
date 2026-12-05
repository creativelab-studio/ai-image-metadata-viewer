# AI Image Metadata Viewer

Looking for a faster, cleaner image viewer for Windows?  
Open everyday photos (including WebP, HEIC, AVIF, and TIFF) in an instant, browse smoothly without bloat, and inspect embedded AI metadata from Stable Diffusion, ComfyUI, and Automatic1111 whenever you need it.

100% offline. Zero telemetry. Just your images.

![AI Image Metadata Viewer](screenshots/hero-banner.png)

---

## Screenshots

### Drag & drop start view with Recent Folders

![Drop Interface](screenshots/drop-view.png)

### Distraction-free image viewer

![Image Detail View](screenshots/main-panel.png)

### Collapsible metadata inspector

![Metadata Panel](screenshots/metadata-panel.png)

### Grid browsing with real-time metadata search & filters

![Grid View](screenshots/grid-view.png)

---

## Download

Prebuilt Windows packages are available on the [Releases](https://github.com/creativelab-studio/ai-image-metadata-viewer/releases) page:

- **Windows Installer (Recommended)** — Fast-startup setup with automatic Windows Default Apps registration and clean uninstaller.
- **Portable Executable** — Single-file standalone `.exe` with no installation required.

---

## Features

### Viewing & Daily Workflow
- **Instant Single-Image Launch** — Opens photos immediately in detail view and defers grid thumbnail generation until you switch to Grid view.
- **Smooth Sequential Browsing** — Prefetches adjacent images in memory (RAM LRU cache) for lag-free navigation across high-resolution photos.
- **Broad Format Support** — Supports 22 image formats including PNG, JPG/JPEG/JFIF, WebP, Apple HEIC/HEIF/HIF, AVIF, TIFF, GIF, BMP, ICO, TGA, DDS, QOI, JPEG 2000, and PPM/PGM/PBM, plus animated GIF/WebP playback.
- **Smart 90° Rotation** — Rotates instantly in view (`R` / `Shift+R`) and saves automatically in the background when leaving the image or closing the app, preserving timestamps, EXIF/AI metadata, and JPEG quality. HEIC/AVIF and animated images rotate safely in preview-only mode.
- **Quick Actions & Navigation** — Bottom status and zoom bar (`100%–800%`), fullscreen slideshow, Copy Image (`Ctrl+C`), Copy Path (`Ctrl+Shift+C`), Reveal in Explorer, and safe Recycle Bin delete.
- **HiDPI Grid & WebP Cache** — Dynamic high-DPI thumbnails with compact WebP disk caching, configurable cache limit (`Off / 256 MB / 512 MB / 1 GB`), sorting, and Recent Folders history.

### Metadata & Export
- **AI Generation Metadata** — Reads embedded metadata from Stable Diffusion, ComfyUI, and Automatic1111 images (PNG, WebP EXIF, JPEG) in a clean collapsible side panel with one-click prompt copy.
- **Camera EXIF Panel** — Displays camera, lens, software, focal length (with 35mm eq.), aperture, shutter speed, ISO, white balance, flash, and capture date for regular photos.
- **Automatic EXIF Orientation** — Applies camera orientation tags consistently across detail view, thumbnails, slideshow, and export.
- **Real-Time Search & Filters** — Instant folder search and field filtering across prompts, models, LoRAs, samplers, and EXIF info.
- **Export Clean Image** — Strips embedded AI metadata and EXIF data cleanly before sharing.

### Interface & Settings
- **Windows 11 Frameless UI** — Native Aero Snap, edge resize, rounded corners, hover-to-expand toolbar controls, and crisp HiDPI vector icons in Dark and Light themes.
- **Lightweight Settings Dialog** — Configure mouse wheel mode (Zoom or Navigate), slideshow interval, default metadata panel state, delete confirmation, disk cache cap, and Windows Default Apps.
- **Multi-Language Support** — English, Simplified Chinese, Traditional Chinese, Japanese, and Korean.
- **Private & Offline** — Remembers your preferences locally with zero telemetry or network requests.

---

## Installation (Source)

Requires Python 3.10+.

```bash
pip install -r requirements.txt
```

Dependencies:
- `PyQt6`
- `Pillow`
- `pillow-heif`
- `Send2Trash`

---

## Usage

```bash
python main.py
```

Open a specific image or folder directly:

```bash
python main.py path/to/image.png
```

---

## Build Packages (Optional)

Build both the Windows installer (requires Inno Setup 6) and portable executable into `release/`:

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

Daily image viewer upgrade adding broad photo format support, Camera EXIF inspection, save-on-leave rotation, Settings, a Windows installer, and a faster loading/caching architecture.

New:
- Added support for 22 image formats, including Apple HEIC/HEIF/HIF, AVIF, TIFF, JFIF, ICO, TGA, DDS, QOI, JPEG 2000, and PPM/PGM/PBM
- Added Camera and Shooting Info (EXIF) cards for regular camera and phone photos
- Added Copy Image (`Ctrl+C`), Copy File Path (`Ctrl+Shift+C`), Reveal in File Explorer, and 90° Rotate Left/Right (`R` / `Shift+R` and bottom bar buttons)
- Added smart save-on-leave rotation that persists changes in the background when switching images or closing the app while preserving original timestamps, EXIF/AI metadata, and JPEG quantization tables (HEIC/AVIF and animated images remain preview-only)
- Added a themed Settings dialog for mouse wheel behavior, slideshow interval, default metadata panel state, delete confirmation, WebP disk cache limit and cleanup, and Windows Default Apps
- Added a fast-startup Windows 11 installer (`Setup.exe`) with automatic Default Apps registration alongside the portable executable (`Portable.exe`)

Improvements:
- Deferred grid thumbnail generation and full-folder metadata indexing on single-image launch for faster opening and zero unnecessary disk writes
- Added an in-memory neighbor prefetcher (RAM LRU cache) for smoother sequential browsing
- Switched grid disk thumbnails from PNG to WebP (~10× smaller on disk) with configurable size caps
- Applied automatic EXIF orientation consistently across detail view, thumbnails, slideshow, and clean export
- Updated all 5 UI languages (`EN`, `ZH-CN`, `ZH-TW`, `JA`, `KO`)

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
