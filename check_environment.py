"""Check the supported source environment before opening the launcher."""
import argparse
import importlib.metadata as metadata
import sys
import sysconfig
import traceback


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--gui', action='store_true')
    args = parser.parse_args()
    try:
        if sys.version_info[:2] != (3, 13) or sys.maxsize <= 2**32:
            raise RuntimeError('Use standard CPython 3.13 x64 for this source environment.')
        if sysconfig.get_config_var('Py_GIL_DISABLED'):
            raise RuntimeError('Use the standard GIL build, not Python 3.13t.')
        for package in ('PyQt-Fluent-Widgets', 'PyQt6-Fluent-Widgets'):
            try:
                metadata.version(package)
            except metadata.PackageNotFoundError:
                continue
            raise RuntimeError('Conflicting Qt binding package: ' + package)
        from lantern.qt_image_backend import install_qt_image_backend
        install_qt_image_backend()
        import PySide6
        import qfluentwidgets
        from qfluentwidgets import FluentWindow
        from PySide6.QtCore import QTimer
        from PySide6.QtWidgets import QApplication
        if not issubclass(FluentWindow, __import__('PySide6.QtWidgets', fromlist=['QWidget']).QWidget):
            raise RuntimeError('qfluentwidgets must use the PySide6 binding.')
        print('Python:', sys.version.split()[0], '\nInterpreter:', sys.executable)
        print('PySide6:', PySide6.__version__, 'QFluentWidgets:', metadata.version('PySide6-Fluent-Widgets'))
        if args.gui:
            app = QApplication.instance() or QApplication([])
            window = FluentWindow()
            window.show()
            QTimer.singleShot(500, app.quit)
            app.exec()
        print('Environment check passed.')
        return 0
    except Exception:
        traceback.print_exc()
        print('Environment check failed. Run setup.bat, then start.bat. Use .venv-py313/Scripts/python.exe in your IDE.', file=sys.stderr)
        return 1


if __name__ == '__main__':
    sys.exit(main())
