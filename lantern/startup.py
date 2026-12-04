"""One CraftDock splash, followed by one fully initialized main window."""
import sys
from PySide6.QtCore import Qt,QObject,Property,QPropertyAnimation,QEasingCurve,QTimer,Signal,QRectF
from PySide6.QtGui import QPainter,QPixmap,QCursor
from PySide6.QtWidgets import QWidget,QApplication
from .game_art import BRAND_DIR,launcher_icon


class CraftDockSplash(QWidget):
    def __init__(self):
        super().__init__(None,Qt.Tool|Qt.FramelessWindowHint|Qt.WindowStaysOnTopHint)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setCursor(Qt.ArrowCursor);self.setWindowIcon(launcher_icon())
        self.setObjectName('craftDockStartupSplash');self.setWindowTitle('CraftDock')
        self.setFixedSize(220,220);self._opacity=0.0
        self.image=QPixmap(str(BRAND_DIR/'app.png'))
        self.wordmark = QPixmap(str(BRAND_DIR / 'wordmark.png'))
        screen=self.screen().availableGeometry();self.move(screen.center()-self.rect().center())
    def get_opacity(self):return self._opacity
    def set_opacity(self,value):self._opacity=float(value);self.update()
    opacity=Property(float,get_opacity,set_opacity)
    def paintEvent(self,event):
        painter=QPainter(self);painter.setOpacity(self._opacity)
        painter.setRenderHint(QPainter.SmoothPixmapTransform)
        size=self.image.size().scaled(144,144,Qt.KeepAspectRatio)
        rect=QRectF((self.width()-size.width())/2,18,size.width(),size.height())
        painter.drawPixmap(rect,self.image,QRectF(self.image.rect()))
        mark_size = self.wordmark.size().scaled(192, 40, Qt.KeepAspectRatio)
        mark_rect = QRectF((self.width() - mark_size.width()) / 2, 171,
                           mark_size.width(), mark_size.height())
        painter.drawPixmap(mark_rect, self.wordmark, QRectF(self.wordmark.rect()))


class StartupSequence(QObject):
    finished=Signal()
    def __init__(self,app,factory,duration=600):
        super().__init__(app);self.app=app;self.factory=factory;self.duration=duration
        self.splash=CraftDockSplash();self.window=None;self.previous_quit=app.quitOnLastWindowClosed();self._cursor_owned=False
        self.animation=QPropertyAnimation(self.splash,b'opacity',self)
        self.animation.setEasingCurve(QEasingCurve.InOutCubic);self._callback=None
    def start(self):
        self.app.setQuitOnLastWindowClosed(False)
        self.app.setOverrideCursor(QCursor(Qt.ArrowCursor));self._cursor_owned=True
        self.splash.show();self.animate(0.0,1.0,self.prepare)
    def animate(self,start,end,callback):
        if self._callback is not None:self.animation.finished.disconnect(self._callback)
        self._callback=callback
        self.animation.setDuration(self.duration);self.animation.setStartValue(start);self.animation.setEndValue(end)
        self.animation.finished.connect(callback);self.animation.start()
    def prepare(self):
        # Build on the GUI thread after fade-in; never pump events inside constructors.
        QTimer.singleShot(0,self.build)
    def build(self):
        try:
            self.window=self.factory()
            self.window.ensurePolished()
        except Exception:
            self.restore_cursor();self.splash.close();self.app.setQuitOnLastWindowClosed(self.previous_quit)
            sys.excepthook(*sys.exc_info());self.app.exit(1);return
        self.animate(1.0,0.0,self.reveal)
    def restore_cursor(self):
        if self._cursor_owned:self.app.restoreOverrideCursor();self._cursor_owned=False
    def reveal(self):
        if hasattr(self.window,'prepare_initial_geometry'):self.window.prepare_initial_geometry()
        self.splash.hide();self.window.show();self.window.raise_();self.window.activateWindow()
        self.restore_cursor();self.app.setQuitOnLastWindowClosed(self.previous_quit)
        self.splash.deleteLater();self.finished.emit()
