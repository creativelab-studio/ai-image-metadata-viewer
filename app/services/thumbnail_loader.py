import os

from PIL import Image
from PyQt6.QtCore import QObject, QRunnable, pyqtSignal
from PyQt6.QtGui import QImage

from app.core.constants import THUMBNAIL_RENDER_SIZE
from app.utils.image_utils import pil2qimage


class ThumbnailLoadSession:
    def __init__(self, request_id: int):
        self.request_id = request_id
        self.cancelled = False


class ThumbnailTaskSignals(QObject):
    result = pyqtSignal(object)
    finished = pyqtSignal(int)


class ThumbnailTask(QRunnable):
    def __init__(self, session, index, path, cache_key, cache_file, signature, render_size=None, dpr=1.0):
        super().__init__()
        self.session = session
        self.request_id = session.request_id
        self.index = index
        self.path = path
        self.cache_key = cache_key
        self.cache_file = cache_file
        self.signature = signature
        self.render_size = render_size or THUMBNAIL_RENDER_SIZE
        self.dpr = max(1.0, float(dpr or 1.0))
        self.signals = ThumbnailTaskSignals()
        self.setAutoDelete(True)

    def run(self):
        try:
            if self.session.cancelled:
                return

            image = QImage()
            source = "generated"
            if self.cache_file and os.path.exists(self.cache_file):
                cached = QImage(self.cache_file)
                if not cached.isNull():
                    image = cached
                    source = "disk"

            if image.isNull():
                with Image.open(self.path) as img:
                    img.thumbnail(self.render_size, Image.Resampling.LANCZOS)
                    image = pil2qimage(img)
                if not image.isNull() and self.cache_file and not self.session.cancelled:
                    tmp_path = None
                    try:
                        os.makedirs(os.path.dirname(self.cache_file), exist_ok=True)
                        tmp_path = f"{self.cache_file}.{os.getpid()}.{id(self)}.tmp"
                        image.save(tmp_path, "PNG")
                        os.replace(tmp_path, self.cache_file)
                    except Exception:
                        if tmp_path:
                            try:
                                os.remove(tmp_path)
                            except Exception:
                                pass
                        pass

            if self.session.cancelled or image.isNull():
                return

            self.signals.result.emit({
                "request_id": self.request_id,
                "index": self.index,
                "path": self.path,
                "image": image,
                "cache_key": self.cache_key,
                "cache_file": self.cache_file,
                "signature": self.signature,
                "source": source,
                "dpr": self.dpr,
            })
        except Exception:
            pass
        finally:
            self.signals.finished.emit(self.request_id)
