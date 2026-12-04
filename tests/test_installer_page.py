import unittest,tempfile,os,sys,subprocess,functools
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock
from PySide6.QtCore import QObject,Signal,QCoreApplication,QEvent
from PySide6.QtWidgets import QApplication
from PySide6.QtTest import QTest
from lantern.installer_page import VersionInstallPage

# Keep independent native Qt fixtures in separate processes. The application
# itself retains and reuses one installation page for its entire lifetime.
def isolated(fn):
    @functools.wraps(fn)
    def run(self):
        if os.environ.get('BLOCKVOYAGER_INSTALL_TEST')=='1':return fn(self)
        result=subprocess.run([sys.executable,'-X','faulthandler','-m','unittest','discover','-s','tests','-p','test_installer_page.py','-k',fn.__name__,'-v'],cwd=Path(__file__).resolve().parents[1],env={**os.environ,'BLOCKVOYAGER_INSTALL_TEST':'1'},capture_output=True,text=True,encoding='utf-8',errors='replace',timeout=25)
        self.assertEqual(result.returncode,0,result.stdout+result.stderr)
    return run

class Worker(QObject):
    finished=Signal(int,object)
    errorOccurred=Signal(object)

class InstallerPageTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if os.environ.get('BLOCKVOYAGER_INSTALL_TEST')=='1':cls.app=QApplication.instance() or QApplication([])
    def setUp(self):
        if os.environ.get('BLOCKVOYAGER_INSTALL_TEST')!='1':return
        self.temp=tempfile.TemporaryDirectory();self.calls=[]
        self.controller=SimpleNamespace(worker=None,cfg=SimpleNamespace(root=Path(self.temp.name),data={'java':''}),installed=Mock())
        def run(payload,callback,title):
            worker=Worker(self.page);self.controller.worker=worker;self.calls.append((payload,callback,worker))
        self.controller.run_task=run;self.back=Mock();self.page=VersionInstallPage(self.controller,self.back)
        self.page.resize(900,700);self.page.show();self.page.show_for({'id':'1.20.1'});self.page.query_timer.stop()
    def tearDown(self):
        if os.environ.get('BLOCKVOYAGER_INSTALL_TEST')!='1':return
        self.page._querying=False;self.page.query_timer.stop();self.page.install_timer.stop()
        if self.controller.worker is not None:self.finish({'version':'test-result'} if self.calls[-1][0]['task'] in {'install','optifine_install'} else [])
        for _,_,worker in self.calls:
            worker.finished.disconnect();worker.errorOccurred.disconnect()
        self.calls.clear();self.controller.run_task=None;self.page.controller=None
        self.page.close();self.page.deleteLater();QCoreApplication.sendPostedEvents(None,QEvent.DeferredDelete);self.temp.cleanup()
    def finish(self,result):
        payload,callback,worker=self.calls[-1];self.controller.worker=None
        callback(result);worker.finished.emit(0,None);self.page.query_timer.stop()
    @isolated
    def test_sections_query_compatibility_and_prioritize_clicked_loader(self):
        self.page.request('fabric');self.page.query_timer.stop();self.page.pump()
        self.assertEqual(self.calls[-1][0],dict(task='loaders',version='1.20.1',loader='fabric'))
        self.finish(['0.16.14','0.16.13']);section=self.page.sections['fabric']
        self.assertEqual(section.status.text(),'可以添加');self.assertEqual(section.listing.count(),3)
        section.setExpand(True);QTest.qWait(220);self.assertTrue(section.listing.isVisible())
        self.page.pump();self.assertEqual(self.calls[-1][0]['loader'],'forge');self.finish([])
        self.assertEqual(self.page.sections['forge'].status.text(),'无')
        self.assertTrue(self.page.version_name.isReadOnly());self.assertEqual(self.page.version_name.text(),'1.20.1')
        self.page.back_button.click();self.back.assert_called_once()
    @isolated
    def test_old_game_response_is_cached_without_replacing_new_page(self):
        self.page.request('fabric');self.page.query_timer.stop();self.page.pump()
        self.page.show_for({'id':'1.21.1'});self.page.query_timer.stop();self.finish(['old-version'])
        self.assertEqual(self.page.sections['fabric'].entries,[]);self.assertEqual(self.page.version_name.text(),'1.21.1')
        self.page.request('fabric');self.page.query_timer.stop();self.page.pump()
        self.assertEqual(self.calls[-1][0]['version'],'1.21.1');self.finish(['new-version'])
        self.assertEqual(self.page.sections['fabric'].entries,['new-version'])
    @isolated
    def test_choices_are_exclusive_and_submit_actual_install_payload(self):
        self.page.sections['fabric'].result(['f1']);self.page.sections['forge'].result(['g1'])
        self.page.choose('fabric','f1');self.page.choose('forge','g1')
        self.assertEqual(self.page.selection,('forge','g1'));self.assertEqual(self.page.sections['fabric'].status.text(),'可以添加')
        self.page.start_button.click();self.page.start_button.click()
        self.assertFalse(self.page.back_button.isEnabled());self.page.show_for({'id':'wrong-version'});self.assertEqual(self.page.entry['id'],'1.20.1')
        payload=self.calls[-1][0];self.assertEqual(len(self.calls),1);self.assertEqual(payload['loader'],'forge');self.assertEqual(payload['loader_version'],'g1')
        self.assertEqual(payload['version'],'1.20.1');self.finish({'version':'forge-result'})
        self.back.assert_called_once();self.controller.installed.assert_called_once_with({'version':'forge-result'})
    @isolated
    def test_optifine_uses_real_install_operation_and_waits_for_metadata(self):
        self.page.pump();self.assertIsNotNone(self.controller.worker)
        entry=dict(mcversion='1.20.1',type='HD_U',patch='I6');self.page.sections['optifine'].result([entry]);self.page.choose('optifine',entry)
        self.page.start_install();self.assertEqual(len(self.calls),1)
        self.finish([]);QTest.qWait(230)
        self.assertEqual(self.calls[-1][0]['task'],'optifine_install');self.assertEqual(self.calls[-1][0]['item'],entry)
    @isolated
    def test_query_error_can_retry_and_invalid_choices_are_ignored(self):
        self.page.pump();_,_,worker=self.calls[-1];self.controller.worker=None;worker.finished.emit(1,None);self.page.query_timer.stop()
        section=self.page.sections['forge'];self.assertEqual(section.state,'error')
        section.retry.click();self.page.query_timer.stop();self.page.pump();self.assertEqual(self.calls[-1][0]['loader'],'forge')
        self.page.choose('forge','invented-version');self.assertIsNone(self.page.selection)

    @isolated
    def test_catalog_opens_in_place_and_reuses_page_when_returning(self):
        import gc
        from lantern.core import Settings
        from lantern.fluent import FluentLauncher
        window=FluentLauncher(Settings(self.temp.name));window.version_catalog.auto_fetch=False
        from lantern.page_transitions import apply_animation_mode
        apply_animation_mode('none')
        entries=[dict(id='1.20.1',type='release',releaseTime='2023-06-12'),dict(id='1.21.1',type='release',releaseTime='2024-08-08')]
        window.controller.manifest_loaded(entries);window.controller.run_task=lambda payload,callback,title:callback([])
        window.show();window.navigate(2);QTest.qWait(100)
        try:
            page=None
            for i in range(8):
                window.version_catalog.select(entries[i%2]);current=window.version_catalog.installation_page
                self.assertIsNone(window.version_catalog.install_dialog)
                if page is None:page=current
                self.assertIs(current,page);self.assertTrue(current.isVisible());self.assertFalse(window.version_catalog.catalog_body.isVisible())
                self.assertEqual(window.stackedWidget.currentIndex(),2);self.assertIs(window.stackedWidget.widget(window.download_tasks_index),window.download_tasks_page)
                current.query_timer.stop();current.sections['fabric'].result(['f1']);current.choose('fabric','f1')
                current.back_button.click();QTest.qWait(10)
                self.assertTrue(window.version_catalog.catalog_body.isVisible());self.assertFalse(current.isVisible());gc.collect()
        finally:
            window.close();window.deleteLater();QCoreApplication.sendPostedEvents(None,QEvent.DeferredDelete)
