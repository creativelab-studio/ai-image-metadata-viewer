import ctypes
import os
import sys
import traceback

from PyQt6.QtCore import QTimer, qInstallMessageHandler, QtMsgType
from PyQt6.QtGui import QIcon
from PyQt6.QtWidgets import QApplication, QMessageBox

from app.ui.main_window import MainWindow
from app.utils.image_utils import register_extra_image_formats


def exception_hook(exctype, value, tb):
    err_msg = "".join(traceback.format_exception(exctype, value, tb))
    print(err_msg)
    msg = QMessageBox()
    msg.setIcon(QMessageBox.Icon.Critical)
    msg.setWindowTitle("Error")
    msg.setText("An unexpected error occurred.")
    msg.setDetailedText(err_msg)
    msg.exec()


def qt_message_handler(mode, context, message):
    if "QFont::setPointSize: Point size <= 0 (-1)" in message:
        return
    if mode != QtMsgType.QtDebugMsg:
        print(message)


def resource_path(relative_path: str) -> str:
    if hasattr(sys, "_MEIPASS"):
        return os.path.join(sys._MEIPASS, relative_path)
    base_dir = os.path.dirname(os.path.abspath(__file__))
    return os.path.join(base_dir, relative_path)


def main():
    sys.excepthook = exception_hook
    qInstallMessageHandler(qt_message_handler)
    register_extra_image_formats()

    if sys.platform.startswith("win"):
        try:
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("AI_ImageViewer.main")
        except Exception:
            pass

    app = QApplication(sys.argv)
    font = app.font()
    font.setFamily("Segoe UI")
    app.setFont(font)

    icon_path = resource_path("app.ico")
    if os.path.exists(icon_path):
        app_icon = QIcon(icon_path)
        app.setWindowIcon(app_icon)
    else:
        app_icon = QIcon()

    win = MainWindow()
    if not app_icon.isNull():
        win.setWindowIcon(app_icon)
    startup_paths = [arg for arg in sys.argv[1:] if arg and not arg.startswith("-")]
    win.show()
    QTimer.singleShot(0, lambda: win.apply_initial_window_geometry(force=True))
    QTimer.singleShot(0, win.center_on_available_screen)
    if startup_paths:
        QTimer.singleShot(0, lambda paths=startup_paths: win.open_startup_paths(paths))
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
