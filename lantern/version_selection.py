"""Folder-first local version selection using Fluent lists and expand cards."""
import os
from pathlib import Path
from shiboken6 import isValid
from PySide6.QtCore import Qt,QSize,QTimer
from PySide6.QtWidgets import QWidget,QHBoxLayout,QVBoxLayout,QListWidgetItem,QSizePolicy
from .fluent_dialogs import FluentFileDialog as QFileDialog
from .qt_image_backend import install_qt_image_backend
install_qt_image_backend()
from qfluentwidgets import ListWidget,BodyLabel,CaptionLabel,PushButton,SmoothScrollArea,FluentIcon
from .core import installed_versions,resolve_version
from .resource_targets import installed_loaders
from .fluent_components import StableExpandGroupCard
from .game_art import game_icon
from .page_transitions import TransitionStack

class VersionSelectionPage(QWidget):
    def __init__(self,controller):
        super().__init__();self.controller=controller;self.groups={};self.generation=0;self.folder=Path(controller.cfg.data.get('resource_target_root') or controller.cfg.root)
        self.settings_page=None;outer=QVBoxLayout(self);outer.setContentsMargins(0,0,0,0);self.pages=TransitionStack(self);outer.addWidget(self.pages);self.selection_body=QWidget(self);self.pages.addWidget(self.selection_body);self.return_index=0
        layout=QHBoxLayout(self.selection_body);layout.setContentsMargins(0,0,0,0);layout.setSpacing(0)
        rail=QWidget(self);rail.setFixedWidth(286);rail.setObjectName('folderRail');rail.setAttribute(Qt.WA_StyledBackground);rail.setStyleSheet('QWidget#folderRail { background:#fcfdff; border-right:1px solid #d5e1f0; }')
        left=QVBoxLayout(rail);left.setContentsMargins(12,18,12,16);left.setSpacing(12)
        left.addWidget(CaptionLabel('文件夹列表',rail));self.folder_list=ListWidget(rail);self.folder_list.setWordWrap(False);left.addWidget(self.folder_list,1)
        left.addWidget(CaptionLabel('添加或导入',rail));add=PushButton(FluentIcon.ADD,'添加已有文件夹',rail);add.clicked.connect(self.add_folder);left.addWidget(add)
        pack=PushButton(FluentIcon.FOLDER,'导入整合包',rail);pack.clicked.connect(controller.import_pack);left.addWidget(pack)
        layout.addWidget(rail)
        self.scroll=SmoothScrollArea(self);self.scroll.setWidgetResizable(True);self.scroll.enableTransparentBackground();self.scroll.setFrameShape(SmoothScrollArea.NoFrame)
        self.content=QWidget();self.cards=QVBoxLayout(self.content);self.cards.setContentsMargins(26,26,26,24);self.cards.setSpacing(16);self.cards.setAlignment(Qt.AlignTop);self.scroll.setWidget(self.content);layout.addWidget(self.scroll,1)
        self.folder_list.itemClicked.connect(self.choose_folder)
        previous_roots=controller.refresh_roots
        def roots():previous_roots();self.refresh()
        controller.refresh_roots=roots
        previous_local=controller.refresh_local
        def local():previous_local();self.refresh_versions()
        controller.refresh_local=local
        self.refresh()
    def refresh(self):
        paths=[str(self.controller.cfg.root),*self.controller.cfg.data.get('game_roots',[])]
        official=Path(os.environ.get('APPDATA',str(Path.home())))/'.minecraft'
        if (official/'versions').is_dir():paths.append(str(official))
        paths=list(dict.fromkeys(str(Path(p).absolute()) for p in paths))
        if str(self.folder.absolute()) not in paths:self.folder=self.controller.cfg.root
        self.folder_list.clear()
        for path in paths:
            title='当前文件夹' if Path(path)==self.controller.cfg.root else '官方启动器文件夹' if Path(path)==official else Path(path).parent.name if Path(path).name=='.minecraft' else Path(path).name
            item=QListWidgetItem(title+'\n'+path);item.setData(Qt.UserRole,path);item.setSizeHint(QSize(200,62));item.setToolTip(path);self.folder_list.addItem(item)
            if Path(path)==self.folder:self.folder_list.setCurrentItem(item)
        self.refresh_versions()
    def choose_folder(self,item):
        self.folder=Path(item.data(Qt.UserRole));cfg=self.controller.cfg
        cfg.data['resource_target_root']=str(self.folder);cfg.data['resource_target_version']='';cfg.save();self.refresh_versions()
    def add_folder(self):
        path=QFileDialog.getExistingDirectory(self,'添加已有 .minecraft 文件夹')
        if not path:return
        path=Path(path)
        if not (path/'versions').is_dir() and (path/'.minecraft'/'versions').is_dir():path=path/'.minecraft'
        self.controller.cfg.data.setdefault('game_roots',[]).append(str(path));self.folder=path
        self.controller.cfg.data['resource_target_root']=str(path);self.controller.cfg.data['resource_target_version']='';self.controller.cfg.save();self.refresh()
    def refresh_versions(self):
        self.generation+=1;generation=self.generation
        while self.cards.count():
            item=self.cards.takeAt(0)
            if item.widget():item.widget().hide();item.widget().deleteLater()
        self.groups={};buckets={'favorites':[],'mods':[],'vanilla':[],'uncommon':[]}
        for item in installed_versions(self.folder):
            try:
                engines=installed_loaders(self.folder,item['id']);info=resolve_version(self.folder,item['id'])
                group='mods' if engines else 'uncommon' if info.get('type','').startswith('old') or info.get('type')=='snapshot' else 'vanilla'
                meta=self.controller.cfg.metadata(item['id'],self.folder);group='favorites' if meta.get('favorite') else meta.get('category') if meta.get('category') in buckets else group
                buckets[group].append((item,engines,info['base_version']))
            except (ValueError,OSError):buckets['uncommon'].append((item,set(),item.get('base','')))
        selected=self.controller.cfg.data.get('resource_target_version') or (self.controller.cfg.data.get('selected') if self.folder==self.controller.cfg.root else '')
        for key,title in [('favorites','收藏夹'),('mods','可安装 Mod'),('vanilla','原版游戏'),('uncommon','不常用版本')]:
            records=buckets[key]
            if not records:continue
            group=StableExpandGroupCard(FluentIcon.GAME,title+' ('+str(len(records))+')',parent=self.content)
            listing=ListWidget(group);listing.setIconSize(QSize(30,30));listing.setFixedHeight(min(380,max(62,len(records)*60)))
            current=None
            for item,engines,base in records:
                from .version_settings import version_name,version_icon
                row=QListWidgetItem(version_icon(self.controller.cfg,item['id'],self.folder),version_name(self.controller.cfg,item['id'],self.folder)+'\nMinecraft '+base+('  ·  '+' / '.join(sorted(engines)) if engines else ''));row.setData(Qt.UserRole,item['id']);row.setSizeHint(QSize(240,58));listing.addItem(row)
                if item['id']==selected:current=row
            listing.itemClicked.connect(lambda item:self.choose_version(item.data(Qt.UserRole)))
            group.viewLayout.addWidget(listing);self.cards.addWidget(group);self.groups[key]=group
            if current:
                group.setExpand(True);listing.setCurrentItem(current);listing.scrollToItem(current)
                QTimer.singleShot(220,self,lambda g=group,n=generation:self.scroll.ensureWidgetVisible(g) if isValid(self) and isValid(g) and isValid(self.scroll) and n==self.generation else None)
        if not any(buckets.values()):
            label=BodyLabel('此文件夹中没有已安装的游戏版本。\n可添加已有文件夹，或到下载页安装游戏。',self.content);label.setWordWrap(True);self.cards.addWidget(label)
        self.cards.addStretch(1);self.content.setMinimumHeight(0);self.cards.activate();self.content.updateGeometry()
    def choose_version(self,version):
        c=self.controller
        if not c.guard_idle():return
        c.cfg.data.update(root=str(self.folder),selected=version,resource_target_root=str(self.folder),resource_target_version=version)
        c.root_edit.setText(str(self.folder));c.cfg.save();c.refresh_local();c.refresh_roots()
        for row in range(c.version_list.count()):
            if c.version_list.item(row).data(Qt.UserRole)==version:c.version_list.setCurrentRow(row);break
        c.version_combo.setCurrentText(version);c.navigate(0)

    def in_settings(self):return self.settings_page is not None and self.pages.currentWidget() is self.settings_page

    def show_selection(self):
        if self.in_settings():
            self.settings_page.save_timer.stop();self.settings_page.save_settings();self.settings_page.revision+=1
        self.pages.setCurrentWidget(self.selection_body,isBack=True)
        host=self.window()
        if hasattr(host,'sync_context_header'):host.sync_context_header()

    def leave_settings(self):
        origin=self.return_index
        self.show_selection()
        if origin!=1:self.controller.navigate(origin,isBack=True)

    def show_settings(self,root,version,return_index=0):
        self.return_index=return_index
        if self.settings_page is None:
            from .version_settings import VersionSettingsPage
            self.settings_page=VersionSettingsPage(self.controller,self.window(),self.leave_settings,self);self.pages.addWidget(self.settings_page)
        else:self.settings_page.save_timer.stop();self.settings_page.save_settings()
        self.settings_page.bind(root,version);self.pages.setCurrentWidget(self.settings_page);self.window().sync_context_header()
