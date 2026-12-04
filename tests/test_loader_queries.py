import unittest
from types import SimpleNamespace,MethodType
from unittest.mock import Mock
from PySide6.QtCore import Qt,QObject,Signal,QCoreApplication,QEvent
from PySide6.QtWidgets import QApplication,QWidget,QLineEdit,QListWidgetItem
from PySide6.QtTest import QTest
from lantern.fluent import CompatibleComboBox
from qfluentwidgets import ListWidget,ComboBox
from lantern.reference_pages import InstallVersionDialog
from lantern.ui import Launcher

class Controller(SimpleNamespace):pass

class Worker(QObject):
    finished=Signal(int,object)

class LoaderQueryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.app=QApplication.instance() or QApplication([])
    def setUp(self):
        self.host=QWidget();self.host.resize(850,650)
        self.c=Controller(worker=None,loader=CompatibleComboBox(),loader_version=CompatibleComboBox(),download_list=ListWidget(),install_selected=Mock(),show_error=Mock())
        for label,key in [('原版','vanilla'),('Fabric','fabric'),('Forge','forge')]:self.c.loader.addItem(label,key)
        for name in ['1.20.1','1.21.1']:
            item=QListWidgetItem(name);item.setData(Qt.UserRole,name);self.c.download_list.addItem(item)
        self.c.download_list.setCurrentRow(0)
        self.c.clear_loader_versions=MethodType(Launcher.clear_loader_versions,self.c);self.c.fetch_loaders=MethodType(Launcher.fetch_loaders,self.c)
        self.c.loader.currentIndexChanged.connect(self.c.clear_loader_versions);self.c.download_list.currentItemChanged.connect(self.c.clear_loader_versions)
        self.c.clear_loader_versions();self.calls=[]
        def run(payload,callback,title):
            worker=Worker();self.c.worker=worker;self.calls.append((payload,callback,worker))
        self.c.run_task=run
        self.dialog=InstallVersionDialog(self.c,self.host);self.host.show();self.dialog.show();QTest.qWait(170)
    def tearDown(self):
        self.dialog.hide();self.dialog.deleteLater();self.host.close();self.host.deleteLater()
        for widget in [self.c.loader,self.c.loader_version,self.c.download_list]:widget.deleteLater()
        QCoreApplication.sendPostedEvents(None,QEvent.DeferredDelete)
    def complete(self,versions=None):
        _,callback,worker=self.calls[-1];self.c.worker=None
        if versions is not None:callback(versions)
        worker.finished.emit(0 if versions is not None else 1,None)
    def test_automatically_queries_on_change_and_uses_choice_only_controls(self):
        self.assertFalse(self.calls);self.assertTrue(self.dialog.yesButton.isEnabled())
        self.c.loader.setCurrentIndex(1);QTest.qWait(180)
        self.assertEqual(self.calls[-1][0],dict(task='loaders',version='1.20.1',loader='fabric'));self.assertFalse(self.dialog.yesButton.isEnabled())
        self.complete(['0.16.14','0.16.13']);self.assertTrue(self.dialog.yesButton.isEnabled());self.assertEqual(self.c.loader_version.count(),3)
        for combo in [self.c.loader,self.c.loader_version]:
            self.assertIsInstance(combo,ComboBox);self.assertFalse(combo.findChildren(QLineEdit))
            text=combo.currentText();QTest.keyClicks(combo,'INVALID');self.assertEqual(combo.currentText(),text)
        self.c.loader.setCurrentIndex(0);QTest.qWait(170)
        self.assertTrue(self.dialog.yesButton.isEnabled());self.assertFalse(self.c.loader_version.isEnabled());self.assertEqual(len(self.calls),1)
    def test_stale_response_is_discarded_and_latest_selection_is_queried(self):
        self.c.loader.setCurrentIndex(1);QTest.qWait(180)
        self.c.download_list.setCurrentRow(1);self.complete(['old-fabric-version']);QTest.qWait(280)
        self.assertEqual(self.c.loader_version.count(),1);self.assertEqual(self.calls[-1][0]['version'],'1.21.1');self.assertEqual(len(self.calls),2)
        self.complete(['new-fabric-version']);self.assertEqual(self.c.loader_version.itemText(1),'new-fabric-version');self.assertTrue(self.dialog.yesButton.isEnabled())
    def test_failure_does_not_retry_in_loop_and_refresh_recovers(self):
        self.c.loader.setCurrentIndex(2);QTest.qWait(180);self.complete();QTest.qWait(300)
        self.assertEqual(len(self.calls),1);self.assertFalse(self.dialog.yesButton.isEnabled());self.assertIn('刷新',self.dialog.loader_status.text())
        self.dialog.query_button.click();self.assertEqual(len(self.calls),2);self.complete(['47.4.0']);self.assertTrue(self.dialog.yesButton.isEnabled())
    def test_empty_compatible_list_prevents_installing_wrong_loader(self):
        self.c.loader.setCurrentIndex(2);QTest.qWait(180);self.complete([])
        self.assertFalse(self.dialog.yesButton.isEnabled());self.assertIn('没有兼容',self.dialog.loader_status.text())
