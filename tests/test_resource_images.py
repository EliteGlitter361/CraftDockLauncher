import tempfile,time,threading,unittest
from pathlib import Path
from unittest.mock import patch
from http.server import ThreadingHTTPServer,BaseHTTPRequestHandler
from PySide6.QtCore import Qt,QCoreApplication,QEvent,qInstallMessageHandler
from PySide6.QtWidgets import QApplication,QStyleOptionViewItem
from PySide6.QtGui import QImage,QPainter,QColor
from PySide6.QtTest import QTest
from lantern.resource_images import ResourceImageCache
from lantern.download_views import ResourceBrowser,CATEGORIES,one_line
from lantern import resources
from test_category_browsers import Controller


class ResourceImageTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.app=QApplication.instance() or QApplication([])

    def test_async_cover_deduplicates_and_uses_disk_cache(self):
        payload=(Path(__file__).resolve().parents[1]/'lantern/data/wiki/grass-block.png').read_bytes()
        calls=[]
        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):
                calls.append(self.path);self.send_response(200);self.end_headers();self.wfile.write(payload)
            def log_message(self,*args):pass
        server=ThreadingHTTPServer(('127.0.0.1',0),Handler)
        thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
        try:
            with tempfile.TemporaryDirectory() as directory:
                url=f'http://127.0.0.1:{server.server_port}/cover.png'
                cache=ResourceImageCache(directory);cache.fetch(url);cache.fetch(url)
                deadline=time.monotonic()+4
                while cache.pixmap(url) is None and time.monotonic()<deadline:QTest.qWait(10)
                self.assertIsNotNone(cache.pixmap(url));self.assertEqual(calls,['/cover.png'])
                self.assertLessEqual(cache.pixmap(url).width(),128)
                self.assertTrue(cache.path_for(url).is_file())
                second=ResourceImageCache(directory);second.fetch(url)
                self.assertIsNotNone(second.pixmap(url));self.assertFalse(second.active)
                self.assertEqual(len(calls),1)
                cache.deleteLater();second.deleteLater();QCoreApplication.sendPostedEvents(None,QEvent.DeferredDelete)
        finally:server.shutdown();server.server_close();thread.join(timeout=2)

    def test_failed_primary_uses_alternative_cover(self):
        payload=(Path(__file__).resolve().parents[1]/'lantern/data/wiki/grass-block.png').read_bytes()
        calls=[]
        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):
                calls.append(self.path);self.send_response(404 if self.path=='/missing' else 200);self.end_headers()
                if self.path!='/missing':self.wfile.write(payload)
            def log_message(self,*args):pass
        server=ThreadingHTTPServer(('127.0.0.1',0),Handler)
        thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
        try:
            page=ResourceBrowser(Controller(),*CATEGORIES[0]);page.search_resources()
            base=f'http://127.0.0.1:{server.server_port}'
            item=page.resource_list.item(0);hit=item.data(Qt.UserRole);hit.update(icon_url=base+'/missing',icon_urls=[base+'/missing',base+'/valid']);item.setData(Qt.UserRole,hit)
            page._start_cover(hit);deadline=time.monotonic()+4
            while page.images.pixmap(base+'/valid') is None and time.monotonic()<deadline:QTest.qWait(10)
            self.assertIsNotNone(page.images.pixmap(base+'/valid'));self.assertEqual(calls,['/missing','/valid'])
            page.deleteLater();QCoreApplication.sendPostedEvents(None,QEvent.DeferredDelete)
        finally:server.shutdown();server.server_close();thread.join(timeout=2)

    def test_svg_library_logo_uses_qt_renderer(self):
        image=ResourceImageCache.decode(b'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24"><path fill="#12ab34" d="M0 0H24V24H0Z"/></svg>')
        self.assertIsNotNone(image);self.assertEqual(image.pixelColor(64,64),QColor('#12ab34'))
        self.assertEqual(image.width(),128)

    def test_invalid_and_oversized_images_are_rejected(self):
        self.assertIsNone(ResourceImageCache.decode(b'not an image'))
        self.assertIsNone(ResourceImageCache.decode(b'x'*(ResourceImageCache.MAX_BYTES+1)))
        cache=ResourceImageCache();cache.fetch('file:///C:/private.png');cache.fetch('http://example.com/icon.png')
        self.assertFalse(cache.active);self.assertFalse(cache.pending)
        cache.deleteLater();QCoreApplication.sendPostedEvents(None,QEvent.DeferredDelete)

    def test_search_states_are_mutually_exclusive(self):
        controller=Controller();callbacks=[];controller.run_task=lambda payload,callback,title:callbacks.append(callback)
        page=ResourceBrowser(controller,*CATEGORIES[0]);page.resize(760,600);page.show();self.app.processEvents()
        self.assertTrue(page.empty.isVisible());self.assertFalse(page.resource_list.isVisible())
        page.search_resources();self.app.processEvents()
        self.assertTrue(page.loading_overlay.isVisible());self.assertFalse(page.empty.isVisible());self.assertFalse(page.resource_list.isVisible())
        callbacks.pop()({'hits':[dict(title='First\nTitle',description='Description\nsecond line',platform='modrinth',downloads=10)],'total_hits':1});self.app.processEvents()
        self.assertTrue(page.resource_list.isVisible());self.assertFalse(page.loading_overlay.isVisible());self.assertFalse(page.empty.isVisible())
        page.search_resources();self.app.processEvents()
        self.assertFalse(page.resource_list.isVisible());self.assertFalse(page.empty.isVisible())
        callbacks.pop()({'hits':[],'total_hits':0});self.app.processEvents()
        self.assertTrue(page.empty.isVisible());self.assertFalse(page.resource_list.isVisible())
        page.deleteLater();QCoreApplication.sendPostedEvents(None,QEvent.DeferredDelete)

    def test_result_paint_is_clipped_to_its_row(self):
        page=ResourceBrowser(Controller(),*CATEGORIES[0]);page.search_resources()
        hit=page.resource_list.item(0).data(Qt.UserRole);hit.update(title='Long\nTitle '*100,description='Huge\nDescription '*100)
        page.resource_list.item(0).setData(Qt.UserRole,hit)
        image=QImage(300,180,QImage.Format_ARGB32);image.fill(QColor('magenta'))
        painter=QPainter(image);option=QStyleOptionViewItem();option.rect.setRect(30,30,200,84)
        page.resource_list.itemDelegate().paint(painter,option,page.resource_list.model().index(0,0));painter.end()
        self.assertEqual(image.pixelColor(31,115),QColor('magenta'))
        self.assertEqual(image.pixelColor(240,60),QColor('magenta'))
        self.assertEqual(one_line('a\nb\tc'),'a b c')
        page.deleteLater();QCoreApplication.sendPostedEvents(None,QEvent.DeferredDelete)

    def test_curseforge_cover_and_compatibility_metadata(self):
        data=dict(data=[dict(id=1,name='Project',slug='project',summary='Description',downloadCount=1,links={'websiteUrl':'https://example.com'},logo={'thumbnailUrl':'https://example.com/icon.png'},categories=[{'name':'Performance'}],latestFilesIndexes=[{'gameVersion':'1.20.1','modLoader':4}])],pagination={'totalCount':1})
        with patch('lantern.resources.get',return_value=data):
            hit=resources.search({'platform':'curseforge','kind':'mod','query':'project'})['hits'][0]
        self.assertEqual(hit['icon_url'],'https://example.com/icon.png')
        self.assertEqual(hit['versions'],['1.20.1']);self.assertEqual(hit['loaders'],['fabric'])

    def test_aborted_reply_is_not_read_and_deadline_is_stopped(self):
        messages=[];previous=qInstallMessageHandler(lambda kind,context,text:messages.append(text))
        cache=ResourceImageCache();failed=[];cache.unavailable.connect(failed.append)
        try:
            cache.fetch('http://127.0.0.1:9/aborted.png');reply=next(iter(cache.active));timer=cache.deadlines[reply]
            reply.abort();QTest.qWait(30)
            self.assertFalse(cache.active);self.assertFalse(cache.deadlines);self.assertTrue(failed)
            self.assertFalse(any('device not open' in message for message in messages),messages)
            # A repeated finished notification must not read or fail again.
            cache._finished(reply)
            self.assertEqual(len(failed),1)
        finally:
            qInstallMessageHandler(previous);cache.deleteLater();QCoreApplication.sendPostedEvents(None,QEvent.DeferredDelete)

    def test_valid_image_payload_larger_than_old_two_megabyte_limit(self):
        source=(Path(__file__).resolve().parents[1]/'lantern/data/wiki/grass-block.png').read_bytes()
        payload=source+b'\0'*(3*1024*1024)
        image=ResourceImageCache.decode(payload)
        self.assertIsNotNone(image);self.assertLessEqual(image.width(),128)
        self.assertLessEqual(len(payload),ResourceImageCache.MAX_BYTES)
