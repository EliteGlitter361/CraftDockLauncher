import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from PySide6.QtGui import QColor,QImage
from PySide6.QtWidgets import QApplication
from lantern.qt_image_backend import gaussianBlur


class QtImageBackendTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app=QApplication.instance() or QApplication([])

    def test_alpha_brightness_and_source_unchanged(self):
        image=QImage(12,9,QImage.Format_RGBA8888)
        image.fill(QColor(200,60,20,128))
        output=gaussianBlur(image,2,0.5).toImage()
        self.assertEqual(output.size(),image.size())
        color=output.pixelColor(4,4)
        self.assertAlmostEqual(color.red(),100,delta=3)
        self.assertEqual(color.alpha(),128)
        self.assertEqual(image.pixelColor(4,4).red(),200)

    def test_blur_smooths_hard_edge(self):
        image=QImage(15,3,QImage.Format_RGBA8888)
        image.fill(QColor('black'))
        for y in range(3):
            for x in range(8,15):image.setPixelColor(x,y,QColor('white'))
        output=gaussianBlur(image,1).toImage()
        self.assertGreater(output.pixelColor(7,1).red(),0)
        self.assertLess(output.pixelColor(8,1).red(),255)

    def test_resize_and_invalid_parameters(self):
        image=QImage(40,20,QImage.Format_RGBA8888)
        image.fill(QColor('red'))
        output=gaussianBlur(image,0,1,(10,10))
        self.assertEqual((output.width(),output.height()),(10,5))
        self.assertTrue(gaussianBlur(QImage()).isNull())
        with self.assertRaises(ValueError):gaussianBlur(image,-1)
        with self.assertRaises(ValueError):gaussianBlur(image,2,float('nan'))

    def test_full_launcher_never_imports_scientific_packages(self):
        code = """
import importlib.abc,sys
class Forbidden(importlib.abc.MetaPathFinder):
    def find_spec(self,fullname,path=None,target=None):
        if fullname.split('.')[0] in {'numpy','scipy','PIL','colorthief'}:
            raise AssertionError('Forbidden import: '+fullname)
sys.meta_path.insert(0,Forbidden())
from PySide6.QtWidgets import QApplication
from lantern.fluent import FluentLauncher
app=QApplication([])
window=FluentLauncher()
window.version_catalog.auto_fetch=False
from lantern.page_transitions import apply_animation_mode
apply_animation_mode('none')
window.show()
app.processEvents()
assert window.isVisible()
from qfluentwidgets import FluentTitleBar,Pivot,NavigationInterface,AvatarWidget,SegmentedWidget,SimpleCardWidget
assert isinstance(window.titleBar,FluentTitleBar)
assert isinstance(window.titleBar.pivot,Pivot)
assert isinstance(window.section_rail,NavigationInterface)
assert isinstance(window.controller.home_avatar,AvatarWidget)
assert isinstance(window.controller.home_hero,SimpleCardWidget)
assert "paintEvent" not in type(window.controller.home_hero).__dict__
assert 'paintEvent' not in type(window.titleBar).__dict__
assert len(window.page_widgets)==19
assert window.stackedWidget.count()==20 and window.stackedWidget.widget(19) is window.download_tasks_page
assert window.minimumWidth()==760 and window.minimumHeight()==500
assert window._isResizeEnabled and window.BORDER_WIDTH>=10
assert window.size_grip.isVisible()
for width,height in [(760,500),(1200,760),(900,600)]:
    window.resize(width,height)
    app.processEvents()
    assert window.width()==width and window.height()==height,(window.width(),window.height())
for index in range(19):
    window.navigate(index)
    app.processEvents()
    assert window.stackedWidget.currentIndex()==index
for action,index in zip(window.more_menu.menuActions(),[4,5,7,8,9,10,11]):
    action.trigger()
    app.processEvents()
    assert window.stackedWidget.currentIndex()==index
for group,index in [('launch',0),('download',window._last_download_page),('settings',6),('more',16)]:
    window.titleBar.tabs[group].click()
    app.processEvents()
    assert window.stackedWidget.currentIndex()==index
    assert window.titleBar.tabs[group].isSelected
window.navigate(0)
assert not window.section_rail.isVisible()
window.navigate(1)
assert not window.section_rail.isVisible() and window.version_selection.folder_list.isVisible()
assert window.titleBar.context_title.text()=='版本选择'
window.section_buttons[4].click()
app.processEvents()
assert window.stackedWidget.currentIndex()==4
assert window.titleBar.x()==0 and window.titleBar.width()==window.width()
for kind,index in [('mod',3),('modpack',12),('datapack',13),('resourcepack',14),('shader',15)]:
    window.section_buttons[index].click()
    app.processEvents()
    assert window.stackedWidget.currentIndex()==index
    assert window.resource_browsers[kind].kind==kind
    assert window.titleBar.tabs['download'].isSelected
    assert window.community_heading.isVisible()
    from PySide6.QtTest import QTest
    QTest.qWait(700)
    assert window.section_buttons[index].isSelected
from PySide6.QtGui import QPixmap,QColor
sample=QPixmap(40,30);sample.fill(QColor('#d0e5f5'))
hero=window.controller.home_hero
hero.background_pixmap=sample
app.processEvents()
assert not hero.background.isNull()
assert hero.background.size()==hero.size()
hero.custom_title='Native Fluent card'
assert hero.heading.text()=='Native Fluent card'
hero.background_pixmap=None
from unittest.mock import patch
entries=[{'id':'1.20.1','type':'release','releaseTime':'2023-06-12T00:00:00Z'},{'id':'24w14potato','type':'snapshot','releaseTime':'2024-04-01T00:00:00Z'},{'id':'test-preview','type':'snapshot','releaseTime':'2024-04-02T00:00:00Z'},{'id':'a1.2.0','type':'old_alpha','releaseTime':'2010-07-01T00:00:00Z'}]
window.controller.manifest_loaded(entries)
assert all(window.version_catalog.version_lists[key].count()==1 for key in ['release','snapshot','old','april'])
with patch('lantern.installer_page.VersionInstallPage.show_for'):window.version_catalog.select(entries[1])
from PySide6.QtCore import Qt
assert window.controller.download_list.currentItem().data(Qt.UserRole)=='24w14potato'
window.navigate(6);app.processEvents()
for spin in [window.controller.width_edit,window.controller.height_edit,window.controller.memory]:
    assert spin.lineEdit().width()>50, spin.lineEdit().geometry()
window.controller.info=lambda text:None
window.controller.reference_start_fields['window_title'].setText('Reference UI')
window.controller.memory_auto_radio.click()
window.controller.save_start_settings()
assert window.cfg.data['window_title']=='Reference UI'
assert window.cfg.data['auto_memory'] is True
assert window.controller.advanced_fields['window_title'].text()=='Reference UI'
help_page=window.page_widgets[16];window.navigate(16);help_page.search.setText('Java');app.processEvents()
assert any(card.isVisible() for card,text in help_page.cards)
assert any(not card.isVisible() for card,text in help_page.cards)
window.controller.apply_custom_home()
window.controller.apply_appearance()
assert not any(name.split('.')[0] in {'numpy','scipy','PIL','colorthief'} for name in sys.modules)
from PySide6.QtTest import QTest
window.controller.worker=object();window.controller.task_name='install'
window.controller.progress.setRange(0,100);window.controller.progress.setValue(25);window.navigate(2)
for _ in range(100):
    if not window.stackedWidget.view.isTransitionRunning():
        break
    QTest.qWait(10)
window.sync_footer()
assert not window.footer_bar.isVisible() and not window.controller.progress.isVisible()
assert window.download_task_button.isVisible() and '25%' in window.download_task_button.toolTip()
assert not window.page_loading[window.stackedWidget.currentIndex()].isVisible()
window.controller.worker=None;window.sync_footer();assert window.download_task_button.isHidden()
window.close()
print('NO_NUMPY_GUI_PASS')
"""
        with tempfile.TemporaryDirectory() as tmp:
            result=subprocess.run([sys.executable,'-c',code],cwd=Path(__file__).resolve().parents[1],env={**os.environ,'BLOCKVOYAGER_DATA':tmp},capture_output=True,text=True,encoding='utf-8',errors='replace',timeout=30)
            self.assertEqual(result.returncode,0,result.stdout+result.stderr)
            self.assertIn('NO_NUMPY_GUI_PASS',result.stdout)
