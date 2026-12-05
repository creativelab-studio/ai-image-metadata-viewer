import ctypes
import os
import sys
from ctypes import wintypes

from PIL import Image, ImageOps, JpegImagePlugin, PngImagePlugin
from PyQt6.QtGui import QImage, QPixmap

_EXTRA_FORMATS_REGISTERED = False

# Formats safe and fast to re-save on disk while preserving metadata & timestamps.
# HEIF/HEIC/AVIF are intentionally preview-only to avoid slow CPU re-encoding,
# 2-3x file bloat, and stripping Apple HDR Gain Maps / depth auxiliary layers.
_WRITABLE_ROTATE_FORMATS = {"PNG", "JPEG", "WEBP", "BMP", "GIF", "TIFF", "TGA", "PPM"}
_PREVIEW_ONLY_FORMATS = {"HEIF", "AVIF", "ICO", "DDS", "QOI", "JPEG2000"}
_PREVIEW_ONLY_EXTS = {".heic", ".heif", ".hif", ".avif", ".ico", ".dds", ".qoi", ".jp2", ".j2k"}


def register_extra_image_formats():
    """Register optional Pillow opener plugins (e.g. pillow-heif for HEIC/HEIF/HIF)."""
    global _EXTRA_FORMATS_REGISTERED
    if _EXTRA_FORMATS_REGISTERED:
        return
    _EXTRA_FORMATS_REGISTERED = True
    try:
        import pillow_heif

        pillow_heif.register_heif_opener()
    except Exception:
        pass


register_extra_image_formats()


def is_rotation_autosave_supported(path: str | None) -> bool:
    if not path:
        return False
    ext = os.path.splitext(path)[1].lower()
    return ext not in _PREVIEW_ONLY_EXTS


def _capture_file_times(path: str):
    """Capture original file timestamps (including Windows CreationTime)."""
    try:
        st = os.stat(path)
        fallback = (st.st_atime_ns, st.st_mtime_ns)
    except OSError:
        return None

    if sys.platform != "win32":
        return ("posix", fallback)

    try:
        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        GENERIC_READ = 0x80000000
        FILE_SHARE_READ = 0x00000001
        FILE_SHARE_WRITE = 0x00000002
        FILE_SHARE_DELETE = 0x00000004
        OPEN_EXISTING = 3
        FILE_ATTRIBUTE_NORMAL = 0x80
        INVALID_HANDLE_VALUE = wintypes.HANDLE(-1).value

        handle = kernel32.CreateFileW(
            path,
            GENERIC_READ,
            FILE_SHARE_READ | FILE_SHARE_WRITE | FILE_SHARE_DELETE,
            None,
            OPEN_EXISTING,
            FILE_ATTRIBUTE_NORMAL,
            None,
        )
        if handle == INVALID_HANDLE_VALUE:
            return ("posix", fallback)
        try:
            ctime = wintypes.FILETIME()
            atime = wintypes.FILETIME()
            mtime = wintypes.FILETIME()
            if kernel32.GetFileTime(handle, ctypes.byref(ctime), ctypes.byref(atime), ctypes.byref(mtime)):
                return ("win32", (ctime, atime, mtime), fallback)
        finally:
            kernel32.CloseHandle(handle)
    except Exception:
        pass
    return ("posix", fallback)


def _restore_file_times(path: str, saved_times):
    """Restore original file timestamps (including Windows CreationTime) after atomic replace."""
    if not saved_times:
        return
    kind = saved_times[0]
    if kind == "win32" and sys.platform == "win32":
        ctime, atime, mtime = saved_times[1]
        fallback = saved_times[2]
        try:
            kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
            FILE_WRITE_ATTRIBUTES = 0x0100
            FILE_SHARE_READ = 0x00000001
            FILE_SHARE_WRITE = 0x00000002
            FILE_SHARE_DELETE = 0x00000004
            OPEN_EXISTING = 3
            FILE_ATTRIBUTE_NORMAL = 0x80
            INVALID_HANDLE_VALUE = wintypes.HANDLE(-1).value

            handle = kernel32.CreateFileW(
                path,
                FILE_WRITE_ATTRIBUTES,
                FILE_SHARE_READ | FILE_SHARE_WRITE | FILE_SHARE_DELETE,
                None,
                OPEN_EXISTING,
                FILE_ATTRIBUTE_NORMAL,
                None,
            )
            if handle != INVALID_HANDLE_VALUE:
                try:
                    if kernel32.SetFileTime(handle, ctypes.byref(ctime), ctypes.byref(atime), ctypes.byref(mtime)):
                        return
                finally:
                    kernel32.CloseHandle(handle)
        except Exception:
            pass
        try:
            os.utime(path, ns=fallback)
        except OSError:
            pass
    elif kind == "posix":
        try:
            os.utime(path, ns=saved_times[1])
        except OSError:
            pass


def pil2qimage(pil_image):
    try:
        pil_image.seek(0)
    except Exception:
        pass
    if pil_image.mode != "RGBA":
        pil_image = pil_image.convert("RGBA")
    else:
        pil_image = pil_image.copy()
    data = pil_image.tobytes("raw", "RGBA")
    qim = QImage(data, pil_image.size[0], pil_image.size[1], QImage.Format.Format_RGBA8888)
    return qim.copy()


def pil2pixmap(pil_image):
    return QPixmap.fromImage(pil2qimage(pil_image))


def rotate_image_file_preserving_metadata(path: str, clockwise_deg: int):
    """
    Rotate a supported static image file on disk by a multiple of 90 degrees clockwise,
    preserving AI generation metadata, camera EXIF, and original CreationTime / LastWriteTime.
    Returns (ok: bool, new_size: tuple[int, int] | None, status: str).
    """
    angle = int(clockwise_deg) % 360
    if angle == 0:
        return True, None, "noop"

    transpose_map = {
        90: Image.Transpose.ROTATE_270,
        180: Image.Transpose.ROTATE_180,
        270: Image.Transpose.ROTATE_90,
    }
    transpose_op = transpose_map.get(angle)
    if transpose_op is None:
        return False, None, "invalid_angle"

    norm_path = os.path.normpath(path)
    if not os.path.isfile(norm_path):
        return False, None, "missing"

    if not is_rotation_autosave_supported(norm_path):
        return False, None, "preview_only"

    saved_times = _capture_file_times(norm_path)
    tmp_path = None
    try:
        with Image.open(norm_path) as img:
            if getattr(img, "is_animated", False) and getattr(img, "n_frames", 1) > 1:
                return False, None, "animated"

            fmt = (img.format or "").upper()
            if not fmt:
                ext = os.path.splitext(norm_path)[1].lower()
                fmt = {
                    ".png": "PNG",
                    ".jpg": "JPEG",
                    ".jpeg": "JPEG",
                    ".jfif": "JPEG",
                    ".webp": "WEBP",
                    ".bmp": "BMP",
                    ".gif": "GIF",
                    ".tif": "TIFF",
                    ".tiff": "TIFF",
                    ".tga": "TGA",
                }.get(ext, "")

            if fmt in _PREVIEW_ONLY_FORMATS or fmt not in _WRITABLE_ROTATE_FORMATS:
                return False, None, "preview_only"

            info = dict(img.info or {})
            text_chunks = dict(getattr(img, "text", {}) or {})
            icc_profile = info.get("icc_profile")
            dpi = info.get("dpi")

            # Bake any EXIF orientation into pixel order FIRST, before resetting Orientation tag.
            oriented = ImageOps.exif_transpose(img)

            exif_bytes = None
            try:
                exif = img.getexif()
                if exif:
                    if 274 in exif:
                        exif[274] = 1
                    exif_bytes = exif.tobytes()
            except Exception:
                exif_bytes = info.get("exif")

            rotated = oriented.transpose(transpose_op)
            new_size = rotated.size

            save_kwargs = {}
            if fmt == "PNG":
                pnginfo = PngImagePlugin.PngInfo()
                merged_text = {}
                for k, v in text_chunks.items():
                    if isinstance(k, str) and isinstance(v, str):
                        merged_text[k] = v
                for k, v in info.items():
                    if isinstance(k, str) and isinstance(v, str) and k not in merged_text:
                        merged_text[k] = v
                for k, v in merged_text.items():
                    try:
                        v.encode("latin-1")
                        pnginfo.add_text(k, v)
                    except UnicodeEncodeError:
                        pnginfo.add_itxt(k, v)
                save_kwargs["pnginfo"] = pnginfo
                if icc_profile:
                    save_kwargs["icc_profile"] = icc_profile
                if dpi:
                    save_kwargs["dpi"] = dpi
                if exif_bytes:
                    save_kwargs["exif"] = exif_bytes
            elif fmt == "JPEG":
                if rotated.mode not in ("RGB", "L", "CMYK"):
                    rotated = rotated.convert("RGB")
                qtables = getattr(img, "quantization", None)
                sampling = -1
                try:
                    sampling = JpegImagePlugin.get_sampling(img)
                except Exception:
                    sampling = -1
                if isinstance(qtables, dict) and qtables and rotated.mode == img.mode:
                    save_kwargs["qtables"] = qtables
                    if sampling in (0, 1, 2):
                        save_kwargs["subsampling"] = sampling
                else:
                    save_kwargs["quality"] = 92
                save_kwargs["optimize"] = True
                if exif_bytes:
                    save_kwargs["exif"] = exif_bytes
                if icc_profile:
                    save_kwargs["icc_profile"] = icc_profile
                if dpi:
                    save_kwargs["dpi"] = dpi
            elif fmt == "WEBP":
                save_kwargs["quality"] = 95
                save_kwargs["method"] = 4
                if exif_bytes:
                    save_kwargs["exif"] = exif_bytes
                if icc_profile:
                    save_kwargs["icc_profile"] = icc_profile
            elif fmt == "TIFF":
                if exif_bytes:
                    save_kwargs["exif"] = exif_bytes
                if icc_profile:
                    save_kwargs["icc_profile"] = icc_profile
                if dpi:
                    save_kwargs["dpi"] = dpi

            folder = os.path.dirname(norm_path)
            base = os.path.basename(norm_path)
            tmp_path = os.path.join(folder, f".{base}.{os.getpid()}.rot.tmp")
            rotated.save(tmp_path, format=fmt, **save_kwargs)

        # Verify temp file is non-empty and readable before touching the original file.
        if not tmp_path or not os.path.isfile(tmp_path) or os.path.getsize(tmp_path) <= 0:
            raise OSError("Rotated temporary file is empty.")
        with Image.open(tmp_path) as check_img:
            if check_img.size != new_size:
                raise OSError("Rotated temporary file size mismatch.")

        os.replace(tmp_path, norm_path)
        tmp_path = None
        _restore_file_times(norm_path, saved_times)
        return True, new_size, "saved"
    except Exception:
        if tmp_path and os.path.exists(tmp_path):
            try:
                os.remove(tmp_path)
            except Exception:
                pass
        return False, None, "error"
