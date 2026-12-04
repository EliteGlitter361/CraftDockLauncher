"""Reference-led layouts composed from native Fluent cards and controls."""
from pathlib import Path
from PySide6.QtCore import Qt,QTimer,QSize,QProcess
from PySide6.QtWidgets import QWidget,QVBoxLayout,QHBoxLayout,QFormLayout,QListWidgetItem,QButtonGroup,QSizePolicy
from .page_transitions import TransitionStack
from .qt_image_backend import install_qt_image_backend
install_qt_image_backend()
from qfluentwidgets import SimpleCardWidget,SimpleExpandGroupSettingCard,FluentIcon,BodyLabel,SubtitleLabel,CaptionLabel,ListWidget,LineEdit,PushButton,PrimaryPushButton,MessageBoxBase,Slider,RadioButton,SearchLineEdit,CheckBox,ComboBox
from .fluent_components import SurfaceCard,StableExpandGroupCard
from .game_art import game_art,game_icon
from . import ui

APRIL_IDS={'15w14a','1.rv-pre1','3d shareware v1.34','20w14infinite','20w14∞','22w13oneblockatatime','23w13a_or_b','24w14potato','25w14craftmine','2.0_red','2.0_blue','2.0_purple'}

def version_group(entry):
    if entry['id'].lower() in APRIL_IDS:return 'april'
    return 'release' if entry['type']=='release' else 'old' if entry['type'].startswith('old') else 'snapshot'


def card(title):
    panel=SurfaceCard();layout=QVBoxLayout(panel);layout.setContentsMargins(20,17,20,17);layout.setSpacing(14)
    heading=SubtitleLabel(title);heading.setTextColor('#325b79','#e0edf8');layout.addWidget(heading)
    return panel,layout


def retain_page(controller,index,page):
    old=controller.stack.widget(index);controller.stack.removeWidget(old);old.setParent(controller);old.hide()
    if not hasattr(controller,'retained_pages'):controller.retained_pages=[]
    controller.retained_pages.append(old);controller.stack.insertWidget(index,page)


class InstallVersionDialog(MessageBoxBase):
    def __init__(self,controller,parent):
        super().__init__(parent);self.controller=controller
        self.title=SubtitleLabel('安装 Minecraft');self.title.setWordWrap(True)
        self.viewLayout.addWidget(self.title)
        self.viewLayout.addWidget(BodyLabel('自动下载游戏本体、运行库、原生库、资源及对应 Java。'))
        form=QFormLayout();form.setVerticalSpacing(12)
        form.addRow('加载器',controller.loader);form.addRow('加载器版本',controller.loader_version)
        self.viewLayout.addLayout(form)
        self.loader_status=CaptionLabel('更改加载器后自动查询兼容版本');self.loader_status.setWordWrap(True);self.viewLayout.addWidget(self.loader_status)
        self.query_button=PushButton('刷新加载器版本');self.query_button.clicked.connect(lambda:self.request_loaders(True));self.viewLayout.addWidget(self.query_button)
        self.query_timer=QTimer(self);self.query_timer.setSingleShot(True);self.query_timer.timeout.connect(self.request_loaders)
        self._attempted=None;self._active_worker=None
        controller.loader.currentIndexChanged.connect(self.schedule_query)
        controller.download_list.currentItemChanged.connect(self.schedule_query)
        self.yesButton.setText('安装');self.cancelButton.setText('取消')
        self.yesButton.clicked.connect(controller.install_selected)
        self.widget.setMinimumWidth(460)


    def selection_key(self):
        item=self.controller.download_list.currentItem()
        return (item.data(Qt.UserRole),self.controller.loader.currentData()) if item else None

    def showEvent(self,event):
        super().showEvent(event);self.schedule_query()

    def hideEvent(self,event):
        self.query_timer.stop();super().hideEvent(event)

    def schedule_query(self,*args):
        if not self.isVisible():return
        self.yesButton.setEnabled(False)
        self.query_timer.start(120)

    def request_loaders(self,force=False):
        if not self.isVisible():return
        key=self.selection_key()
        if key is None:
            self.loader_status.setText('请先选择 Minecraft 版本');self.yesButton.setEnabled(False);return
        if key[1]=='vanilla':
            self.controller.loader_version.setEnabled(False);self.yesButton.setEnabled(True)
            self.loader_status.setText('原版游戏无需安装模组加载器');return
        self.controller.loader_version.setEnabled(True)
        if not force and getattr(self.controller,'_loader_versions_key',None)==key:
            self.update_query_status(key);return
        if self.controller.worker is not None:
            self.loader_status.setText('等待当前任务结束后自动查询...');self.yesButton.setEnabled(False)
            self.query_timer.start(250);return
        if not force and self._attempted==key:
            self.update_query_status(key);return
        self._attempted=key;self.loader_status.setText('正在查询兼容的加载器版本...');self.yesButton.setEnabled(False)
        self.controller.fetch_loaders()
        worker=self.controller.worker;self._active_worker=worker
        if worker is None:self.update_query_status(key);return
        def finished(*_):
            if self._active_worker is not worker:return
            self._active_worker=None
            if self.selection_key()!=key:
                self.schedule_query();return
            self.update_query_status(key)
        worker.finished.connect(finished)
        if hasattr(worker,'errorOccurred'):worker.errorOccurred.connect(lambda error:finished() if error==QProcess.FailedToStart else None)

    def update_query_status(self,key):
        if not self.isVisible():return
        count=self.controller.loader_version.count()-1
        ready=getattr(self.controller,'_loader_versions_key',None)==key
        self.yesButton.setEnabled(ready and count>0)
        self.loader_status.setText(('已找到 '+str(count)+' 个兼容版本，默认自动选择最新版本') if ready and count else '此 Minecraft 版本没有兼容的加载器版本' if ready else '查询未完成，可点击“刷新加载器版本”重试')


class VersionCatalog(QWidget):
    def __init__(self,controller):
        super().__init__();self.controller=controller;self.auto_fetch=True;self.requested=False;self.groups={};self.install_dialog=None;self.installation_page=None
        self.outer_layout=QVBoxLayout(self);self.outer_layout.setContentsMargins(0,0,0,0)
        self.page_stack=TransitionStack(self);self.outer_layout.addWidget(self.page_stack);self.catalog_body=QWidget(self);self.page_stack.addWidget(self.catalog_body)
        self.layout=QVBoxLayout(self.catalog_body);self.layout.setContentsMargins(26,26,26,22);self.layout.setSpacing(16);self.layout.setAlignment(Qt.AlignTop)
        row=QHBoxLayout();self.query=SearchLineEdit();self.query.setPlaceholderText('筛选 Minecraft 版本');self.query.textChanged.connect(lambda _:self.populate(controller.manifest))
        refresh=PushButton('刷新版本');refresh.clicked.connect(controller.fetch_manifest);row.addWidget(self.query,1);row.addWidget(refresh);self.layout.addLayout(row)
        self.holder=QWidget();self.holder.setSizePolicy(QSizePolicy.Preferred,QSizePolicy.Maximum);self.items_layout=QVBoxLayout(self.holder);self.items_layout.setContentsMargins(0,0,0,0);self.items_layout.setSpacing(16);self.items_layout.setAlignment(Qt.AlignTop);self.layout.addWidget(self.holder)
        self.layout.addStretch()
        original=controller.manifest_loaded
        def loaded(entries):original(entries);self.populate(entries)
        controller.manifest_loaded=loaded
        self.populate(controller.manifest)

    def ensure_loaded(self):
        if self.auto_fetch and not self.requested and not self.controller.manifest and self.controller.worker is None:
            self.requested=True;self.controller.fetch_manifest()

    def populate(self,entries):
        while self.items_layout.count():
            item=self.items_layout.takeAt(0)
            if item.widget():item.widget().hide();item.widget().deleteLater()
        self.groups={};self.version_lists={}
        query=self.query.text().strip().lower();filtered=[e for e in entries if query in e['id'].lower()]
        latest,latest_layout=card('最新版本')
        latest.setSizePolicy(QSizePolicy.Preferred,QSizePolicy.Fixed)
        for kind,title in [('release','最新正式版'),('snapshot','最新预览版')]:
            entry=next((e for e in entries if version_group(e)==kind),None)
            if entry:
                row=QHBoxLayout();row.addWidget(game_art('grass-block' if kind=='release' else 'crafting-table',38));text=QVBoxLayout();text.setSpacing(3);text.addWidget(BodyLabel(entry['id']));text.addWidget(CaptionLabel(title+'  ·  '+entry.get('releaseTime','')[:10]));row.addLayout(text,1)
                button=PushButton('选择');button.clicked.connect(lambda checked=False,e=entry:self.select(e));row.addWidget(button);latest_layout.addLayout(row)
        self.items_layout.addWidget(latest)
        for key,title in [('release','正式版'),('snapshot','预览版'),('old','远古版'),('april','愚人节版')]:
            matches=[e for e in filtered if version_group(e)==key]
            group=StableExpandGroupCard(FluentIcon.GAME,title+'  ·  '+str(len(matches)))
            listing=ListWidget(group);listing.setIconSize(QSize(28,28));listing.setFixedHeight(min(360,max(62,len(matches)*42)))
            for entry in matches:
                item=QListWidgetItem(game_icon('grass-block' if key=='release' else 'crafting-table'),entry['id']+'    '+entry.get('releaseTime','')[:10]);item.setData(Qt.UserRole,entry);listing.addItem(item)
            listing.itemClicked.connect(lambda item:self.select(item.data(Qt.UserRole)))
            if not matches:listing.hide();group.viewLayout.addWidget(CaptionLabel('此分类暂无匹配版本'))
            else:group.viewLayout.addWidget(listing)
            self.groups[key]=group;self.version_lists[key]=listing;self.items_layout.addWidget(group)

    def select(self,entry):
        self.controller.download_filter.setCurrentIndex(self.controller.download_filter.findData('all'))
        self.controller.download_query.clear();self.controller.filter_manifest()
        for index in range(self.controller.download_list.count()):
            if self.controller.download_list.item(index).data(Qt.UserRole)==entry['id']:
                self.controller.download_list.setCurrentRow(index);break
        if self.installation_page is None:
            from .installer_page import VersionInstallPage
            self.installation_page=VersionInstallPage(self.controller,self.show_catalog,self);self.installation_page.hide();self.page_stack.addWidget(self.installation_page)
        self.setMinimumHeight(0)
        self.installation_page.show_for(entry)
        self.outer_layout.activate()
        self.page_stack.box.activate()
        self.reset_scroll()
        self.page_stack.setCurrentWidget(self.installation_page)
        self.updateGeometry()

    def reset_scroll(self):
        parent=self.parentWidget()
        if parent is not None and hasattr(parent.parentWidget(),'verticalScrollBar'):parent.parentWidget().verticalScrollBar().setValue(0)

    def show_catalog(self):
        self.setMinimumHeight(0);self.page_stack.setCurrentWidget(self.catalog_body,isBack=True);self.outer_layout.activate();self.updateGeometry();self.reset_scroll()


def rebuild_settings(controller):
    page=QWidget();layout=QVBoxLayout(page);layout.setContentsMargins(26,26,26,24);layout.setSpacing(16)
    fields={}
    for key,text in [('auto_memory','自动配置'),('fullscreen','全屏启动')]:
        w=CheckBox(text);w.setChecked(bool(controller.cfg.data[key]));fields[key]=w
    fields['window_title']=LineEdit();fields['window_title'].setText(controller.cfg.data['window_title']);fields['window_title'].setPlaceholderText('默认')
    for key,values in [('visibility',[('游戏启动后保持不变','keep'),('最小化','minimize'),('隐藏，退出后显示','hide'),('隐藏，退出后关闭','exit_after')]),('priority',[('中（平衡）','normal'),('高','high'),('低','low')])]:
        w=ComboBox()
        for text,value in values:w.addItem(text,userData=value)
        w.setCurrentIndex(max(0,w.findData(controller.cfg.data[key])));fields[key]=w
    controller.reference_start_fields=fields
    options,ol=card('启动选项');form=QFormLayout();form.setVerticalSpacing(13)
    form.addRow('默认版本隔离',controller.isolated)
    for key,title in [('window_title','游戏窗口标题'),('visibility','启动器可见性'),('priority','进程优先级')]:form.addRow(title,fields[key])
    size=QWidget();size.setLayout(ui.row(controller.width_edit,'×',controller.height_edit));form.addRow('游戏窗口大小',size)
    form.addRow('',fields['fullscreen']);ol.addLayout(form);layout.addWidget(options)
    memory,ml=card('内存分配');auto=fields['auto_memory'];auto.setText('自动配置')
    row=QHBoxLayout();auto.setParent(page);auto.hide();automatic=RadioButton('自动配置');manual=RadioButton('自定义');group=QButtonGroup(page);group.addButton(automatic);group.addButton(manual);automatic.setChecked(auto.isChecked());manual.setChecked(not auto.isChecked());automatic.toggled.connect(auto.setChecked);row.addWidget(automatic);row.addWidget(manual);row.addStretch();row.addWidget(controller.memory);ml.addLayout(row)
    slider=Slider(Qt.Horizontal);slider.setRange(512,65536);slider.setSingleStep(512);slider.setValue(controller.memory.value());slider.valueChanged.connect(controller.memory.setValue);controller.memory.valueChanged.connect(slider.setValue)
    def enabled(checked):controller.memory.setEnabled(not checked);slider.setEnabled(not checked)
    auto.toggled.connect(enabled);enabled(auto.isChecked());ml.addWidget(slider);ml.addWidget(CaptionLabel('自动模式会根据可用内存和模组数量决定分配值。'));layout.addWidget(memory)
    runtime,rl=card('Java 与游戏目录');f=QFormLayout();f.setVerticalSpacing(12)
    root=QWidget();root.setLayout(ui.row(controller.root_edit,ui.button('选择',controller.pick_root)));f.addRow('游戏目录',root)
    java=QWidget();java.setLayout(ui.row(controller.java_edit,ui.button('选择',controller.pick_java),ui.button('扫描',controller.scan_java)));f.addRow('Java 路径',java)
    f.addRow('JVM 参数',controller.jvm_edit);rl.addLayout(f);layout.addWidget(runtime)
    account,al=card('微软登录配置');f=QFormLayout();f.addRow('Client ID',controller.client_id);f.addRow('重定向 URI',controller.redirect);al.addLayout(f);layout.addWidget(account)
    def save():
        if not controller.guard_idle():return
        if not Path(controller.root_edit.text().strip()).is_absolute():return controller.show_error('游戏目录必须是绝对路径')
        controller.cfg.data.update(root=controller.root_edit.text().strip(),java=controller.java_edit.text().strip(),jvm=controller.jvm_edit.text().strip(),memory=controller.memory.value(),width=controller.width_edit.value(),height=controller.height_edit.value(),isolated=controller.isolated.isChecked(),client_id=controller.client_id.text().strip(),redirect=controller.redirect.text().strip())
        for key in ['window_title','visibility','priority','fullscreen','auto_memory']:
            w=fields[key];controller.cfg.data[key]=w.isChecked() if hasattr(w,'isChecked') else w.currentData() if hasattr(w,'currentData') else w.text().strip()
        controller.cfg.save();controller.refresh_local();controller.load_advanced();controller.info('启动设置已保存')
    controller.save_start_settings=save
    controller.memory_auto_radio=automatic;controller.memory_manual_radio=manual
    layout.addWidget(ui.button('保存启动设置',save,True));layout.addStretch();retain_page(controller,6,page)


HELP_TOPICS=[('指南',[('首次启动','添加账号，然后在下载页选择 Minecraft 版本。安装过程自动补齐 Java 和游戏依赖。'),('整合包安装','在整合包分类下载，或点击“安装已有整合包”导入 mrpack / zip。每个包使用独立实例。'),('资源安装','选择与当前游戏兼容的版本。数据包需要有效存档，光影需要 Iris 或 OptiFine。')]),('Minecraft',[('版本与加载器','原版不直接加载模组。Fabric、Forge、NeoForge、Quilt 需要对应版本的模组。'),('游戏日志','出现崩溃时进入“日志与诊断”，读取 latest.log 或崩溃报告。')]),('百科',[('内存与 Java','内存分配使用 MB。自动分配会保留系统可用空间；Java 版本应与 Minecraft 版本匹配。')]),('启动器',[('国内下载源','在设置的下载与网络页选择镜像优先。认证请求不会交给资源镜像。'),('备份与实例','游戏目录切换不会自动移动存档。修改游戏前可在版本管理中备份。')]),('个性化',[('背景与主页','个性化页可选本地图片和主题色；主页与维护页可修改主页内容。')])]


class HelpPage(QWidget):
    def __init__(self):
        super().__init__();layout=QVBoxLayout(self);layout.setContentsMargins(26,26,26,24);layout.setSpacing(16);layout.setAlignment(Qt.AlignTop)
        self.search=SearchLineEdit();self.search.setPlaceholderText('搜索帮助');layout.addWidget(self.search);self.cards=[]
        for group,topics in HELP_TOPICS:
            card=StableExpandGroupCard(FluentIcon.HELP,group)
            for title,content in topics:
                panel=QWidget();row=QHBoxLayout(panel);row.setContentsMargins(18,12,18,12);row.addWidget(game_art('crafting-table' if group=='指南' else 'grass-block',34));box=QVBoxLayout();box.setContentsMargins(0,0,0,0);row.addLayout(box,1);box.addWidget(BodyLabel(title));text=CaptionLabel(content);text.setWordWrap(True);box.addWidget(text);card.viewLayout.addWidget(panel)
            self.cards.append((card,group+' '+str(topics)));layout.addWidget(card)
        self.cards[0][0].setExpand(True);layout.addStretch()
        self.search.textChanged.connect(self.filter)
    def filter(self,text):
        for panel,content in self.cards:
            visible=text.lower() in content.lower();panel.setVisible(visible)
            if text and visible:panel.setExpand(True)


def more_pages(controller):
    help_page=HelpPage();about=QWidget();layout=QVBoxLayout(about);layout.setContentsMargins(26,26,26,24)
    box,bl=card('CraftDock');bl.addWidget(BodyLabel('Python 3.13 · PySide6 · QFluentWidgets'))
    note=CaptionLabel('独立实现的 Minecraft Java 启动器。布局参考 PCL；PCL 原项目作者为龙腾猫跃及贡献者。第三方组件和许可随源码提供。');note.setWordWrap(True);bl.addWidget(note)
    for title,name in [('使用说明','README.md'),('第三方许可','THIRD_PARTY_NOTICES.md'),('功能对照','PCL_SOURCE_AUDIT.md')]:
        path=Path(__file__).resolve().parents[1]/name
        button=PushButton(title);button.clicked.connect(lambda checked=False,p=path:ui.QDesktopServices.openUrl(ui.QUrl.fromLocalFile(str(p))));bl.addWidget(button)
    layout.addWidget(box);layout.addStretch()
    tools=QWidget();layout=QVBoxLayout(tools);layout.setContentsMargins(26,26,26,24);layout.setSpacing(16)
    for title,actions in [('游戏维护',[('检测 Java',controller.scan_java),('补全游戏依赖',controller.repair),('检查依赖清单',controller.audit_dependencies)]),('存档与整合包',[('备份存档和配置',controller.backup),('恢复备份',controller.restore),('导入整合包',controller.import_pack)]),('排查问题',[('日志与诊断',lambda:controller.navigate(7)),('导出日志用于反馈',controller.export_logs)])]:
        box,bl=card(title)
        for text,fn in actions:bl.addWidget(ui.button(text,fn))
        layout.addWidget(box)
    layout.addStretch();return [help_page,about,tools]
