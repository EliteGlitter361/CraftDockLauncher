import unittest
from unittest.mock import Mock
from PySide6.QtCore import QCoreApplication,QEvent
from PySide6.QtWidgets import QApplication, QPushButton
from lantern.resource_controls import CompactPager,TaskLoadingView,ResourceDetails
from lantern.download_views import ResourceBrowser,CATEGORIES
from test_category_browsers import Controller

class ResourceControlTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.app=QApplication.instance() or QApplication([])
    def dispose(self,*widgets):
        for widget in widgets:widget.close();widget.deleteLater()
        QCoreApplication.sendPostedEvents(None,QEvent.DeferredDelete)
    def test_compact_pager_boundaries_and_actions(self):
        pager=CompactPager();events=[]
        pager.firstRequested.connect(lambda:events.append('first'));pager.previousRequested.connect(lambda:events.append('previous'));pager.nextRequested.connect(lambda:events.append('next'))
        pager.set_page(0,True);self.assertFalse(pager.previous.isEnabled());self.assertFalse(pager.first.isEnabled());pager.next.click()
        pager.set_page(2,False);self.assertEqual(pager.number.text(),'3');self.assertFalse(pager.next.isEnabled());pager.previous.click();pager.first.click()
        self.assertEqual(events,['next','previous','first']);pager.set_busy();self.assertFalse(pager.previous.isEnabled());self.dispose(pager)
    def test_loading_percentage_comes_from_reported_units(self):
        view=TaskLoadingView();view.start('检索');view.update_progress(3,12,'读取关联模组')
        self.assertEqual(view.percentage.text(),'25%');self.assertEqual(view.status.text(),'正在读取资源...');self.assertFalse(hasattr(view,'caption'));self.assertFalse(hasattr(view,'cancel_button'))
        view.update_progress(0,0);self.assertEqual(view.percentage.text(),'0%');self.assertEqual(view.status.text(),'正在读取资源...');self.dispose(view)
    def test_named_download_keeps_title_when_stage_changes(self):
        view=TaskLoadingView(backdrop=True)
        view.start(title='Mod 下载：sodium-1.0')
        view.update_progress(2, 4, '下载文件')
        self.assertEqual(view.status.text(), 'Mod 下载：sodium-1.0')
        self.assertEqual(view.phase.text(), '下载文件')
        self.assertEqual(view.percentage.text(), '50%')
        self.dispose(view)

    def test_browser_has_list_and_pager_without_old_footer(self):
        page=ResourceBrowser(Controller(),*CATEGORIES[0]);page.resize(760,600);page.show();page.search_resources();self.app.processEvents()
        self.assertFalse(page.task_status.isVisible());self.assertFalse(page.website_button.isVisible());self.assertFalse(page.install_button.isVisible())
        self.assertFalse(hasattr(page,'mcmod_choices'));self.assertFalse(hasattr(page,'mcmod_enabled'));self.assertTrue(page.pager.isVisible())
        self.assertAlmostEqual(page.pager.geometry().center().x(),page.rect().center().x(),delta=1);self.assertEqual(page.pager.number.text(),'1');page.next.click();self.assertEqual(page.pager.number.text(),'2');page.pager.first.click();self.assertEqual(page.pager.number.text(),'1');self.dispose(page)
    def test_details_retains_install_and_project_actions(self):
        page=ResourceBrowser(Controller(),*CATEGORIES[0]);page.search_resources();page.install_resource=Mock();page.open_resource=Mock()
        dialog=ResourceDetails(page,page.resource_list.item(0));dialog.yesButton.click();page.install_resource.assert_called_once()
        button=next(b for b in dialog.findChildren(QPushButton) if b.text()=='项目网页');button.click();page.open_resource.assert_called_once();self.dispose(dialog,page)
