"""Native Fluent page transitions with immediate, interruption-safe route state."""
import weakref
from shiboken6 import isValid
from PySide6.QtCore import Qt,Signal,QTimer,QObject,Property,QSize,QAbstractAnimation
from PySide6.QtWidgets import QWidget,QVBoxLayout,QStackedWidget,QApplication,QLabel
from PySide6.QtGui import QPainter,QPixmap
from .qt_image_backend import install_qt_image_backend
install_qt_image_backend()
from qfluentwidgets import DrillInTransitionStackedWidget,EntranceTransitionStackedWidget

STACKS=weakref.WeakSet()
MODES={'drillin','entrance','none'}


def apply_animation_mode(mode):
    mode=mode if mode in MODES else 'drillin'
    QApplication.instance().setProperty('launcherPageAnimation',mode)
    for stack in list(STACKS):
        if isValid(stack):stack.set_mode(mode)


class SnapshotOpacity(QObject):
    def __init__(self,label):
        super().__init__(label);self.label=label;self.value=1.0
    def getOpacity(self):return self.value
    def setOpacity(self,value):
        self.value=value;self.label.update()
    opacity=Property(float,getOpacity,setOpacity)


class DirectSnapshot(QLabel):
    """Paint opacity directly; avoid QGraphicsEffect's full-window offscreen copy."""
    def __init__(self,parent):
        super().__init__(parent);self.opacity=SnapshotOpacity(self)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
    def graphicsEffect(self):return self.opacity
    def paintEvent(self,event):
        pixmap=self.pixmap()
        if pixmap.isNull():return
        painter=QPainter(self);painter.setOpacity(self.opacity.value)
        painter.drawPixmap(self.rect(),pixmap)


class EfficientDrillIn(DrillInTransitionStackedWidget):
    # Animation durations, curves, direction and completion remain native.
    def _createSnapshotLabel(self):
        label=DirectSnapshot(self);label.hide();return label
    def _renderSnapshot(self,widget,label):
        widget.resize(self.size());widget.ensurePolished()
        layout=QWidget.layout(widget)
        if layout:layout.activate()
        # Bound animation textures on maximized/high-DPI displays. Real widgets
        # return at full display resolution as soon as the transition finishes.
        ratio=min(widget.devicePixelRatioF(),(1100000/max(1,self.width()*self.height()))**0.5)
        size=QSize(max(1,round(self.width()*ratio)),max(1,round(self.height()*ratio)))
        pixmap=QPixmap(size);pixmap.fill(Qt.GlobalColor.transparent)
        painter=QPainter(pixmap);painter.scale(ratio,ratio);widget.render(painter,widget.rect().topLeft());painter.end()
        label.setPixmap(pixmap);label.setGeometry(self.rect());label.show();label.raise_()


class TransitionStack(QWidget):
    currentChanged=Signal(int)
    transitionFinished=Signal()
    def __init__(self,parent=None):
        super().__init__(parent);self._pages=[];self._current=-1;self._enabled=True;self.engine=None;self.mode=None;self._transition_window_size=None
        self.box=QVBoxLayout(self);self.box.setContentsMargins(0,0,0,0)
        STACKS.add(self);self.set_mode(QApplication.instance().property('launcherPageAnimation') or 'drillin')

    def settle(self):
        if self.engine is None:return
        if hasattr(self.engine,'_stopAnimation'):self.engine._stopAnimation()
        for page in self._pages:page.setGeometry(self.engine.rect())

    def set_mode(self,mode):
        mode=mode if mode in MODES else 'drillin'
        if mode==self.mode:return
        self.settle();old=self.engine
        if old:
            if hasattr(old,'setAnimationEnabled'):old.setAnimationEnabled(False)
            for page in self._pages:old.removeWidget(page);page.setParent(self);page.hide()
            self.box.removeWidget(old);old.hide();old.deleteLater()
        self.mode=mode
        self.engine={'drillin':EfficientDrillIn,'entrance':EntranceTransitionStackedWidget,'none':QStackedWidget}[mode](self)
        self.box.addWidget(self.engine)
        if hasattr(self.engine,'aniFinished'):
            self.engine.aniFinished.connect(self.normalize)
            self.engine.aniFinished.connect(self.transitionFinished)
        for page in self._pages:self.engine.addWidget(page)
        self._commit(self._current)

    def normalize(self):
        if not isValid(self) or not isValid(self.engine):return
        group=getattr(self.engine,'_aniGroup',None)
        if group is not None and group.state()==QAbstractAnimation.State.Running:return
        page=self.engine.currentWidget()
        if page is not None:page.setGeometry(self.engine.rect())
        # Native labels otherwise retain two full-size pixmaps after every
        # visited stack. Release them only after the native transition ends.
        for name in ['_currentSnapshot','_nextSnapshot']:
            label=getattr(self.engine,name,None)
            if label is not None:label.clear()

    def _commit(self,index):
        if index<0:return
        if hasattr(self.engine,'setAnimationEnabled'):self.engine.setAnimationEnabled(False)
        self.engine.setCurrentIndex(index)
        if hasattr(self.engine,'setAnimationEnabled'):self.engine.setAnimationEnabled(self._enabled)
        self.normalize()

    def addWidget(self,page):return self.insertWidget(len(self._pages),page)
    def insertWidget(self,index,page):
        self.settle();index=max(0,min(index,len(self._pages)));self._pages.insert(index,page);self.engine.insertWidget(index,page)
        if self._current<0:self._current=0;self._commit(0)
        elif index<=self._current:self._current+=1
        return index
    def removeWidget(self,page):
        if page not in self._pages:return
        self.settle();index=self._pages.index(page);self._pages.remove(page);self.engine.removeWidget(page)
        if index<self._current:self._current-=1
        elif index==self._current:self._current=min(index,len(self._pages)-1);self._commit(self._current);self.currentChanged.emit(self._current)
    def widget(self,index):return self._pages[index] if 0<=index<len(self._pages) else None
    def indexOf(self,page):return self._pages.index(page) if page in self._pages else -1
    def count(self):return len(self._pages)
    def currentIndex(self):return self._current
    def currentWidget(self):return self.widget(self._current)
    def isAnimationEnabled(self):return self._enabled and self.mode!='none'
    def isTransitionRunning(self):
        group = getattr(self.engine, '_aniGroup', None)
        return group is not None and group.state() == QAbstractAnimation.Running

    def setAnimationEnabled(self,enabled):
        self.settle();self._enabled=bool(enabled)
        if hasattr(self.engine,'setAnimationEnabled'):self.engine.setAnimationEnabled(self._enabled)
    def setCurrentWidget(self,page,*_,isBack=False,**kwargs):self.setCurrentIndex(self.indexOf(page),isBack=isBack)
    def setCurrentIndex(self,index,*_,isBack=False,**kwargs):
        if not 0<=index<len(self._pages) or index==self._current:return
        # The native transition retains its old currentIndex until its last frame.
        # Settle it first; otherwise A -> B -> A incorrectly ends on B.
        self.settle();self._current=index
        if self.isAnimationEnabled() and self.isVisible():
            self._transition_window_size = self.window().size()
            self.engine.setCurrentIndex(index, isBack=isBack)
        else:
            self._commit(index)
        self.currentChanged.emit(index)
    def resizeEvent(self,event):
        super().resizeEvent(event)
        group = getattr(self.engine, '_aniGroup', None)
        if group is not None and group.state() == QAbstractAnimation.State.Running:
            # Sidebar and scroll-area layouts can resize the stack as a page
            # opens. Keep its snapshots until the transition finishes.
            if self.window().size() == self._transition_window_size:
                return
            self.settle()
        QTimer.singleShot(0,self.normalize)
