"""Exercise intermediate animation frames, not only their final screenshots."""
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


class AnimationRegressionTests(unittest.TestCase):
    def test_cards_navigation_and_title_theme(self):
        code=r'''
from lantern.core import Settings
from lantern.fluent import FluentLauncher
from lantern.fluent_components import StableExpandGroupCard
from PySide6.QtWidgets import QApplication
from PySide6.QtCore import QAbstractAnimation
from PySide6.QtGui import QColor
from PySide6.QtTest import QTest
from qfluentwidgets import SegmentedWidget
import os
app=QApplication([])
w=FluentLauncher(Settings(os.environ['BLOCKVOYAGER_DATA']))
w.version_catalog.auto_fetch=False
w.controller.manifest_loaded([dict(id='test-'+str(i),type='release',releaseTime='2026-01-01') for i in range(100)]+[dict(id='test-snapshot',type='snapshot'),dict(id='a1.0',type='old_alpha'),dict(id='24w14potato',type='snapshot')])
w.show();w.navigate(2);QTest.qWait(450)
card=w.version_catalog.groups['release']
assert isinstance(card,StableExpandGroupCard)
def animate(panel,expanded):
    start=panel.height();panel.setExpand(expanded)
    assert abs(panel.height()-start)<=1, ('jump at toggle',start,panel.height())
    samples=[start]
    for _ in range(30):QTest.qWait(10);samples.append(panel.height())
    pairs=zip(samples,samples[1:])
    assert all(b>=a for a,b in pairs) if expanded else all(b<=a for a,b in pairs),samples
    assert panel.height()==panel._target_height(),samples
    assert panel.expandAni.state()==QAbstractAnimation.Stopped
animate(card,True);animate(card,False)
window_size=w.size()
for key in ['release','snapshot','old','april']:
    group=w.version_catalog.groups[key]
    for expanded in [True,False]:
        anchor=group.mapTo(w.version_catalog,group.rect().topLeft()).y()
        group.setExpand(expanded)
        for _ in range(30):
            QTest.qWait(8)
            actual=group.mapTo(w.version_catalog,group.rect().topLeft()).y()
            assert actual==anchor, ('card top jitters',key,expanded,anchor,actual)
            assert w.size()==window_size

scrolled=w.version_catalog.groups['snapshot'];scrolled.setExpand(True);QTest.qWait(450)
outer=w.stackedWidget.widget(2);outer.verticalScrollBar().setValue(outer.verticalScrollBar().maximum())
scrolled.setExpand(False);positions=[]
for _ in range(30):QTest.qWait(8);positions.append(outer.verticalScrollBar().value())
assert positions==sorted(positions,reverse=True),('scrollbar oscillates',positions)
outer.verticalScrollBar().setValue(0)
for expanded in [True,False,True,False,True]:
    before=card.height();card.setExpand(expanded)
    assert abs(before-card.height())<=1
    QTest.qWait(24)
QTest.qWait(230);assert card.height()==card._target_height()
w.navigate(16);QTest.qWait(450)
help_card=w.page_widgets[16].cards[0][0]
animate(help_card,False);animate(help_card,True)
for help_group,_ in w.page_widgets[16].cards[1:]:
    for expanded in [True,False]:
        anchor=help_group.mapTo(w.page_widgets[16],help_group.rect().topLeft()).y()
        help_group.setExpand(expanded)
        for _ in range(28):
            QTest.qWait(8)
            assert help_group.mapTo(w.page_widgets[16],help_group.rect().topLeft()).y()==anchor
w.showMaximized();QTest.qWait(300)
assert w.isMaximized()
for route,root,groups in [(2,w.version_catalog,list(w.version_catalog.groups.values())),(16,w.page_widgets[16],[c for c,_ in w.page_widgets[16].cards])]:
    w.navigate(route);QTest.qWait(450)
    scroll=w.stackedWidget.widget(route)
    for group in groups:
        for expanded in [True,False]:
            scroll.verticalScrollBar().setValue(0)
            anchor=group.mapTo(root,group.rect().topLeft()).y()
            first=groups[0].mapTo(root,groups[0].rect().topLeft()).y()
            group.setExpand(expanded)
            for _ in range(28):
                QTest.qWait(8)
                assert group.mapTo(root,group.rect().topLeft()).y()==anchor, ('maximized top jitter',route,anchor,group.y())
                assert groups[0].mapTo(root,groups[0].rect().topLeft()).y()==first
                assert scroll.verticalScrollBar().value()==0
            assert group.height()==group._target_height()
w.showNormal();w.navigate(16);QTest.qWait(200)
w.resize(780,620);QTest.qWait(450)
assert help_card.height()==help_card._target_height()
animate(help_card,False);animate(help_card,True)
w.navigate(3);QTest.qWait(450)
w.navigate(12);QTest.qWait(20)
panel=w.section_rail.panel
assert panel.indicator.isVisible()
assert not any(button.isSelected for button in w.section_buttons.values()),'Static indicator overlaps animated indicator'
QTest.qWait(700)
assert w.section_buttons[12].isSelected and not panel.indicator.isVisible()
for index in [13,15,3,12]:w.navigate(index);QTest.qWait(20)
QTest.qWait(700)
assert [i for i,b in w.section_buttons.items() if b.isSelected]==[12]
w.navigate(6);QTest.qWait(450)
assert not panel.indicator.isVisible() and w.section_buttons[6].isSelected
w.navigate(0);w.navigate(1);QTest.qWait(450);assert not w.section_rail.isVisible() and w.version_selection.folder_list.isVisible()
w.navigate(0);QTest.qWait(100)
assert isinstance(w.titleBar.pivot,SegmentedWidget)
original_sizes=[item.size() for item in w.titleBar.tabs.values()]
colors=[]
for theme,accent in [('purple','#b69bff'),('mint','#65dfb6'),('blue','#42a5f5')]:
    w.cfg.data['theme']=theme;w.controller.apply_appearance();QTest.qWait(120)
    expected=QColor(accent).darker(145)
    assert w.titleBar.header_color==expected
    assert expected.name() in w.titleBar.styleSheet()
    colors.append(expected.name())
    for route in [2,6,16,0]:w.navigate(route);QTest.qWait(25)
    QTest.qWait(450)
    assert abs(w.titleBar.pivot.slideAni.value()-w.titleBar.pivot.currentItem().x())<1
    assert len(set((item.width(),item.height()) for item in w.titleBar.tabs.values()))==1
    assert [item.size() for item in w.titleBar.tabs.values()]==original_sizes
assert len(set(colors))==3
from PySide6.QtCore import QPoint,QPointF,QEvent,Qt
from PySide6.QtGui import QEnterEvent
w.navigate(0);QTest.qWait(300)
item=w.titleBar.tabs['more']
item.setAttribute(Qt.WA_UnderMouse,False);app.sendEvent(item,QEvent(QEvent.Leave));QTest.qWait(40)
point=item.mapTo(w,QPoint(4,18));capture=w.grab();pixel=QPoint(round(point.x()*capture.devicePixelRatio()),round(point.y()*capture.devicePixelRatio()));before=capture.toImage().pixelColor(pixel)
item.setAttribute(Qt.WA_UnderMouse,True);app.sendEvent(item,QEnterEvent(QPointF(4,18),QPointF(4,18),QPointF(item.mapToGlobal(QPoint(4,18)))));item.update();QTest.qWait(50)
after=w.grab().toImage().pixelColor(pixel)
assert before!=after, ('missing hover feedback',before.name(),after.name())
assert item.size()==original_sizes[3]
w.close();app.processEvents()
print('ANIMATION_THEME_PASS')
'''
        with tempfile.TemporaryDirectory() as directory:
            result=subprocess.run([sys.executable,'-c',code],cwd=Path(__file__).resolve().parents[1],env={**os.environ,'BLOCKVOYAGER_DATA':directory},capture_output=True,text=True,encoding='utf-8',errors='replace',timeout=65)
        self.assertEqual(result.returncode,0,result.stdout+result.stderr)
        self.assertIn('ANIMATION_THEME_PASS',result.stdout)
