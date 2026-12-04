"""In-page resource metadata and exact downloadable file selection."""
import re
from urllib.parse import urlencode
from PySide6.QtCore import Qt,QTimer,QSize,QUrl
from PySide6.QtWidgets import QWidget,QVBoxLayout,QHBoxLayout,QScrollArea,QListWidgetItem,QSizePolicy
from PySide6.QtGui import QDesktopServices
from .qt_image_backend import install_qt_image_backend
install_qt_image_backend()
from qfluentwidgets import BodyLabel,CaptionLabel,PushButton,PrimaryPushButton,ImageLabel,SegmentedWidget,ListWidget,ComboBox,SmoothScrollArea
from .resource_names import resource_name
from .fluent_components import SurfaceCard,StableExpandGroupCard
from .resource_controls import TaskLoadingView
from .resource_targets import locate

LOADER_NAMES={'forge':'Forge','neoforge':'NeoForge','fabric':'Fabric','quilt':'Quilt','liteloader':'LiteLoader','':'通用'}

def game_sort(value):return tuple(int(v) if v.isdigit() else v for v in re.split(r'(\d+)',value))

class ResourceDetailPage(QWidget):
    def __init__(self,browser,hit,back,parent=None):
        super().__init__(parent);self.browser=browser;self.hit=dict(hit);self.back=back;self.kind=browser.kind;self.revision=0;self.files=[];self.games=set();self.groups={};self.loading_state=False
        filters=hit.get('_filters',{});self.game=filters.get('game','');self.loader=filters.get('loader','') if self.kind=='mod' else '';self.preferred_loader=filters.get('loader','');self.next_offset=None
        layout=QVBoxLayout(self);layout.setContentsMargins(24,22,24,22);layout.setSpacing(16)
        header=SurfaceCard(self);body=QVBoxLayout(header);body.setContentsMargins(20,18,20,18);body.setSpacing(14)
        row=QHBoxLayout();self.cover=ImageLabel(header);self.cover.setFixedSize(58,58);self.cover.setBorderRadius(6,6,6,6);row.addWidget(self.cover)
        info=QVBoxLayout();name=BodyLabel(resource_name(hit),header);name.setWordWrap(True);info.addWidget(name)
        summary=CaptionLabel(hit.get('description',''),header);summary.setWordWrap(True);info.addWidget(summary)
        from .download_views import resource_metadata
        metadata=CaptionLabel('  ·  '.join(value for value in resource_metadata(hit) if value),header);metadata.setWordWrap(True);info.addWidget(metadata);row.addLayout(info,1);body.addLayout(row)
        actions=QHBoxLayout();website=PushButton('转到 '+('Modrinth' if hit['platform']=='modrinth' else 'CurseForge'),header);website.clicked.connect(browser.open_resource);actions.addWidget(website)
        wiki=PushButton('转到 MC 百科',header);wiki.clicked.connect(lambda:QDesktopServices.openUrl(QUrl(self.hit.get('mcmod_url') or 'https://search.mcmod.cn/s?'+urlencode({'key':self.hit.get('title','')}))));actions.addWidget(wiki)
        copy=PushButton('复制名称',header);copy.clicked.connect(self.copy_name);actions.addWidget(copy);actions.addStretch();body.addLayout(actions);layout.addWidget(header)
        tabs=SurfaceCard(self);tabs_layout=QHBoxLayout(tabs);tabs_layout.setContentsMargins(12,6,12,6)
        self.tabs_scroll=SmoothScrollArea(tabs);self.tabs_scroll.enableTransparentBackground();self.tabs_scroll.setFixedHeight(46);self.tabs_scroll.setFrameShape(QScrollArea.NoFrame);self.tabs_scroll.setStyleSheet('QScrollArea,QScrollArea>QWidget>QWidget {background:transparent;}');self.tabs_scroll.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.pivot=SegmentedWidget();self.pivot.slideAni.valueChanged.connect(lambda value:self.pivot.update());self.tabs_scroll.setWidget(self.pivot);tabs_layout.addWidget(self.tabs_scroll,1)
        self.loader_filter=ComboBox(tabs);self.loader_filter.addItem('任意 Mod 加载器',userData='')
        for key,name in LOADER_NAMES.items():
            if key:self.loader_filter.addItem(name,userData=key)
        self.loader_filter.setCurrentIndex(max(0,self.loader_filter.findData(self.loader)));self.loader_filter.currentIndexChanged.connect(self.loader_changed);self.loader_filter.setVisible(self.kind=='mod');tabs_layout.addWidget(self.loader_filter)
        layout.addWidget(tabs);self.target_note=CaptionLabel('',self);self.target_note.setWordWrap(True);layout.addWidget(self.target_note);self.target_note.hide()
        self.loading=TaskLoadingView(parent=self);layout.addWidget(self.loading);self.loading.hide()
        self.failure=CaptionLabel('',self);self.failure.setWordWrap(True);layout.addWidget(self.failure);self.failure.hide()
        self.cards_widget=QWidget(self);self.cards=QVBoxLayout(self.cards_widget);self.cards.setContentsMargins(0,0,0,0);self.cards.setSpacing(14);self.cards.setAlignment(Qt.AlignTop);layout.addWidget(self.cards_widget)
        self.more=PushButton('加载更多文件',self);self.more.clicked.connect(lambda:self.fetch(True));layout.addWidget(self.more,0,Qt.AlignHCenter);self.more.hide();layout.addStretch()
        self.retry=PushButton('重新读取',self);self.retry.clicked.connect(lambda:self.fetch());layout.addWidget(self.retry,0,Qt.AlignHCenter);self.retry.hide()
        browser.images.ready.connect(self.update_cover);self.update_cover();self.build_tabs()
    def copy_name(self):
        from PySide6.QtWidgets import QApplication
        QApplication.clipboard().setText(resource_name(self.hit))
    def update_cover(self,*args):
        for url in [self.hit.get('icon_url',''),*self.hit.get('icon_urls',[])]:
            pixmap=self.browser.images.pixmap(url)
            if pixmap is not None:self.cover.setImage(pixmap);self.cover.setScaledSize(QSize(58,58));return
    def build_tabs(self):
        self.pivot.clear();values=['',*sorted(self.games|({self.game} if self.game else set()),key=game_sort,reverse=True)]
        for value in values:self.pivot.addItem(value or 'all',value or '全部',onClick=lambda checked=False,v=value:self.change_game(v))
        self.pivot.setCurrentItem(self.game or 'all');self.pivot.adjustSize()
        QTimer.singleShot(0,self.scroll_current_tab)
    def scroll_current_tab(self):
        if self.pivot.currentItem() is not None:self.tabs_scroll.ensureWidgetVisible(self.pivot.currentItem())
    def change_game(self,value):
        if value==self.game:return
        self.game=value;self.fetch()
    def loader_changed(self,*args):self.loader=self.loader_filter.currentData();self.fetch()
    def fetch(self,append=False):
        self.revision+=1;revision=self.revision;offset=self.next_offset if append else 0
        if append and offset is None:return
        self.loading_state=True;self.loading.start();self.loading.show();self.cards_widget.setVisible(append);self.failure.hide();self.retry.hide();self.more.hide()
        def dispatch():
            if revision!=self.revision or getattr(self,'_pending_dispatch',None) is not dispatch:return
            if not self.isVisible():return
            controller=self.browser.controller
            if controller.worker is not None:QTimer.singleShot(180,dispatch);return
            def loaded(result):
                if revision!=self.revision:return
                self.loading_state=False;self.loading.hide();self.loading.stop();self.files=(self.files if append else [])+result['files'];self.games.update(result.get('games',[]));self.next_offset=result.get('next_offset');self.build_tabs();self.populate()
            payload=dict(task='resource_details',project=self.hit['project_id'],platform=self.hit['platform'],kind=self.kind,game=self.game,loader=self.loader,offset=offset)
            self._pending_dispatch=None
            self.browser.run_task(payload,loaded,'读取资源版本文件')
            worker=controller.worker
            def finished(*_):
                if revision!=self.revision or not self.loading_state:return
                self.loading_state=False;self.loading.hide();self.failure.setText('资源文件读取失败，请检查网络后重试。');self.failure.show();self.retry.show()
            if worker is not None:
                worker.finished.connect(finished)
                if hasattr(worker,'errorOccurred'):worker.errorOccurred.connect(lambda error:finished())
        self._pending_dispatch=dispatch
        QTimer.singleShot(0,dispatch)
    def populate(self):
        while self.cards.count():
            item=self.cards.takeAt(0)
            if item.widget():item.widget().hide();item.widget().deleteLater()
        self.groups={};grouped={}
        for file in self.files:
            games=[self.game] if self.game else file.get('games',[]) or ['未标注版本']
            if self.game and self.game not in file.get('games',[]):continue
            loaders=[self.loader] if self.loader else file.get('loaders',[]) or ['']
            for game in games:
                for loader in loaders:
                    if self.loader and self.loader not in file.get('loaders',[]):continue
                    grouped.setdefault((game,loader,file.get('phase','release')),[]).append(file)
        ordered=sorted(grouped.items(),key=lambda item:(item[0][2]!='release',item[0][1]))
        ordered.sort(key=lambda item:game_sort(item[0][0]),reverse=True)
        for (game,loader,phase),files in ordered:
            files=sorted(files,key=lambda file:file.get('date') or '',reverse=True)
            title=(LOADER_NAMES.get(loader,loader)+' '+game+(' 预览版' if phase!='release' else '')).strip()
            group=StableExpandGroupCard('',title,parent=self.cards_widget);listing=ListWidget(group);listing.setFixedHeight(min(330,max(65,len(files)*65)))
            for file in files:
                label=file['name']+'\n'+file.get('date','')[:10]+'  ·  '+file.get('filename','')
                item=QListWidgetItem(label);item.setData(Qt.UserRole,(file,game,loader));item.setSizeHint(QSize(220,62));listing.addItem(item)
                target=locate(self.browser.cfg,file,self.kind) if hasattr(self.browser.controller,'cfg') and self.kind!='modpack' else None
                item.setToolTip('点击下载到：'+target['destination'] if target else '点击下载此文件并导入整合包')
                if not file.get('available',True):item.setFlags(item.flags()&~Qt.ItemIsEnabled);item.setToolTip('作者限制第三方下载，请转到项目网页获取。')
            listing.itemClicked.connect(lambda item:self.download(*item.data(Qt.UserRole)));group.viewLayout.addWidget(listing);self.cards.addWidget(group);self.groups[game,loader,phase]=group
        self.cards_widget.show();self.more.setVisible(self.next_offset is not None)
        if not grouped:self.failure.setText('所选版本与加载器下没有可下载文件。可切换“全部”或其他加载器。');self.failure.show()
        # The current game/loader was selected before the API request, so its
        # matching group opens immediately even when older files are paginated.
        if self.game:
            first=next((group for (game,loader,phase),group in self.groups.items() if loader==self.preferred_loader and phase=='release'),next(iter(self.groups.values()),None))
            if first:first.setExpand(True)
        self.setMinimumHeight(0);self.cards_widget.setMinimumHeight(0);self.updateGeometry()
    def download(self,file,game,loader):
        if not file.get('available',True):return
        self.browser.download_version(file,game,loader,self.target_note)
    def leave(self):self.revision+=1;self.loading_state=False;self.loading.stop();self.back()

    def showEvent(self,event):
        super().showEvent(event)
        dispatch=getattr(self,'_pending_dispatch',None)
        if dispatch:QTimer.singleShot(0,dispatch)
