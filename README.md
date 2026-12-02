# AI Image Metadata Viewer

A fast, lightweight desktop image viewer and metadata inspector for AI-generated images  
(Stable Diffusion / ComfyUI / Automatic1111).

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

Prebuilt Windows executable is available on the [Releases](https://github.com/creativelab-studio/ai-image-metadata-viewer/releases) page.

---

## Features

### Viewing & Browsing
- Designed to work as a fast daily desktop image viewer as well as an AI metadata inspector
- Distraction-free image detail view with metadata collapsed by default (toggle anytime via the floating `i` button or `I` shortcut)
- Bottom status & zoom bar displaying image format, resolution, file size, Fit-to-Window, and smooth `100%–800%` zoom slider
- High-DPI grid thumbnail browsing with automatic dynamic resolution scaling, memory/disk caching, and automatic stale-cache cleanup
- Fast single-image CLI launch (opens immediately in detail view while indexing the surrounding folder in the background)
- Fullscreen slideshow mode with configurable intervals and antialiased floating playback controls
- Animated GIF and animated WebP playback in the detail view
- Centered drag-and-drop start view with quick open actions and **Recent Folders** history
- Floating sort (`Name` / `Creation Time`) and folder refresh controls
- Keyboard navigation (`Arrow keys` / `Enter` / `I` / `Esc` / `Delete`)
- Safe delete (moves images to system Recycle Bin) with themed confirmation dialog and optional "Don't ask again"

### AI Metadata Inspection & Tools
- View embedded metadata from Stable Diffusion, ComfyUI, and Automatic1111 images (PNG, WebP EXIF, JPEG)
- Real-time metadata search across folders plus structured field filtering (Model, LoRA, Sampler, Positive/Negative prompts, and more)
- Card-based metadata panel with dedicated sections for Model, LoRA, Positive, Negative, and Parameters, plus one-click prompt copy
- **Export Clean Image**: strip embedded AI metadata / EXIF data cleanly when sharing images

### Interface & Privacy
- Modern frameless Windows 11 top bar with native window snap, resize, rounded corners, and hover-to-expand vector toolbar buttons
- Refined Dark and Light themes with crisp HiDPI vector icons throughout
- Multi-language interface:
  - English
  - Simplified Chinese
  - Traditional Chinese
  - Japanese
  - Korean
- Remembers language, theme, sort preference, and recent folders across sessions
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

## Build Executable (Optional)

To create a standalone Windows executable:

```bash
pyinstaller --noconsole --onefile --icon=app.ico --add-data "app.ico;." --version-file=version.txt --name=AI_ImageViewer main.py
```

---

## Version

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
