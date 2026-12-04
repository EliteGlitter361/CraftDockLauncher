"""Small style-only specializations of native Fluent controls."""
from shiboken6 import isValid
from PySide6.QtGui import QColor
from PySide6.QtCore import QAbstractAnimation,QVariantAnimation,QEasingCurve,QTimer,QEvent
from PySide6.QtWidgets import QApplication,QAbstractScrollArea,QWidget
from .qt_image_backend import install_qt_image_backend
install_qt_image_backend()
from qfluentwidgets import SimpleCardWidget,SimpleExpandGroupSettingCard,isDarkTheme


class SurfaceCard(SimpleCardWidget):
    def _normalBackgroundColor(self):
        return QColor('#292d33' if isDarkTheme() else '#fdfefe')


class StableExpandGroupCard(SimpleExpandGroupSettingCard):
    """Native Fluent card with one reversible height animation.

    The library's scrollbar-driven animation changes its own scroll range as
    the card resizes. Animate height directly so Qt cannot clamp that driver.
    """
    def __init__(self,*args,**kwargs):
        super().__init__(*args,**kwargs)
        self._layout_timer=QTimer(self)
        self._layout_timer.setSingleShot(True)
        self._layout_timer.timeout.connect(self._adjustViewSize)
        self.height_animation=QVariantAnimation(self)
        self.height_animation.setDuration(180)
        self.height_animation.setEasingCurve(QEasingCurve.OutCubic)
        self.height_animation.valueChanged.connect(lambda value:self._apply_height(round(value)))
        self.spaceWidget.setFixedHeight(0)

    def _parts_alive(self):
        return isValid(self) and all((part:=getattr(self,name,None)) is not None and isValid(part) for name in ['spaceWidget','card','viewLayout','scrollWidget'])

    def _apply_height(self,height):
        if not self._parts_alive():return
        self.setFixedHeight(height)
        # Resize content ancestors in the same frame, before Qt can lay out a
        # growing card inside the previous (too small) container. Stop at the
        # outer scroll area's content; its viewport/window must stay resizable.
        parent=self.parentWidget()
        while parent is not None and not parent.isWindow():
            layout=QWidget.layout(parent)
            if layout is not None:
                layout.invalidate()
                needed=max(layout.minimumSize().height(),layout.totalHeightForWidth(parent.width()))
                parent.setMinimumHeight(needed)
                container=parent.parentWidget()
                in_scroll=container is not None and isinstance(container.parentWidget(),QAbstractScrollArea)
                parent.resize(parent.width(),max(needed,container.height()) if in_scroll else needed)
                layout.activate()
                if in_scroll:break
            parent=parent.parentWidget()

    def _content_height(self):
        if not self._parts_alive():return 0
        layout=self.viewLayout
        return max(0,layout.totalHeightForWidth(max(1,self.viewport().width())) if layout.hasHeightForWidth() else layout.sizeHint().height())

    def _target_height(self):
        if not self._parts_alive():return 0
        return self.card.height()+(self._content_height() if self.isExpand else 0)

    def _adjustViewSize(self):
        if not self._parts_alive():return
        self.spaceWidget.setFixedHeight(0)
        animation=getattr(self,'height_animation',None)
        if animation and animation.state()==QAbstractAnimation.Running:
            animation.setEndValue(self._target_height())
        else:self._apply_height(self._target_height())

    def setExpand(self,isExpand):
        if not self._parts_alive():return
        if self.isExpand==isExpand:return
        self.expandAni.stop()
        self.height_animation.stop()
        start=self.height()
        self.isExpand=isExpand
        self.setProperty('isExpand',isExpand)
        self.setStyle(QApplication.style())
        self.card.expandButton.setExpand(isExpand)
        self.spaceWidget.setFixedHeight(0)
        self.verticalScrollBar().setValue(0)
        target=self._target_height()
        if not self.isVisible():self._apply_height(target);return
        self.height_animation.setStartValue(start)
        self.height_animation.setEndValue(target)
        self.height_animation.start()

    def event(self,event):
        if event.type()==QEvent.DeferredDelete:
            for name in ['_layout_timer','height_animation','expandAni']:
                obj=getattr(self,name,None)
                if obj is not None and isValid(obj):obj.stop()
        return super().event(event)

    def resizeEvent(self,event):
        if not self._parts_alive():return
        super().resizeEvent(event)
        timer=getattr(self,'_layout_timer',None)
        if timer is not None and isValid(timer) and event.oldSize().width()!=event.size().width():timer.start(0)
