import hashlib
import json
import os
import tempfile
import time

from PyQt6.QtCore import QLockFile, QStandardPaths
from PyQt6.QtGui import QPixmap

from app.core.constants import (
    THUMBNAIL_CLEANUP_BATCH_SIZE,
    THUMBNAIL_CLEANUP_INTERVAL_MS,
    THUMBNAIL_DISK_MAX_AGE_SECONDS,
    THUMBNAIL_DISK_MAX_BYTES,
    THUMBNAIL_ICON_SIZE,
    THUMBNAIL_MEMORY_MAX_BYTES,
    THUMBNAIL_MEMORY_TARGET_BYTES,
)


class ThumbnailCacheMixin:
    def _resolve_thumbnail_cache_dir(self):
        base_dir = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.CacheLocation)
        if not base_dir:
            base_dir = os.path.join(tempfile.gettempdir(), 'AI_ImageViewer')
        cache_dir = os.path.join(base_dir, 'thumbnail_cache')
        try:
            os.makedirs(cache_dir, exist_ok=True)
            return cache_dir
        except Exception:
            return None

    def get_thumbnail_cache_stats(self):
        cache_dir = getattr(self, "_thumbnail_cache_dir", None)
        if not cache_dir or not os.path.isdir(cache_dir):
            return 0, 0
        count = 0
        total_bytes = 0
        try:
            with os.scandir(cache_dir) as it:
                for entry in it:
                    if entry.is_file() and entry.name.lower().endswith((".webp", ".png")):
                        count += 1
                        try:
                            total_bytes += entry.stat().st_size
                        except OSError:
                            pass
        except OSError:
            pass
        return count, total_bytes

    def clear_all_thumbnail_cache(self):
        removed = 0
        freed = 0
        if hasattr(self, "_thumbnail_memory_cache"):
            self._thumbnail_memory_cache.clear()
        self._thumbnail_memory_bytes = 0
        if hasattr(self, "_thumbnail_cache_index"):
            self._thumbnail_cache_index.clear()
        if hasattr(self, "_thumbnail_cache_path_map"):
            self._thumbnail_cache_path_map.clear()
        if hasattr(self, "_thumbnail_cache_folder_map"):
            self._thumbnail_cache_folder_map.clear()
        if hasattr(self, "_thumbnail_cache_removed_keys"):
            self._thumbnail_cache_removed_keys.clear()
        self._thumbnail_cache_index_dirty = False

        cache_dir = getattr(self, "_thumbnail_cache_dir", None)
        if cache_dir and os.path.isdir(cache_dir):
            try:
                with os.scandir(cache_dir) as it:
                    for entry in it:
                        if not entry.is_file():
                            continue
                        low = entry.name.lower()
                        if low.endswith((".webp", ".png")) or low in ("index.json", "index.json.lock"):
                            try:
                                size = entry.stat().st_size
                            except OSError:
                                size = 0
                            try:
                                os.remove(entry.path)
                                if low.endswith((".webp", ".png")):
                                    removed += 1
                                    freed += size
                            except OSError:
                                pass
            except OSError:
                pass
        return removed, freed

    def load_thumbnail_cache_index(self):
        self._thumbnail_cache_index = {}
        self._thumbnail_cache_path_map = {}
        self._thumbnail_cache_folder_map = {}
        if not self._thumbnail_disk_cache_enabled or not self._thumbnail_cache_index_path:
            return
        try:
            with open(self._thumbnail_cache_index_path, 'r', encoding='utf-8') as fh:
                data = json.load(fh)
            if isinstance(data, dict):
                self._thumbnail_cache_index = data
        except Exception:
            self._thumbnail_cache_index = {}
        self._rebuild_thumbnail_cache_path_map()

    def _rebuild_thumbnail_cache_path_map(self):
        self._thumbnail_cache_path_map = {}
        self._thumbnail_cache_folder_map = {}
        for cache_key, entry in self._thumbnail_cache_index.items():
            path = os.path.normpath(entry.get('path', ''))
            if not path:
                continue
            self._thumbnail_cache_path_map.setdefault(path, set()).add(cache_key)
            folder = os.path.normcase(os.path.dirname(path))
            self._thumbnail_cache_folder_map.setdefault(folder, set()).add(path)

    def schedule_thumbnail_cache_save(self):
        if not self._thumbnail_disk_cache_enabled:
            return
        self._thumbnail_cache_index_dirty = True
        self._thumbnail_cache_save_timer.start(800)

    def save_thumbnail_cache_index(self):
        if not self._thumbnail_disk_cache_enabled or not self._thumbnail_cache_index_dirty:
            return
        lock = QLockFile(self._thumbnail_cache_index_path + '.lock')
        lock.setStaleLockTime(30000)
        if not lock.tryLock(150):
            self._thumbnail_cache_save_timer.start(1200)
            return
        tmp_path = None
        try:
            os.makedirs(self._thumbnail_cache_dir, exist_ok=True)
            merged_index = {}
            try:
                with open(self._thumbnail_cache_index_path, 'r', encoding='utf-8') as fh:
                    existing = json.load(fh)
                if isinstance(existing, dict):
                    merged_index.update(existing)
            except Exception:
                pass
            for removed_key in self._thumbnail_cache_removed_keys:
                merged_index.pop(removed_key, None)
            merged_index.update(self._thumbnail_cache_index)

            tmp_path = f"{self._thumbnail_cache_index_path}.{os.getpid()}.{id(self)}.tmp"
            with open(tmp_path, 'w', encoding='utf-8') as fh:
                json.dump(merged_index, fh, ensure_ascii=False, separators=(',', ':'))
            os.replace(tmp_path, self._thumbnail_cache_index_path)
            self._thumbnail_cache_index = merged_index
            self._rebuild_thumbnail_cache_path_map()
            self._thumbnail_cache_removed_keys.clear()
            self._thumbnail_cache_index_dirty = False
        except Exception:
            if tmp_path:
                try:
                    os.remove(tmp_path)
                except Exception:
                    pass
            self._thumbnail_cache_save_timer.start(1500)
        finally:
            lock.unlock()

    def schedule_thumbnail_cache_cleanup(self, delay_ms=4000):
        if not self._thumbnail_disk_cache_enabled:
            return
        self._thumbnail_cleanup_start_timer.start(delay_ms)

    def _is_thumbnail_cleanup_busy(self):
        if self._loading_in_progress or self._thumbnail_tasks_remaining > 0:
            return True
        if getattr(self, '_drop_handling', False):
            return True
        if hasattr(self, 'detail_animation_timer') and self.detail_animation_timer.isActive():
            return True
        if getattr(self, 'slideshow_running', False):
            return True
        return False

    def _release_thumbnail_cleanup_lock(self):
        lock = self._thumbnail_cleanup_lock
        self._thumbnail_cleanup_lock = None
        if lock is not None:
            try:
                lock.unlock()
            except Exception:
                pass

    def _reset_thumbnail_cleanup_state(self):
        self._thumbnail_cleanup_running = False
        self._thumbnail_cleanup_items = []
        self._thumbnail_cleanup_pos = 0
        self._thumbnail_cleanup_snapshot_keys = set()
        self._thumbnail_cleanup_valid_entries = {}
        self._thumbnail_cleanup_total_size = 0
        self._thumbnail_cleanup_removed = False
        self._release_thumbnail_cleanup_lock()

    def cleanup_thumbnail_cache(self):
        if not self._thumbnail_disk_cache_enabled or self._thumbnail_cleanup_running:
            return
        if self._is_thumbnail_cleanup_busy():
            return
        cleanup_lock = QLockFile(os.path.join(self._thumbnail_cache_dir, 'cleanup.lock'))
        cleanup_lock.setStaleLockTime(30000)
        if not cleanup_lock.tryLock(50):
            return
        self._thumbnail_cleanup_lock = cleanup_lock
        self._thumbnail_cleanup_running = True
        self._thumbnail_cleanup_items = list(self._thumbnail_cache_index.items())
        self._thumbnail_cleanup_snapshot_keys = set(self._thumbnail_cache_index.keys())
        self._thumbnail_cleanup_pos = 0
        self._thumbnail_cleanup_valid_entries = {}
        self._thumbnail_cleanup_total_size = 0
        self._thumbnail_cleanup_removed = False
        self._cleanup_thumbnail_cache_step()

    def _cleanup_thumbnail_cache_step(self):
        if not self._thumbnail_cleanup_running:
            return
        if self._is_thumbnail_cleanup_busy():
            self._reset_thumbnail_cleanup_state()
            return

        now = time.time()
        end_pos = min(
            len(self._thumbnail_cleanup_items),
            self._thumbnail_cleanup_pos + THUMBNAIL_CLEANUP_BATCH_SIZE,
        )

        for cache_key, entry in self._thumbnail_cleanup_items[self._thumbnail_cleanup_pos:end_pos]:
            path = os.path.normpath(entry.get('path', ''))
            cache_file = self._thumbnail_cache_file(cache_key)
            if not path or not cache_file or not os.path.exists(cache_file):
                self._thumbnail_cleanup_removed = True
                continue
            if now - float(entry.get('atime', now)) > THUMBNAIL_DISK_MAX_AGE_SECONDS:
                try:
                    os.remove(cache_file)
                except Exception:
                    pass
                self._thumbnail_cleanup_removed = True
                continue
            try:
                file_size = os.path.getsize(cache_file)
            except Exception:
                file_size = 0
            entry['file_size'] = file_size
            self._thumbnail_cleanup_total_size += file_size
            self._thumbnail_cleanup_valid_entries[cache_key] = entry

        self._thumbnail_cleanup_pos = end_pos
        if self._thumbnail_cleanup_pos < len(self._thumbnail_cleanup_items):
            self._thumbnail_cleanup_timer.start(THUMBNAIL_CLEANUP_INTERVAL_MS)
            return

        valid_entries = self._thumbnail_cleanup_valid_entries
        max_disk_bytes = getattr(self, "_thumbnail_disk_max_bytes", THUMBNAIL_DISK_MAX_BYTES)
        if self._thumbnail_cleanup_total_size > max_disk_bytes:
            overflow = self._thumbnail_cleanup_total_size - max_disk_bytes
            ordered = sorted(valid_entries.items(), key=lambda kv: kv[1].get('atime', 0))
            for cache_key, entry in ordered:
                cache_file = self._thumbnail_cache_file(cache_key)
                file_size = int(entry.get('file_size', 0))
                try:
                    if cache_file and os.path.exists(cache_file):
                        os.remove(cache_file)
                except Exception:
                    pass
                valid_entries.pop(cache_key, None)
                self._thumbnail_cleanup_removed = True
                overflow -= file_size
                if overflow <= 0:
                    break

        if self._thumbnail_cleanup_removed or len(valid_entries) != len(self._thumbnail_cache_index):
            for cache_key, entry in self._thumbnail_cache_index.items():
                if cache_key not in self._thumbnail_cleanup_snapshot_keys:
                    valid_entries[cache_key] = entry
            self._thumbnail_cache_removed_keys.update(
                self._thumbnail_cleanup_snapshot_keys - set(valid_entries.keys())
            )
            self._thumbnail_cache_index = valid_entries
            self._rebuild_thumbnail_cache_path_map()
            self.schedule_thumbnail_cache_save()

        self._reset_thumbnail_cleanup_state()

    def _get_file_signature(self, path):
        try:
            st = os.stat(path)
            mtime_ns = getattr(st, 'st_mtime_ns', int(st.st_mtime * 1_000_000_000))
            return mtime_ns, st.st_size
        except Exception:
            return None

    def _thumbnail_render_params(self):
        dpr = min(3.0, max(1.0, float(self.devicePixelRatioF() or 1.0)))
        px = max(THUMBNAIL_ICON_SIZE, int(round(THUMBNAIL_ICON_SIZE * dpr)))
        return (px, px), dpr

    def _make_thumbnail_cache_key(self, path, signature, target_px=None):
        if not signature:
            return None
        norm = os.path.normcase(os.path.normpath(path))
        mtime_ns, size = signature
        if target_px is None:
            target_px = self._thumbnail_render_params()[0][0]
        raw = f'{norm}|{mtime_ns}|{size}|px{int(target_px)}'.encode('utf-8', 'ignore')
        return hashlib.sha1(raw).hexdigest()

    def _thumbnail_cache_file(self, cache_key):
        if not self._thumbnail_disk_cache_enabled or not cache_key:
            return None
        return os.path.join(self._thumbnail_cache_dir, f'{cache_key}.webp')

    def _touch_thumbnail_cache_entry(self, cache_key):
        entry = self._thumbnail_cache_index.get(cache_key)
        if not entry:
            return
        entry['atime'] = time.time()
        self.schedule_thumbnail_cache_save()

    def _track_thumbnail_cache_key(self, path, cache_key):
        if not path or not cache_key:
            return
        norm = os.path.normpath(path)
        self._thumbnail_cache_path_map.setdefault(norm, set()).add(cache_key)
        folder = os.path.normcase(os.path.dirname(norm))
        self._thumbnail_cache_folder_map.setdefault(folder, set()).add(norm)

    def _register_thumbnail_cache_entry(self, cache_key, path, signature, cache_file):
        if not cache_key or not path:
            return
        self._track_thumbnail_cache_key(path, cache_key)
        if not self._thumbnail_disk_cache_enabled or not cache_file:
            return
        file_size = 0
        try:
            if os.path.exists(cache_file):
                file_size = os.path.getsize(cache_file)
        except Exception:
            file_size = 0
        mtime_ns, size = signature if signature else (None, None)
        self._thumbnail_cache_index[cache_key] = {
            'path': os.path.normpath(path),
            'mtime_ns': mtime_ns,
            'size': size,
            'atime': time.time(),
            'file_size': file_size,
        }
        self.schedule_thumbnail_cache_save()

    def _remove_thumbnail_cache_entry(self, cache_key, remove_file=True):
        entry = self._thumbnail_cache_index.pop(cache_key, None)
        self._thumbnail_cache_removed_keys.add(cache_key)
        if entry:
            path = os.path.normpath(entry.get('path', ''))
            if path in self._thumbnail_cache_path_map:
                self._thumbnail_cache_path_map[path].discard(cache_key)
                if not self._thumbnail_cache_path_map[path]:
                    self._thumbnail_cache_path_map.pop(path, None)
                    folder = os.path.normcase(os.path.dirname(path))
                    if folder in self._thumbnail_cache_folder_map:
                        self._thumbnail_cache_folder_map[folder].discard(path)
                        if not self._thumbnail_cache_folder_map[folder]:
                            self._thumbnail_cache_folder_map.pop(folder, None)
            self.schedule_thumbnail_cache_save()
        for mapped_path, key_set in list(self._thumbnail_cache_path_map.items()):
            if cache_key in key_set:
                key_set.discard(cache_key)
                if not key_set:
                    self._thumbnail_cache_path_map.pop(mapped_path, None)
                    folder = os.path.normcase(os.path.dirname(mapped_path))
                    if folder in self._thumbnail_cache_folder_map:
                        self._thumbnail_cache_folder_map[folder].discard(mapped_path)
                        if not self._thumbnail_cache_folder_map[folder]:
                            self._thumbnail_cache_folder_map.pop(folder, None)
        pixmap_entry = self._thumbnail_memory_cache.pop(cache_key, None)
        if pixmap_entry:
            self._thumbnail_memory_bytes = max(0, self._thumbnail_memory_bytes - pixmap_entry[1])
        if remove_file:
            cache_file = self._thumbnail_cache_file(cache_key)
            if cache_file and os.path.exists(cache_file):
                try:
                    os.remove(cache_file)
                except Exception:
                    pass

    def remove_thumbnail_cache_for_path(self, path):
        norm = os.path.normpath(path)
        keys = set(self._thumbnail_cache_path_map.get(norm, set()))
        signature = self._get_file_signature(path)
        cache_key = self._make_thumbnail_cache_key(path, signature)
        if cache_key:
            keys.add(cache_key)
        for key in list(keys):
            self._remove_thumbnail_cache_entry(key, remove_file=True)

    def prune_thumbnail_cache_for_folder(self, folder_path, live_paths):
        if not self._thumbnail_disk_cache_enabled or not folder_path:
            return

        folder_norm = os.path.normcase(os.path.normpath(folder_path))
        live_set = {
            os.path.normcase(os.path.normpath(path))
            for path in live_paths
        }
        stale_keys = []
        for path in list(self._thumbnail_cache_folder_map.get(folder_norm, set())):
            if os.path.normcase(path) not in live_set:
                stale_keys.extend(self._thumbnail_cache_path_map.get(path, set()))

        for cache_key in stale_keys:
            self._remove_thumbnail_cache_entry(cache_key, remove_file=True)

    def _estimate_image_bytes(self, image_or_pixmap):
        try:
            if isinstance(image_or_pixmap, QPixmap):
                image = image_or_pixmap.toImage()
                return max(1, image.sizeInBytes())
            return max(1, image_or_pixmap.sizeInBytes())
        except Exception:
            try:
                return max(1, image_or_pixmap.width() * image_or_pixmap.height() * 4)
            except Exception:
                return 1

    def _put_memory_thumbnail(self, cache_key, path, pixmap, estimated_bytes=None):
        if not cache_key or pixmap.isNull():
            return
        if cache_key in self._thumbnail_memory_cache:
            _, old_size = self._thumbnail_memory_cache.pop(cache_key)
            self._thumbnail_memory_bytes = max(0, self._thumbnail_memory_bytes - old_size)
        size_bytes = estimated_bytes if estimated_bytes is not None else self._estimate_image_bytes(pixmap)
        self._thumbnail_memory_cache[cache_key] = (pixmap, size_bytes)
        self._thumbnail_memory_cache.move_to_end(cache_key)
        self._thumbnail_memory_bytes += size_bytes
        self._track_thumbnail_cache_key(path, cache_key)
        while self._thumbnail_memory_bytes > THUMBNAIL_MEMORY_MAX_BYTES and self._thumbnail_memory_cache:
            old_key, (_, old_size) = self._thumbnail_memory_cache.popitem(last=False)
            self._thumbnail_memory_bytes = max(0, self._thumbnail_memory_bytes - old_size)
        while self._thumbnail_memory_bytes > THUMBNAIL_MEMORY_TARGET_BYTES and len(self._thumbnail_memory_cache) > 1:
            old_key, (_, old_size) = self._thumbnail_memory_cache.popitem(last=False)
            self._thumbnail_memory_bytes = max(0, self._thumbnail_memory_bytes - old_size)

    def _get_memory_thumbnail(self, cache_key):
        if not cache_key:
            return None
        entry = self._thumbnail_memory_cache.get(cache_key)
        if not entry:
            return None
        pixmap, size_bytes = entry
        self._thumbnail_memory_cache.move_to_end(cache_key)
        return pixmap
