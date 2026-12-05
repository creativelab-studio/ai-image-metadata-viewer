import os
import re
from dataclasses import dataclass, field

from PIL import Image, ImageOps


INVALID_FILENAME_CHARS = r'<>:"/\|?*'


@dataclass
class CleanExportResult:
    exported_paths: list[str] = field(default_factory=list)
    failed_paths: list[str] = field(default_factory=list)
    skipped_paths: list[str] = field(default_factory=list)


class CleanImageExporter:
    def default_export_dir(self, paths: list[str]) -> str:
        if not paths:
            return ""
        return os.path.join(os.path.dirname(os.path.abspath(paths[0])), "Clean")

    def export(self, paths: list[str], export_dir: str, suffix: str = "_clean") -> CleanExportResult:
        result = CleanExportResult()
        export_dir = os.path.abspath(export_dir)
        suffix = self._safe_suffix(suffix)

        try:
            os.makedirs(export_dir, exist_ok=True)
        except OSError:
            result.failed_paths.extend(paths)
            return result

        for path in dict.fromkeys(paths):
            if not path or not os.path.isfile(path):
                result.skipped_paths.append(path)
                continue

            try:
                output_path = self._next_available_path(path, export_dir, suffix)
                self._save_clean_png(path, output_path)
                result.exported_paths.append(output_path)
            except Exception:
                result.failed_paths.append(path)

        return result

    def _save_clean_png(self, source_path: str, output_path: str):
        with Image.open(source_path) as image:
            if getattr(image, "is_animated", False):
                image.seek(0)
            else:
                image = ImageOps.exif_transpose(image)

            has_alpha = image.mode in ("RGBA", "LA") or "transparency" in image.info
            frame = image.convert("RGBA" if has_alpha else "RGB")
            frame.save(output_path, "PNG", optimize=True)

    def _next_available_path(self, source_path: str, export_dir: str, suffix: str) -> str:
        stem = os.path.splitext(os.path.basename(source_path))[0]
        base_name = self._safe_filename(f"{stem}{suffix}") or "image_clean"
        candidate = os.path.join(export_dir, f"{base_name}.png")
        if not os.path.exists(candidate):
            return candidate

        counter = 1
        while True:
            candidate = os.path.join(export_dir, f"{base_name}_{counter:03d}.png")
            if not os.path.exists(candidate):
                return candidate
            counter += 1

    def _safe_suffix(self, suffix: str) -> str:
        suffix = (suffix or "_clean").strip() or "_clean"
        return self._safe_filename(suffix)

    def _safe_filename(self, value: str) -> str:
        value = "".join("_" if ch in INVALID_FILENAME_CHARS else ch for ch in value)
        return re.sub(r"\s+", " ", value).strip().strip(".")
