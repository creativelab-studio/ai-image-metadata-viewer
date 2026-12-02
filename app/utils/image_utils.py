from PyQt6.QtGui import QImage, QPixmap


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
