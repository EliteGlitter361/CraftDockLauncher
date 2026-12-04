"""PCL-inspired in-page version installation, using native Fluent controls."""
from collections import deque
from PySide6.QtCore import Qt,QTimer,QProcess,Signal
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QWidget,QVBoxLayout,QHBoxLayout,QListWidgetItem,QSizePolicy
from .qt_image_backend import install_qt_image_backend
install_qt_image_backend()
from qfluentwidgets import BodyLabel,CaptionLabel,LineEdit,PrimaryPushButton,PushButton,TransparentToolButton,FluentIcon,ListWidget
from .fluent_components import SurfaceCard,StableExpandGroupCard
from .game_art import game_art


class LoaderSection(StableExpandGroupCard):
    requested=Signal(str,bool)
    chosen=Signal(str,object)
    def __init__(self,key,title,parent=None):
        super().__init__(QIcon(),title,parent=parent);self.key=key;self.state='waiting';self.entries=[]
        self.card.iconLabel.hide();self.card.titleLabel.setFixedWidth(118)
        self.status=CaptionLabel('等待查询',self.card);self.status.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Preferred)
        self.card.hBoxLayout.insertWidget(3,self.status,1)
        self.hint=CaptionLabel('正在查询兼容版本...',self.view);self.hint.setWordWrap(True)
        self.listing=ListWidget(self.view);self.listing.setFixedHeight(0);self.listing.hide()
        self.retry=PushButton('重新查询',self.view);self.retry.hide();self.retry.clicked.connect(lambda:self.requested.emit(key,True))
        self.viewLayout.setContentsMargins(18,10,18,12);self.viewLayout.addWidget(self.hint);self.viewLayout.addWidget(self.listing);self.viewLayout.addWidget(self.retry)
        self.listing.itemClicked.connect(lambda item:self.chosen.emit(key,item.data(Qt.UserRole)))
    def toggleExpand(self):
        if not self.isExpand and self.state in {'waiting','error'}:self.requested.emit(self.key,self.state=='error')
        super().toggleExpand()
    def waiting(self):
        self.state='waiting';self.entries=[];self.listing.clear();self.listing.hide();self.listing.setFixedHeight(0)
        self.hint.setText('正在查询兼容版本...');self.hint.show();self.retry.hide();self.status.setText('正在查询...');self.setExpand(False);self._adjustViewSize()
    def result(self,entries):
        self.state='ready';self.entries=entries;self.listing.clear();self.retry.hide()
        if entries:
            item=QListWidgetItem('不安装');item.setData(Qt.UserRole,None);self.listing.addItem(item)
            for entry in entries:
                label=(entry.get('type','')+' '+entry.get('patch','')).strip() if isinstance(entry,dict) else str(entry)
                item=QListWidgetItem(label);item.setData(Qt.UserRole,entry);self.listing.addItem(item)
            self.listing.setFixedHeight(min(210,36*self.listing.count()));self.listing.show();self.hint.hide();self.status.setText('可以添加')
        else:
            self.hint.setText('此 Minecraft 版本暂无兼容版本');self.hint.show();self.listing.hide();self.listing.setFixedHeight(0);self.status.setText('无')
        self._adjustViewSize()
    def error(self):
        self.state='error';self.status.setText('查询失败，点击重试');self.hint.setText('暂时无法获取版本，请检查网络后重试。');self.hint.show();self.retry.show();self._adjustViewSize()
    def set_selected(self,value):
        label=(value.get('type','')+' '+value.get('patch','')).strip() if isinstance(value,dict) else str(value) if value is not None else ''
        self.status.setText(label or ('可以添加' if self.entries else '无' if self.state=='ready' else self.status.text()))
        for row in range(self.listing.count()):
            if self.listing.item(row).data(Qt.UserRole)==value:self.listing.setCurrentRow(row);break


class VersionInstallPage(QWidget):
    LOADERS=[('forge','Forge'),('neoforge','NeoForge'),('fabric','Fabric'),('quilt','Quilt'),('optifine','OptiFine')]
    def __init__(self,controller,back,parent=None):
        super().__init__(parent);self.controller=controller;self.back=back;self.entry=None;self.selection=None
        self.cache={};self.pending=deque();self.revision=0;self._querying=False;self._starting=False;self._active_key=None
        layout=QVBoxLayout(self);layout.setContentsMargins(26,26,26,20);layout.setSpacing(14)
        header=SurfaceCard(self);row=QHBoxLayout(header);row.setContentsMargins(16,12,16,12);row.setSpacing(14)
        self.back_button=TransparentToolButton(FluentIcon.RETURN,header);self.back_button.setToolTip('返回版本列表');self.back_button.clicked.connect(self.go_back)
        row.addWidget(self.back_button);row.addWidget(game_art('grass-block',38))
        self.version_name=LineEdit(header);self.version_name.setReadOnly(True);row.addWidget(self.version_name,1);layout.addWidget(header);layout.addSpacing(4)
        self.sections={}
        for key,title in self.LOADERS:
            section=LoaderSection(key,title,self);section.requested.connect(self.request);section.chosen.connect(self.choose)
            self.sections[key]=section;layout.addWidget(section)
        layout.addStretch(1)
        self.selection_note=CaptionLabel('不选择加载器时安装原版游戏',self);self.selection_note.setAlignment(Qt.AlignCenter);layout.addWidget(self.selection_note)
        self.start_button=PrimaryPushButton(FluentIcon.DOWNLOAD,'开始下载',self);self.start_button.setMinimumSize(168,44);self.start_button.clicked.connect(self.start_install)
        layout.addWidget(self.start_button,0,Qt.AlignHCenter)
        self.query_timer=QTimer(self);self.query_timer.setSingleShot(True);self.query_timer.timeout.connect(self.pump)
        self.install_timer=QTimer(self);self.install_timer.setSingleShot(True);self.install_timer.timeout.connect(self.launch_install)
    def show_for(self,entry):
        if self._starting:return
        self.back_button.setEnabled(True)
        for section in self.sections.values():section.setEnabled(True)
        self.entry=dict(entry);self.revision+=1;self.selection=None;self._starting=False;self._querying=True
        self.version_name.setText(entry['id']);self.selection_note.setText('不选择加载器时安装原版游戏');self.start_button.setText('开始下载');self.start_button.setEnabled(True)
        self.pending.clear()
        for key,section in self.sections.items():
            section.waiting()
            if (entry['id'],key) in self.cache:section.result(self.cache[entry['id'],key])
            else:self.pending.append(key)
        self.query_timer.start(120)
    def showEvent(self,event):
        super().showEvent(event)
        if self.entry and not self._starting:self._querying=True;self.query_timer.start(120)
    def hideEvent(self,event):
        self._querying=False;self.query_timer.stop();super().hideEvent(event)
    def go_back(self):
        self._querying=False;self.query_timer.stop();self.back()
    def request(self,key,force=False):
        if self._starting or not self.entry:return
        identity=(self.entry['id'],key)
        if self._active_key==identity:return
        if identity in self.cache and not force:return
        if force:self.cache.pop(identity,None)
        self.pending=deque(k for k in self.pending if k!=key);self.pending.appendleft(key)
        self.sections[key].status.setText('正在查询...');self._querying=True;self.query_timer.start(0)
    def pump(self):
        if not self._querying or not self.isVisible() or not self.pending:return
        if self.controller.worker is not None:self.query_timer.start(200);return
        key=self.pending.popleft();identity=(self.entry['id'],key);revision=self.revision;section=self.sections[key];self._active_key=identity
        payload=dict(task='optifine_list',game=identity[0]) if key=='optifine' else dict(task='loaders',version=identity[0],loader=key)
        received=[]
        def loaded(entries):
            self.cache[identity]=entries;received.append(True)
            if revision==self.revision:
                section.result(entries)
                if self.selection and self.selection[0]==key:self.choose(key,self.selection[1] if self.selection[1] in entries else None)
        self.controller.run_task(payload,loaded,'查询 '+key+' 兼容版本')
        worker=self.controller.worker
        def finished(*_):
            if self._active_key==identity:self._active_key=None
            if revision==self.revision and not received:section.error()
            if self._querying:self.query_timer.start(80)
        if worker is None:finished();return
        worker.finished.connect(finished)
        worker.errorOccurred.connect(lambda error:finished() if error==QProcess.FailedToStart else None)
    def choose(self,key,value):
        if self._starting:return
        if value is not None and value not in self.sections[key].entries:return
        self.selection=(key,value) if value is not None else None
        for name,section in self.sections.items():section.set_selected(value if name==key else None)
        self.selection_note.setText('已选择 '+dict(self.LOADERS)[key]+'；其他加载器不同时安装' if value is not None else '不选择加载器时安装原版游戏')
    def start_install(self):
        if not self.entry or self._starting:return
        self._starting=True;self._querying=False;self.query_timer.stop();self.start_button.setEnabled(False);self.back_button.setEnabled(False)
        for section in self.sections.values():section.setEnabled(False)
        key,value=self.selection if self.selection else ('vanilla',None)
        self._install_payload=dict(task='optifine_install',root=str(self.controller.cfg.root),item=value,java=self.controller.cfg.data['java']) if key=='optifine' else dict(task='install',root=str(self.controller.cfg.root),version=self.entry['id'],loader=key,loader_version=value or '',java=self.controller.cfg.data['java'])
        self.launch_install()
    def launch_install(self):
        if self.controller.worker is not None:
            self.start_button.setText('等待当前任务结束...');self.install_timer.start(200);return
        self.start_button.setText('正在下载...')
        def installed(result):self.go_back();self.controller.installed(result)
        version = self.entry['id']
        title = f'Minecraft {version} 下载' if not self.selection else f'{version} 安装'
        self.controller.run_task(self._install_payload, installed, title)
        worker=self.controller.worker
        def finished(*_):
            self._starting=False;self.start_button.setText('开始下载');self.start_button.setEnabled(True);self.back_button.setEnabled(True)
            for section in self.sections.values():section.setEnabled(True)
        if worker is None:finished();return
        worker.finished.connect(finished);worker.errorOccurred.connect(lambda error:finished() if error==QProcess.FailedToStart else None)
