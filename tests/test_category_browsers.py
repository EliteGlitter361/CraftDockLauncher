import tempfile
import unittest
from types import SimpleNamespace
from PySide6.QtCore import Qt,QCoreApplication,QEvent
from PySide6.QtWidgets import QApplication
from lantern.download_views import CATEGORIES,ResourceBrowser


class Controller:
    worker=None
    def __init__(self):
        self.resource_game=SimpleNamespace(text=lambda:'1.20.1')
        self.resource_loader=SimpleNamespace(currentText=lambda:'fabric')
        self.calls=[]
    def run_task(self,payload,callback,title):
        self.calls.append(dict(payload))
        kind=payload['kind']
        callback({'hits':[{'title':kind+' result','description':'Category-specific project','downloads':1234,'platform':'modrinth' if payload['platform']=='all' else payload['platform'],'project_id':kind+'-project','project_type':kind,'slug':kind}], 'total_hits':65})
    def import_pack(self):pass
    def show_error(self,message):raise AssertionError(message)


class CategoryBrowserTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.app=QApplication.instance() or QApplication([])

    def test_all_categories_keep_independent_filters_results_and_pages(self):
        controller=Controller()
        pages={kind:ResourceBrowser(controller,kind,title,desc) for kind,title,desc in CATEGORIES}
        for kind,page in pages.items():
            page.resource_query.setText(kind+' query')
            page.search_resources()
            hit=page.resource_list.item(0).data(Qt.UserRole)
            self.assertEqual(hit['_filters']['kind'],kind)
            self.assertEqual(hit['_filters']['platform'],'modrinth')
            self.assertEqual(hit['_filters']['query'],kind+' query')
            self.assertEqual(controller.calls[-1]['kind'],kind)
            self.assertEqual(page.resource_list.count(),1)
            self.assertTrue(page.next.isEnabled())
        pages['mod'].search_resources(1)
        self.assertEqual(controller.calls[-1]['offset'],30)
        self.assertEqual(pages['mod'].resource_page,1)
        self.assertEqual(pages['shader'].resource_page,0)
        self.assertEqual(pages['shader'].resource_query.text(),'shader query')
        self.assertEqual(pages['modpack'].resource_list.item(0).data(Qt.UserRole)['project_id'],'modpack-project')
        for page in pages.values():page.close();page.deleteLater()
        QCoreApplication.sendPostedEvents(None,QEvent.DeferredDelete)

    def test_reset_invalidates_an_older_search_callback(self):
        controller=Controller();pending=[]
        controller.run_task=lambda payload,callback,title:pending.append(callback)
        page=ResourceBrowser(controller,*CATEGORIES[0]);page.resource_query.setText('old query');page.search_resources();page.reset_filters()
        pending[0]({'hits':[{'title':'stale','platform':'modrinth'}],'total_hits':1})
        self.assertEqual(page.resource_list.count(),0)
        self.assertEqual(page.resource_query.text(),'')
        self.assertFalse(page.searching)
        page.deleteLater();QCoreApplication.sendPostedEvents(None,QEvent.DeferredDelete)

    def test_result_cards_render_without_external_images(self):
        controller=Controller()
        for kind,title,desc in CATEGORIES:
            page=ResourceBrowser(controller,kind,title,desc)
            page.resize(680,570);page.search_resources();page.show();self.app.processEvents()
            page.resource_list.setCurrentRow(0)
            page.resource_list._setHoverRow(0)
            page.resource_list._setPressedRow(0)
            page.resource_list.clearSelection()
            page.resource_list.setCurrentRow(0)
            self.app.processEvents()
            self.assertFalse(page.resource_list.grab().isNull())
            self.assertFalse(page.empty.isVisible())
            page.close();page.deleteLater()
            QCoreApplication.sendPostedEvents(None,QEvent.DeferredDelete)

    def test_refreshing_manifest_preserves_selected_game_and_loader(self):
        page=ResourceBrowser(Controller(),*CATEGORIES[0])
        page.resource_game.setText('1.20.1');page.resource_loader.setCurrentIndex(page.resource_loader.findData('fabric'))
        page.version_choices([dict(id='1.21.1',type='release'),dict(id='1.20.1',type='release')])
        self.assertEqual(page.resource_game.text(),'1.20.1');self.assertEqual(page.resource_loader.currentData(),'fabric')
        page.deleteLater();QCoreApplication.sendPostedEvents(None,QEvent.DeferredDelete)
