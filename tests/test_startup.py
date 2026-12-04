import tempfile
import unittest
from PySide6.QtCore import QObject,QEvent,QCoreApplication,Qt,QSize
from PySide6.QtWidgets import QApplication,QWidget
from PySide6.QtGui import QCursor,QImage,QIcon
from PySide6.QtTest import QTest
from lantern.resource_names import resource_name
from lantern.startup import StartupSequence
from lantern.fluent import FluentLauncher
from lantern.core import Settings

class ShowProbe(QObject):
    def __init__(self):super().__init__();self.windows=[]
    def eventFilter(self,obj,event):
        if event.type()==QEvent.Show and isinstance(obj,QWidget) and obj.isWindow():self.windows.append(obj)
        return False

class StartupTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.app=QApplication.instance() or QApplication([])
    def test_names_with_missing_languages_and_duplicates(self):
        for hit,expected in [({'zh_title':'钠','title':'Sodium'},'钠  |  Sodium'),({'title':'Sodium'},'Sodium'),({'zh_title':'钠'},'钠'),({'title':'钠'},'钠'),({'zh_title':'钠','title':'钠'},'钠'),({'zh_title':'钠','title':'另一个中文名'},'钠'),({'zh_title':'钠','en_title':'Sodium','title':'钠'},'钠  |  Sodium')]:
            with self.subTest(hit=hit):self.assertEqual(resource_name(hit),expected)
    def test_launcher_construction_never_shows_toplevel_controls(self):
        probe=ShowProbe();self.app.installEventFilter(probe)
        try:
            with tempfile.TemporaryDirectory() as temporary:
                window=FluentLauncher(Settings(temporary));window.version_catalog.auto_fetch=False
                self.assertEqual([(type(w).__name__,w.objectName()) for w in probe.windows],[])
                window.close();window.deleteLater();QCoreApplication.sendPostedEvents(None,QEvent.DeferredDelete)
        finally:self.app.removeEventFilter(probe)
    def test_fade_in_then_fade_out_then_main_window(self):
        built=[];finished=[];probe=ShowProbe();self.app.installEventFilter(probe)
        def factory():
            self.assertGreaterEqual(sequence.splash.opacity,.99)
            w=QWidget();built.append(w);return w
        sequence=StartupSequence(self.app,factory,duration=200);sequence.finished.connect(lambda:finished.append(True))
        previous=self.app.quitOnLastWindowClosed()
        self.app.setOverrideCursor(QCursor(Qt.BusyCursor))
        try:
            self.assertFalse(sequence.splash.image.isNull());sequence.start()
            self.assertTrue(sequence.splash.isVisible());self.assertFalse(built)
            self.assertEqual(self.app.overrideCursor().shape(),Qt.ArrowCursor)
            self.assertEqual(sequence.splash.cursor().shape(),Qt.ArrowCursor)
            sequence.animation.setCurrentTime(100)
            self.assertGreater(sequence.splash.opacity,0);self.assertLess(sequence.splash.opacity,1)
            sequence.animation.setCurrentTime(200);QTest.qWait(10)
            self.assertTrue(built);self.assertFalse(built[0].isVisible())
            sequence.animation.setCurrentTime(100)
            self.assertGreater(sequence.splash.opacity,0);self.assertLess(sequence.splash.opacity,1)
            sequence.animation.setCurrentTime(200)
            self.assertTrue(finished);self.assertTrue(built[0].isVisible())
            self.assertEqual(probe.windows,[sequence.splash,built[0]])
            self.assertEqual(self.app.quitOnLastWindowClosed(),previous)
            self.assertEqual(self.app.overrideCursor().shape(),Qt.BusyCursor)
        finally:
            sequence.restore_cursor();self.app.restoreOverrideCursor()
            self.app.removeEventFilter(probe)
            for widget in built:widget.close();widget.deleteLater()
            sequence.deleteLater();QCoreApplication.sendPostedEvents(None,QEvent.DeferredDelete)

    def test_real_splash_preserves_default_size_avatar_icon_and_resizing(self):
        from pathlib import Path
        from lantern.game_art import launcher_icon,ROOT
        from lantern.core import offline_account
        with tempfile.TemporaryDirectory() as temporary:
            cfg=Settings(temporary);account=offline_account('Voyager')
            cfg.data['accounts']=[account];cfg.data['active']=account['id']
            def factory():
                window=FluentLauncher(cfg);window.version_catalog.auto_fetch=False;return window
            sequence=StartupSequence(self.app,factory,duration=80);done=[]
            sequence.finished.connect(lambda:done.append(True));sequence.start()
            try:
                sequence.animation.setCurrentTime(80);QTest.qWait(10)
                window=sequence.window
                # Allow Windows' hidden native-window notifications to arrive.
                QTest.qWait(150);sequence.animation.setCurrentTime(80)
                self.assertTrue(done);self.assertEqual(window.size(),QSize(1000,650))
                self.assertTrue(window.controller.home_avatar.isVisible())
                self.assertEqual(window.controller.home_avatar.text(),'Voyager')
                self.assertEqual(window.controller.home_avatar.width(),80)
                expected=launcher_icon().pixmap(32,32).toImage()
                self.assertEqual(window.windowIcon().pixmap(32,32).toImage(),expected)
                self.assertEqual(window.titleBar.iconLabel.pixmap().toImage(),window.windowIcon().pixmap(window.titleBar.iconLabel.size(),window.titleBar.devicePixelRatioF()).toImage())
                self.assertFalse(window.titleBar.titleLabel.pixmap().isNull())
                self.assertEqual(window.titleBar.titleLabel.accessibleName(),'CraftDock')
                ico=QIcon(str(ROOT.parent/'app.ico'));self.assertFalse(ico.isNull())
                self.assertGreaterEqual(len(ico.availableSizes()),7)
                for width,height in [(760,500),(1280,800),(1000,650)]:
                    window.resize(width,height);QTest.qWait(25)
                    self.assertEqual(window.size(),QSize(width,height));self.assertTrue(window.controller.home_avatar.isVisible())
                    self.assertLessEqual(window.titleBar.pivot.geometry().right(),window.titleBar.minBtn.geometry().left())
                window.hide();window.show();QTest.qWait(30)
                self.assertEqual(window.size(),QSize(1000,650))
            finally:
                sequence.restore_cursor()
                if sequence.window:sequence.window.close();sequence.window.deleteLater()
                sequence.deleteLater();QCoreApplication.sendPostedEvents(None,QEvent.DeferredDelete)
