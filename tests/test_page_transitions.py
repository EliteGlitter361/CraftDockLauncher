"""Native transition timing, real clicks, return origins and persisted choices."""
import unittest,os,subprocess,sys,tempfile
from pathlib import Path


class PageTransitionTests(unittest.TestCase):
    def run_gui(self,script):
        with tempfile.TemporaryDirectory() as directory:
            result=subprocess.run([sys.executable,'-X','faulthandler','-c',script],cwd=Path(__file__).resolve().parents[1],env={**os.environ,'BLOCKVOYAGER_DATA':directory},capture_output=True,text=True,encoding='utf-8',errors='replace',timeout=65)
        self.assertEqual(result.returncode,0,result.stdout+result.stderr)
    def test_native_engines_interrupt_reverse_resize_and_change_mode(self):
        self.run_gui(r'''
from lantern.page_transitions import TransitionStack,apply_animation_mode
from PySide6.QtWidgets import QApplication,QWidget,QVBoxLayout,QLabel,QStackedWidget
from PySide6.QtTest import QTest
from PySide6.QtCore import QPoint,QAbstractAnimation
from qfluentwidgets import DrillInTransitionStackedWidget,EntranceTransitionStackedWidget
app=QApplication([]);s=TransitionStack();s.resize(640,420)
for name in ['a','b','c']:
 page=QWidget();layout=QVBoxLayout(page);layout.addWidget(QLabel(name));s.addWidget(page)
s.show();QTest.qWait(40)
for mode,kind in [('drillin',DrillInTransitionStackedWidget),('entrance',EntranceTransitionStackedWidget),('none',QStackedWidget)]:
 apply_animation_mode(mode);assert isinstance(s.engine,kind)
 events=[];s.currentChanged.connect(events.append)
 for index in [1,0,2,1,0,2]:
  s.setCurrentIndex(index);assert s.currentIndex()==index;QTest.qWait(12)
 if mode!='none':assert s.engine._aniGroup.state()==QAbstractAnimation.Running
 QTest.qWait(650);assert s.engine.currentIndex()==2 and s.currentWidget().isVisible()
 assert s.currentWidget().pos()==QPoint(0,0)
 if mode!='none':assert s.engine._currentSnapshot.isHidden() and s.engine._nextSnapshot.isHidden()
 s.setCurrentIndex(1);QTest.qWait(18);s.resize(s.width()+40,s.height()+20);QTest.qWait(80)
 assert s.engine.currentIndex()==s.currentIndex()==1 and s.currentWidget().geometry()==s.engine.rect()
 s.currentChanged.disconnect(events.append)
apply_animation_mode('drillin');s.setCurrentIndex(0);QTest.qWait(20);apply_animation_mode('entrance');assert s.currentIndex()==0 and s.engine.currentIndex()==0
s.setCurrentIndex(2,isBack=True);QTest.qWait(500);assert s.currentWidget().pos()==QPoint(0,0)
s.close();print('NATIVE_ENGINES_PASS')
''')
    def test_real_sidebar_tabs_return_origins_and_resource_loading(self):
        self.run_gui(r'''
import os,sys
from pathlib import Path
from PySide6.QtWidgets import QApplication,QListWidgetItem
from PySide6.QtCore import Qt,QAbstractAnimation
from PySide6.QtTest import QTest
from lantern.core import Settings,write_json
from lantern.fluent import FluentLauncher,FluentTabs
from lantern.page_transitions import TransitionStack,apply_animation_mode
app=QApplication([]);cfg=Settings(os.environ['BLOCKVOYAGER_DATA']);version='1.20.1';write_json(cfg.root/f'versions/{version}/{version}.json',dict(id=version,type='release'));cfg.data['selected']=version
w=FluentLauncher(cfg);w.version_catalog.auto_fetch=False;w.show();QTest.qWait(60)
assert w.stackedWidget.view.mode=='drillin'
for index in (0, 2, 6, 16):
 assert w.page_loading[index].parentWidget() is w.stackedWidget.widget(index)
assert len({w.page_loading[index].parentWidget() for index in (0, 2, 6, 16)})==4
calls=[]
def run(payload,callback,title=''):
 calls.append(payload)
 if payload['task'] in {'inspect_mods','loaders','optifine_list'}:callback([])
 if payload['task']=='resource_details':callback(dict(files=[],games=['1.20.1'],next_offset=None))
w.controller.run_task=run;w.controller.info=lambda *_:None
w.open_version_settings();assert w.version_selection.in_settings();assert '版本设置' in w.titleBar.context_title.text();QTest.qWait(420)
p=w.version_selection.settings_page
for index in [3,0,2,1,3,0]:
 p.navigation.widget('instance-'+str(index)).click();assert p.stack.currentIndex()==index;assert p.navigation.panel._currentRouteKey=='instance-'+str(index);QTest.qWait(18)
QTest.qWait(750);assert p.stack.engine.currentIndex()==0 and p.stack.widget(0).isVisible() and p.navigation.widget('instance-0').isSelected,(p.stack.engine.currentIndex(),p.stack.currentIndex(),p.stack.widget(0).isVisible(),p.navigation.panel._currentRouteKey,[p.navigation.widget('instance-'+str(i)).isSelected for i in range(4)])
w.titleBar.context_back.click();assert w.stackedWidget.currentIndex()==0 and w.titleBar.pivot.isVisible();QTest.qWait(420);assert w.stackedWidget.widget(0).isVisible()
w.navigate(1);QTest.qWait(400);w.open_version_settings();QTest.qWait(400);w.titleBar.context_back.click();assert w.stackedWidget.currentIndex()==1 and not w.version_selection.in_settings();QTest.qWait(420);assert w.version_selection.folder_list.isVisible()
for number in [3,12,6,10,16,18,3,15,2,6]:
 w.navigate(number);assert w.stackedWidget.currentIndex()==number;assert w.section_rail.panel._currentRouteKey=='section-'+str(number);QTest.qWait(18)
QTest.qWait(500);assert w.stackedWidget.view.engine.currentIndex()==6
for index in range(3):
 c=w.controller;c.page_animation.setCurrentIndex(index);c.save_appearance();assert cfg.data['page_animation']==c.page_animation.currentData();assert w.stackedWidget.view.mode==c.page_animation.currentData();assert w.stackedWidget.isAnimationEnabled()==(c.page_animation.currentData()!='none')
 assert Settings(cfg.directory).data['page_animation']==c.page_animation.currentData()
apply_animation_mode('drillin')
tabs=FluentTabs();tabs.resize(480,300)
from PySide6.QtWidgets import QWidget
for title in ['a','b','c']:tabs.addTab(QWidget(),title)
tabs.show();QTest.qWait(40)
for index in [2,0,1,2]:tabs.pivot.items[tabs.keys[index]].click();assert tabs.currentIndex()==index;QTest.qWait(15)
QTest.qWait(450);assert tabs.pages.engine.currentIndex()==2;tabs.close()
w.navigate(3);QTest.qWait(420);browser=w.resource_browsers['mod'];item=QListWidgetItem('Example');item.setData(Qt.UserRole,dict(platform='modrinth',project_id='demo',title='Example',project_type='mod',versions=['1.20.1'],loaders=['fabric']));browser.resource_list.addItem(item)
browser.show_resource_details(item);assert browser.page_stack.currentWidget() is browser.detail_page
QTest.qWait(600);assert not browser.detail_page.loading_state and any(p['task']=='resource_details' for p in calls)
from PySide6.QtCore import QEvent,QPointF,QPoint
from PySide6.QtGui import QEnterEvent
b=w.titleBar.context_back;b.setAttribute(Qt.WA_UnderMouse,False);app.sendEvent(b,QEvent(QEvent.Leave));QTest.qWait(30);normal=b.grab().toImage()
b.setAttribute(Qt.WA_UnderMouse,True);app.sendEvent(b,QEnterEvent(QPointF(18,18),QPointF(18,18),QPointF(b.mapToGlobal(QPoint(18,18)))));QTest.qWait(30);hover=b.grab().toImage();assert normal!=hover,'Back hover does not change rendered pixels'
w.titleBar.context_back.click();QTest.qWait(420);assert browser.search_body.isVisible() and w.section_rail.isVisible()
assert 'rgba(255,255,255,65)' in w.titleBar.context_back.styleSheet()
w.titleBar.pivot.items['launch'].click();QTest.qWait(420)
w.titleBar.pivot.items['download'].click();QTest.qWait(420)
assert w.stackedWidget.currentIndex() == 3
w.section_buttons[2].click();QTest.qWait(420)
w.titleBar.pivot.items['launch'].click();QTest.qWait(420)
w.titleBar.pivot.items['download'].click();QTest.qWait(35)
engine=w.stackedWidget.view.engine
w.controller.worker=object();w.controller.task_name='manifest';w.sync_footer()
assert not any(overlay.isVisible() for overlay in w.page_loading.values())
assert engine._aniGroup.state()==QAbstractAnimation.Running
assert engine.nextScaleInAni.endValue()==engine.rect()
assert w.section_rail.isVisible() and w.rail_opacity.isEnabled()
rail_width=w.section_rail.width()
frame=engine._nextSnapshot.opacity.value
QTest.qWait(75)
assert engine._nextSnapshot.opacity.value > frame
assert abs(w.rail_opacity.opacity()-engine._nextSnapshot.opacity.value)<0.01
assert w.section_rail.width()==rail_width
from PySide6.QtCore import QPoint
rail_right=w.section_rail.mapTo(w,QPoint(w.section_rail.width(),0)).x()
content_left=engine.mapTo(w,QPoint(0,0)).x()
assert rail_right <= content_left, (rail_right,content_left)
assert w.section_rail.width()==192
QTest.qWait(420)
assert not w.stackedWidget.view.isTransitionRunning() and w.page_loading[2].isVisible()
w.controller.download_files={1:dict(id=1,name='client.jar',size=100,received=25,state='active')}
w.sync_footer()
assert w.page_loading[2].files.item(0).text()=='25%  client.jar'
w.controller.worker=None;w.sync_footer()
assert not w.page_loading[2].isVisible()
assert engine.nextScaleInAni.endValue()==engine.rect()
entry=dict(id='1.20.1',type='release',releaseTime='2023-06-12')
w.controller.manifest_loaded([entry])
assert not w.version_catalog.query.isHidden() and not w.version_catalog.holder.isHidden()
assert len(w.version_catalog.groups)==4
from qfluentwidgets import PushButton
select_button=next(button for button in w.version_catalog.holder.findChildren(PushButton) if button.text()=='选择')
QTest.mouseClick(select_button,Qt.LeftButton);QTest.qWait(35)
version_engine=w.version_catalog.page_stack.engine
assert version_engine._aniGroup.state()==QAbstractAnimation.Running
assert version_engine._nextSnapshot.isVisible() and not version_engine._nextSnapshot.pixmap().isNull()
QTest.qWait(1100)
install=w.version_catalog.installation_page;assert install.isVisible() and all(section.state=='ready' for section in install.sections.values())
install.back_button.click();QTest.qWait(420);assert w.version_catalog.catalog_body.isVisible()
w.controller.task_name='resource';w.controller.task_title='Mod 下载：example'
w.controller.worker=object()
w.controller.progress.setRange(0, 100);w.controller.progress.setValue(42)
w.controller.taskStarted.emit('resource')
assert w.stackedWidget.currentIndex()==w.download_tasks_index and w.download_task_button.isHidden()
assert w.download_summary_title.text()=='Mod 下载：example'
assert w.download_summary_progress.value()==42 and w.section_rail.isHidden()
assert not any(overlay.isVisible() for overlay in w.page_loading.values())
w.titleBar.context_back.click()
assert w.stackedWidget.currentIndex()==2 and w.download_task_button.isVisible()
assert '42%' in w.download_task_button.toolTip()
w.download_task_button.click()
assert w.stackedWidget.currentIndex()==w.download_tasks_index and w.download_task_button.isHidden()
w.controller.worker=None;w.sync_footer()
assert w.stackedWidget.currentIndex()==2 and w.download_task_button.isHidden()
assert not any(name in sys.modules for name in ['numpy','scipy','PIL'])
w.close();app.processEvents();print('REAL_CLICK_ROUTES_PASS')
''')

    def test_maximized_drillin_uses_bounded_direct_snapshots(self):
        self.run_gui(r'''
from lantern.page_transitions import TransitionStack,DirectSnapshot
from PySide6.QtWidgets import QApplication,QWidget,QVBoxLayout,QLabel
from PySide6.QtTest import QTest
app=QApplication([]);s=TransitionStack()
for title in ['one','two']:
 page=QWidget();box=QVBoxLayout(page);box.addWidget(QLabel(title));s.addWidget(page)
s.showMaximized();QTest.qWait(50);s.setCurrentIndex(1)
label=s.engine._nextSnapshot
assert isinstance(label,DirectSnapshot)
p=label.pixmap();assert not p.isNull() and p.width()*p.height()<1110000
assert label.opacity.parent()==label
QTest.qWait(500);assert s.engine.currentIndex()==1 and s.currentWidget().isVisible()
assert label.pixmap().isNull()
s.close()
''')
