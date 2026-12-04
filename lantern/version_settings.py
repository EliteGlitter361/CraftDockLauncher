"""Instance settings bound to an explicit game root and version."""
from pathlib import Path
import json,shutil,base64
from PySide6.QtCore import Qt,QTimer,QSize,QUrl
from PySide6.QtGui import QDesktopServices,QIcon,QPixmap,QFont,QColor
from PySide6.QtWidgets import QWidget,QVBoxLayout,QHBoxLayout,QFormLayout,QGridLayout,QStackedWidget,QListWidgetItem,QAbstractItemView,QSizePolicy,QButtonGroup
from .fluent_dialogs import FluentFileDialog as QFileDialog, FluentInputDialog as QInputDialog
from .qt_image_backend import install_qt_image_backend
install_qt_image_backend()
from qfluentwidgets import NavigationInterface,FluentIcon,SmoothScrollArea,BodyLabel,CaptionLabel,SubtitleLabel,PushButton,PrimaryPushButton,LineEdit,ComboBox,RadioButton,Slider,CheckBox,SearchLineEdit,ListWidget,SegmentedWidget,MessageBox,ProgressBar,getFont,InfoBar,InfoBarIcon,InfoBarPosition
from .fluent_components import SurfaceCard,StableExpandGroupCard
from .core import resolve_version,version_dir,read_json,write_json,safe_child,java_candidates
from .game_art import game_icon
from .resource_targets import installed_loaders
from .resource_controls import TaskLoadingView
from .version_actions import export_candidates,export_group,delete_instance,export_launch_script
from .platform_features import memory_status,launch_memory
from .page_transitions import TransitionStack


def version_name(cfg, version, root=None):
    custom = cfg.metadata(version, root).get('name')
    if custom:
        return custom
    instance = read_json(Path(root or cfg.root) / 'instance.json', {})
    if isinstance(instance, dict) and instance.get('version') == version:
        return instance.get('name') or version
    return version


def version_icon(cfg,version,root=None):
    meta=cfg.metadata(version,root);icon=meta.get('icon','auto')
    if icon=='custom' and Path(meta.get('icon_path','')).is_file():return QIcon(meta['icon_path'])
    return game_icon(icon if icon in {'grass-block','crafting-table'} else 'grass-block')


def combo(values):
    widget=ComboBox()
    for title,value in values:widget.addItem(title,userData=value)
    widget.setMinimumWidth(120);widget.setSizePolicy(QSizePolicy.Expanding,QSizePolicy.Fixed);return widget


def set_combo(widget,value):
    for i in range(widget.count()):
        if widget.itemData(i)==value:widget.setCurrentIndex(i);return
    widget.setCurrentIndex(0)


def row(*widgets):
    panel=QWidget();layout=QHBoxLayout(panel);layout.setContentsMargins(0,0,0,0);layout.setSpacing(14)
    for widget in widgets:layout.addWidget(widget)
    return panel


class ExportChoice:
    """Lightweight selection state for category contents, without hidden widgets."""
    def __init__(self,checked):self.checked=checked;self.changed=None
    def isChecked(self):return self.checked
    def setChecked(self,value):
        value=bool(value)
        if value==self.checked:return
        self.checked=value
        if self.changed:self.changed()


class VersionSettingsPage(QWidget):
    def __init__(self,controller,host,back,parent=None):
        super().__init__(parent);self.c=controller;self.host=host;self.back=back;self.root=None;self.version='';self.loading=True;self.revision=0;self.mod_data=[];self.updates={};self.export_checks={};self.export_groups={}
        layout=QHBoxLayout(self);layout.setContentsMargins(0,0,0,0);layout.setSpacing(0)
        self.navigation=NavigationInterface(self,showMenuButton=False,showReturnButton=False,collapsible=False);self.navigation.setExpandWidth(168);self.navigation.setFixedWidth(168);self.navigation.expand(useAni=False);self.navigation.setObjectName('versionSettingsRail');self.navigation.setAttribute(Qt.WA_StyledBackground);self.navigation.setStyleSheet('NavigationInterface#versionSettingsRail { background:#fcfdff; }');rail=QWidget(self);rail.setObjectName('instanceRailBackground');rail.setAttribute(Qt.WA_StyledBackground);rail.setStyleSheet('QWidget#instanceRailBackground { background:#fcfdff; }');rail.setFixedWidth(168);rail_layout=QVBoxLayout(rail);rail_layout.setContentsMargins(0,0,0,0);rail_layout.addWidget(self.navigation);layout.addWidget(rail)
        self.stack=TransitionStack(self);layout.addWidget(self.stack,1);self.panels=[]
        for index,(name,icon) in enumerate([('概览',FluentIcon.GAME),('设置',FluentIcon.SETTING),('Mod 管理',FluentIcon.APPLICATION),('导出',FluentIcon.SHARE)]):
            scroll=SmoothScrollArea(self);scroll.setWidgetResizable(True);scroll.enableTransparentBackground();scroll.setFrameShape(SmoothScrollArea.NoFrame)
            panel=QWidget();body=QVBoxLayout(panel);body.setContentsMargins(26,26,26,24);body.setSpacing(16);body.setAlignment(Qt.AlignTop)
            scroll.setWidget(panel);self.stack.addWidget(scroll);self.panels.append(body)
            self.navigation.addItem('instance-'+str(index),icon,name,onClick=lambda checked=False,i=index:self.select_panel(i))
        self.make_overview();self.make_settings();self.make_mods();self.make_export();self.select_panel(0)
        for label in self.findChildren(CaptionLabel):label.setTextColor('#88939e','#b5c3d1')
        for label in self.findChildren(BodyLabel):
            if label.font().weight()<QFont.DemiBold:label.setTextColor('#34414f','#e0edf8')
        self.save_timer=QTimer(self);self.save_timer.setSingleShot(True);self.save_timer.setInterval(300);self.save_timer.timeout.connect(self.save_settings)
        self.memory_timer=QTimer(self);self.memory_timer.setInterval(2000);self.memory_timer.timeout.connect(self.update_memory);self.memory_timer.start()
        self.progress_timer=QTimer(self);self.progress_timer.setInterval(150);self.progress_timer.timeout.connect(self.update_loading);self.progress_timer.start()

    def card(self,index,title=None):
        card=SurfaceCard(self);body=QVBoxLayout(card);body.setContentsMargins(18,16,18,18);body.setSpacing(14);card.setSizePolicy(QSizePolicy.Expanding,QSizePolicy.Maximum)
        if title:
            heading=BodyLabel(title,card);heading.setFont(getFont(14,QFont.DemiBold));heading.setTextColor('#34414f','#e0edf8');body.addWidget(heading)
        self.panels[index].addWidget(card);return card,body

    def button(self,title,action,primary=False):
        button=(PrimaryPushButton if primary else PushButton)(title,self);button.setMinimumHeight(38);button.clicked.connect(action);return button

    def form(self,body):
        form=QFormLayout();form.setHorizontalSpacing(22);form.setVerticalSpacing(12);form.setFieldGrowthPolicy(QFormLayout.AllNonFixedFieldsGrow);body.addLayout(form);return form

    def select_panel(self,index):
        self.stack.setCurrentIndex(index);self.navigation.setCurrentItem('instance-'+str(index))
        if self.version and index==2 and not self.mod_data:self.scan_mods()
        if self.version and index==3:self.build_export_files()

    def bind(self,root,version):
        self.loading=True;self.save_timer.stop();self.revision+=1;self.root=Path(root).resolve();self.version=version;self.info=resolve_version(self.root,version)
        self.mod_data=[];self.updates={};self.mod_list.clear();self.mods_loading.hide();self.mods_status.setText('');self.c.cfg.version_override(version,self.root)
        meta=self.c.cfg.metadata(version,self.root);self.summary.setText(version_name(self.c.cfg,version,self.root));self.summary.setToolTip(version)
        from .packs import dependencies
        deps=dependencies(self.root,version);names={'forge':'Forge','neoforge':'NeoForge','fabric-loader':'Fabric','quilt-loader':'Quilt'};engines=[names[key]+' '+str(value) for key,value in deps.items() if key in names];kind={'release':'正式版','snapshot':'预览版','old_alpha':'远古版','old_beta':'远古版'}.get(self.info.get('type'),'自定义版本');self.summary_detail.setText(kind+' '+self.info['base_version']+('  ·  '+' / '.join(engines) if engines else '  ·  原版'));self.summary_icon.setPixmap(version_icon(self.c.cfg,version,self.root).pixmap(40,40))
        self.description.setText(meta.get('description',''));self.description.setVisible(bool(meta.get('description')));set_combo(self.icon_choice,meta.get('icon','auto'));set_combo(self.category,meta.get('category','auto'));self.favorite_button.setText('移出收藏夹' if meta.get('favorite') else '加入收藏夹')
        profile=self.c.cfg.version_override(version,self.root);effective=self.c.cfg.options(version,self.root)
        for key,widget in self.fields.items():
            if isinstance(widget,ComboBox):
                value=profile.get(key,None)
                if key=='java' and value and all(widget.itemData(i)!=value for i in range(widget.count())):widget.addItem(value,userData=value)
                set_combo(widget,value)
            else:widget.setText(str(profile.get(key,'')))
        mode='auto' if profile.get('auto_memory') else 'custom' if 'memory' in profile or profile.get('auto_memory') is False else 'follow';self.memory_radios[mode].setChecked(True);self.memory_slider.setValue(int(effective.get('memory',4096)));self.memory_value.setText(str(self.memory_slider.value())+' MB')
        self.pack_name.setText(version_name(self.c.cfg,version,self.root));self.pack_version.setText('1.0.0');self.export_snapshot=None;self.export_loaded_selection=None
        self.loading=False;self.select_panel(0);self.update_effective_java();self.update_memory();self.status.setText('这些设置只对该游戏版本生效。')

    def make_overview(self):
        _,body=self.card(0);self.summary_icon=BodyLabel(self);self.summary_icon.setFixedSize(44,44);self.summary=BodyLabel(self);self.summary_detail=CaptionLabel(self);self.description=CaptionLabel(self);self.description.setWordWrap(True)
        text=QWidget();v=QVBoxLayout(text);v.setContentsMargins(0,0,0,0);v.setSpacing(3);v.addWidget(self.summary);v.addWidget(self.summary_detail);v.addWidget(self.description);body.addWidget(row(self.summary_icon,text))
        _,body=self.card(0,'个性化');form=self.form(body);self.icon_choice=combo([('自动','auto'),('草方块','grass-block'),('工作台','crafting-table'),('自定义图片','custom')]);form.addRow('图标',self.icon_choice);self.category=combo([('自动','auto'),('可安装 Mod','mods'),('原版游戏','vanilla'),('不常用版本','uncommon')]);form.addRow('分类',self.category)
        self.favorite_button=self.button('加入收藏夹',self.toggle_favorite);body.addWidget(row(self.button('修改版本名',self.rename),self.button('修改版本描述',self.edit_description),self.favorite_button))
        self.icon_choice.currentIndexChanged.connect(self.icon_changed);self.category.currentIndexChanged.connect(lambda *_:self.save_meta(category=self.category.currentData()) if not self.loading else None)
        _,body=self.card(0,'快捷方式');grid=QGridLayout();grid.setHorizontalSpacing(14);grid.setVerticalSpacing(12);body.addLayout(grid)
        for i,(title,kind) in enumerate([('版本文件夹','version'),('存档文件夹','saves'),('Mod 文件夹','mods'),('截图文件夹','screenshots')]):grid.addWidget(self.button(title,lambda _=False,k=kind:self.open_folder(k)),i//3,i%3)
        _,body=self.card(0,'高级管理');grid=QGridLayout();grid.setHorizontalSpacing(14);grid.setVerticalSpacing(12);body.addLayout(grid)
        for i,(title,action) in enumerate([('导出启动脚本',self.export_script),('补全文件',self.repair),('删除版本',self.delete),('校验依赖',self.audit),('备份存档与配置',self.backup),('恢复备份',self.restore)]):
            button=self.button(title,action)
            if title=='删除版本':button.setStyleSheet('PushButton { color:#ed3535; }')
            grid.addWidget(button,i//3,i%3)
        self.panels[0].addStretch()

    def save_meta(self,**values):
        if self.loading or not self.version:return
        self.c.cfg.metadata(self.version,self.root,create=True).update(values);self.c.cfg.save();self.summary.setText(version_name(self.c.cfg,self.version,self.root));self.summary_icon.setPixmap(version_icon(self.c.cfg,self.version,self.root).pixmap(40,40));self.description.setText(self.c.cfg.metadata(self.version,self.root).get('description',''));self.description.setVisible(bool(self.description.text()));self.host.version_selection.refresh_versions();self.host.sync_context_header()
        if self.root==self.c.cfg.root and self.version==self.c.cfg.data.get('selected') and hasattr(self.c,'selected_label'):self.c.selected_label.setText(self.summary.text())

    def rename(self):
        name,ok=QInputDialog.getText(self,'修改版本名','用于首页和版本列表的名称：',text=self.summary.text())
        if ok and name.strip():self.save_meta(name=name.strip()[:120])

    def edit_description(self):
        value,ok=QInputDialog.getMultiLineText(self,'修改版本描述','描述：',self.c.cfg.metadata(self.version,self.root).get('description',''))
        if ok:self.save_meta(description=value[:2000])

    def toggle_favorite(self):
        favorite=not self.c.cfg.metadata(self.version,self.root).get('favorite',False);self.save_meta(favorite=favorite);self.favorite_button.setText('移出收藏夹' if favorite else '加入收藏夹')

    def icon_changed(self):
        if self.loading:return
        value=self.icon_choice.currentData();extra={}
        if value=='custom':
            path,_=QFileDialog.getOpenFileName(self,'选择版本图标','','图片 (*.png *.jpg *.jpeg *.webp *.ico)')
            if not path:
                self.loading=True;set_combo(self.icon_choice,self.c.cfg.metadata(self.version,self.root).get('icon','auto'));self.loading=False;return
            if QIcon(path).isNull():return self.c.show_error('无法读取此图片')
            extra['icon_path']=path
        self.save_meta(icon=value,**extra)

    def game_dir(self):return self.c.cfg.game_dir(self.version,self.root)

    def open_folder(self,kind):
        try:
            path=version_dir(self.root,self.version) if kind=='version' else self.game_dir()/kind
            path.mkdir(parents=True,exist_ok=True);QDesktopServices.openUrl(QUrl.fromLocalFile(str(path)))
        except (ValueError,OSError) as exc:self.c.show_error(exc)

    def confirm(self,title,text):
        dialog=MessageBox(title,text,self.host);dialog.yesButton.setText('确定');dialog.cancelButton.setText('取消');return bool(dialog.exec())

    def run(self,payload,callback,title):
        if not self.c.guard_idle():return
        self.c.run_task(payload,callback,title)

    def repair(self):
        opts=self.c.cfg.options(self.version,self.root)
        self.run(dict(task='install',root=str(self.root),version=self.version,loader='vanilla',java=opts.get('java',''),install_java=opts.get('install_java',True)),lambda result:self.c.info('该版本的游戏文件和依赖已补全。'),'补全版本文件与依赖')

    def audit(self):
        self.run(dict(task='dependency_audit',root=str(self.root),version=self.version),lambda result:self.c.text_dialog('依赖校验',json.dumps(result,ensure_ascii=False,indent=2)),'校验版本依赖')

    def backup(self):
        path,_=QFileDialog.getSaveFileName(self,'备份存档与配置',self.version+'-backup.zip','ZIP (*.zip)')
        if path:self.run(dict(task='backup',game_dir=str(self.game_dir()),target=path),lambda r:self.c.info('备份完成：'+r['path']),'备份存档与配置')

    def restore(self):
        path,_=QFileDialog.getOpenFileName(self,'恢复备份','','ZIP (*.zip)')
        if path and self.confirm('恢复备份','备份中的同名文件将覆盖当前版本的文件。继续恢复？'):self.run(dict(task='restore',path=path,game_dir=str(self.game_dir())),lambda r:self.c.info('恢复完成'),'恢复版本备份')

    def delete(self):
        if not self.c.guard_idle() or not self.confirm('删除版本','永久删除“'+self.summary.text()+'”的版本目录及其中的文件？此操作无法撤销。'):return
        try:
            delete_instance(self.root,self.version)
            if self.c.cfg.root.resolve()==self.root and self.c.cfg.data.get('selected')==self.version:self.c.cfg.data['selected']=''
            if self.c.cfg.data.get('resource_target_version')==self.version and Path(self.c.cfg.data.get('resource_target_root') or self.c.cfg.root).resolve()==self.root:self.c.cfg.data['resource_target_version']=''
            self.c.cfg.save();self.c.refresh_local();self.back();self.c.info('版本已删除')
        except (ValueError,OSError) as exc:self.c.show_error(exc)

    def export_script(self):
        path,_=QFileDialog.getSaveFileName(self,'导出启动脚本',self.version+'-launch.pyw','Python 启动脚本 (*.pyw *.py)')
        if path:
            try:export_launch_script(path,self.root,self.version,self.c.cfg.directory);self.c.info('启动脚本已导出，运行时会通过启动器读取当前账户。')
            except (ValueError,OSError) as exc:self.c.show_error(exc)

    def make_settings(self):
        self.notice=InfoBar(InfoBarIcon.INFORMATION,'','这些设置只对该游戏版本生效。',isClosable=False,duration=-1,position=InfoBarPosition.NONE,parent=self);self.notice.setCustomBackgroundColor('#dceeff','#253b54');self.status=self.notice.contentLabel;self.status.setWordWrap(True);self.panels[1].addWidget(self.notice);self.fields={}
        _,body=self.card(1,'启动选项');form=self.form(body)
        def field(key,title,values=None,placeholder='跟随全局设置'):
            widget=combo([('跟随全局设置',None)]+values) if values is not None else LineEdit(self)
            if values is None:widget.setPlaceholderText(placeholder);widget.editingFinished.connect(self.schedule_save)
            else:widget.currentIndexChanged.connect(self.schedule_save)
            self.fields[key]=widget;form.addRow(title,widget);return widget
        field('isolated','版本隔离',[('开启',True),('关闭',False)]);field('window_title','游戏窗口标题');field('custom_info','自定义信息')
        java=field('java','Java',[('自动选择','')]+[(p,p) for p in java_candidates()]);form.addRow('',self.button('选择 Java 可执行文件',self.choose_java))
        self.java_info=CaptionLabel(self);self.java_info.setWordWrap(True);form.addRow('',self.java_info);java.currentIndexChanged.connect(self.update_effective_java)
        _,body=self.card(1,'内存分配');self.memory_radios={};self.radio_group=QButtonGroup(self)
        for key,title in [('follow','跟随全局设置'),('auto','自动配置'),('custom','自定义')]:
            radio=RadioButton(title,self);self.radio_group.addButton(radio);self.memory_radios[key]=radio;body.addWidget(radio);radio.toggled.connect(self.schedule_save)
        self.memory_slider=Slider(Qt.Horizontal,self);self.memory_slider.setRange(512,65536);self.memory_slider.setSingleStep(256);self.memory_slider.setPageStep(512);self.memory_value=CaptionLabel('4096 MB',self);body.addWidget(row(self.memory_slider,self.memory_value));self.memory_slider.valueChanged.connect(lambda value:(self.memory_value.setText(str(value)+' MB'),self.schedule_save()))
        form=self.form(body);field('optimize_memory','启动前释放启动器缓存',[('开启',True),('关闭',False)])
        self.memory_bar=ProgressBar(self);self.memory_bar.setFixedHeight(5);body.addWidget(self.memory_bar);self.memory_stat=CaptionLabel(self);self.memory_stat.setWordWrap(True);body.addWidget(self.memory_stat)
        _,body=self.card(1,'服务器');form=self.form(body)
        field('login_mode','登录方式',[('正版登录或离线登录','standard'),('仅正版登录','microsoft'),('仅离线登录','offline'),('第三方认证','yggdrasil'),('统一通行证','nide')]);field('server','自动进入服务器');field('server_port','服务器端口',placeholder='跟随全局设置（默认 25565）')
        advanced=StableExpandGroupCard(FluentIcon.SETTING,'高级选项',parent=self);self.panels[1].addWidget(advanced);form=self.form(advanced.viewLayout)
        field('game_dir','自定义游戏目录');field('jvm','JVM 参数');field('game_args','游戏参数');field('pre_command','启动前命令');field('gc','垃圾收集器',[('Java 默认','default'),('G1','g1'),('ZGC','zgc')]);field('fullscreen','全屏',[('开启',True),('关闭',False)])
        field('visibility','启动器可见性',[('保持不变','keep'),('最小化','minimize'),('隐藏','hide'),('退出','exit')]);field('priority','进程优先级',[('中（平衡）','normal'),('高','high'),('低','low')])
        self.panels[1].addWidget(row(self.button('保存此版本设置',self.save_settings,True),self.button('全局设置',lambda:self.c.navigate(6))));self.panels[1].addStretch()

    def schedule_save(self,*_):
        if not self.loading:self.save_timer.start();self.update_memory()

    def save_settings(self):
        if self.loading or not self.version:return
        try:
            updates={}
            for key,widget in self.fields.items():
                value=widget.currentData() if isinstance(widget,ComboBox) else widget.text().strip() or None
                if key=='server_port' and value is not None:
                    value=int(value)
                    if not 1<=value<=65535:raise ValueError('服务器端口应在 1–65535 之间')
                if key=='game_dir' and value and not Path(value).is_absolute():raise ValueError('自定义游戏目录必须是绝对路径')
                updates[key]=value
            profile=self.c.cfg.version_override(self.version,self.root)
            for key,value in updates.items():
                if value is None:profile.pop(key,None)
                else:profile[key]=value
            profile.pop('memory',None);profile.pop('auto_memory',None)
            if self.memory_radios['auto'].isChecked():profile['auto_memory']=True
            elif self.memory_radios['custom'].isChecked():profile.update(auto_memory=False,memory=self.memory_slider.value())
            self.c.cfg.save();self.status.setText('已保存 · 这些设置只对该游戏版本生效。');self.update_effective_java();self.update_memory()
        except (OSError,ValueError) as exc:self.status.setText('尚未保存：'+str(exc))

    def choose_java(self):
        path,_=QFileDialog.getOpenFileName(self,'选择 Java 可执行文件','','Java (java.exe javaw.exe java)')
        if path:
            widget=self.fields['java'];widget.addItem(path,userData=path);widget.setCurrentIndex(widget.count()-1)

    def update_effective_java(self,*_):
        if not self.version:return
        value=self.fields['java'].currentData()
        if value is None:value=self.c.cfg.data.get('java','')
        required=self.info.get('javaVersion',{}).get('majorVersion',8);self.java_info.setText('指定 Java：'+value+'\n该游戏要求 Java '+str(required) if value else '自动选择 Java '+str(required)+'；缺失时按下载设置补齐运行时。')

    def update_memory(self):
        if not self.version:return
        total,available=memory_status();self.memory_slider.setEnabled(self.memory_radios['custom'].isChecked())
        custom = self.memory_radios['custom'].isChecked()
        automatic = self.memory_radios['auto'].isChecked() or (
            not custom and self.c.cfg.data.get('auto_memory', False)
        )
        configured = self.memory_slider.value() if custom else self.c.cfg.data.get('memory', 4096)
        self.memory_bar.setRange(0, max(1, total))
        self.memory_bar.setValue(max(0, total - available))
        try:
            allocated = launch_memory(self.game_dir(), configured, automatic, available=available or None)
        except ValueError as exc:
            self.memory_stat.setText(str(exc))
            return
        usage = f'已使用内存 {(total - available) / 1024:.1f} GB / {total / 1024:.1f} GB    ' if total else ''
        self.memory_stat.setText(f'{usage}游戏分配 {allocated / 1024:.1f} GB')

    def make_mods(self):
        self.mod_search=SearchLineEdit(self);self.mod_search.setPlaceholderText('搜索 Mod 名称 / 描述 / 文件名');self.mod_search.textChanged.connect(self.populate_mods);self.panels[2].addWidget(self.mod_search)
        _,body=self.card(2);body.addWidget(row(self.button('打开文件夹',lambda:self.open_folder('mods')),self.button('从文件安装',self.install_mods),self.button('下载新 Mod',self.download_mods),self.button('全选',lambda:self.mod_list.selectAll())))
        body.addWidget(row(self.button('检查更新',self.check_updates),self.button('启用 / 禁用',self.toggle_mods),self.button('更新选中 Mod',self.update_mods),self.button('移除选中 Mod',self.remove_mods)))
        _,body=self.card(2);self.mod_tabs=SegmentedWidget(self);self.mod_tabs.addItem('all','全部 (0)',onClick=self.populate_mods);self.mod_tabs.addItem('updates','可更新 (0)',onClick=self.populate_mods);self.mod_tabs.setCurrentItem('all');body.addWidget(self.mod_tabs)
        self.mod_list=ListWidget(self);self.mod_list.setSelectionMode(QAbstractItemView.ExtendedSelection);self.mod_list.setIconSize(QSize(42,42));self.mod_list.setMinimumHeight(300);self.mod_list.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff);self.mod_list.setTextElideMode(Qt.ElideRight);body.addWidget(self.mod_list)
        self.mods_loading=TaskLoadingView(parent=self);self.mods_loading.hide();body.addWidget(self.mods_loading);self.mods_status=CaptionLabel(self);self.mods_status.setWordWrap(True);body.addWidget(self.mods_status);self.panels[2].addStretch()

    def update_loading(self):
        if self.mods_loading.isVisible():
            self.mods_loading.update_progress(self.c.progress.value(),self.c.progress.maximum(),self.c.task_status.text())
            if self.c.worker is None and getattr(self,'mods_task_started',False):self.mods_loading.hide();self.mod_list.show();self.mod_tabs.show()

    def scan_mods(self):
        revision=self.revision
        if self.c.worker is not None:
            QTimer.singleShot(250,lambda:self.scan_mods() if self.revision==revision and self.isVisible() and self.stack.currentIndex()==2 else None);return
        self.mods_loading.start('正在读取资源...');self.mods_loading.show();self.mod_list.hide();self.mod_tabs.hide();self.mods_status.setText('');self.mods_task_started=False
        def loaded(items):
            if self.revision!=revision:return
            self.mods_loading.hide();self.mod_list.show();self.mod_tabs.show();self.mod_data=items;self.updates={key:value for key,value in self.updates.items() if key in {m['file'] for m in items}};self.populate_mods();self.mods_status.setText('未安装 Mod。' if not items else '选择项目可启用、禁用、移除或更新。')
        self.c.run_task(dict(task='inspect_mods',game_dir=str(self.game_dir())),loaded,'正在读取资源...');self.mods_task_started=self.c.worker is not None

    def populate_mods(self,*_):
        self.mod_list.clear();query=self.mod_search.text().strip().casefold();only_updates=self.mod_tabs.currentRouteKey()=='updates'
        for mod in self.mod_data:
            if only_updates and mod['file'] not in self.updates:continue
            if query and query not in ' '.join(str(mod.get(k,'')) for k in ['name','id','description','file','loader']).casefold():continue
            title=mod.get('name') or mod['file'];version=mod.get('version','');disabled=mod['file'].endswith('.disabled');update=self.updates.get(mod['file'])
            text=title+('  |  '+version if version else '')+('  ↑ '+update['new'] if update else '')+('  · 已禁用' if disabled else '');description=' '.join(str(mod.get('description','')).split()) or mod['file'];icon=game_icon('crafting-table')
            if mod.get('icon_png'):
                pixmap=QPixmap();pixmap.loadFromData(base64.b64decode(mod['icon_png']));icon=QIcon(pixmap)
            item=QListWidgetItem(icon,text+'\n'+description);item.setToolTip(text+'\n'+description+'\n'+mod['file']);item.setData(Qt.UserRole,mod['file']);item.setSizeHint(QSize(260,66));self.mod_list.addItem(item)
        self.mod_tabs.setItemText('all','全部 ('+str(len(self.mod_data))+')');self.mod_tabs.setItemText('updates','可更新 ('+str(len(self.updates))+')')

    def selected_mods(self):return [safe_child(self.game_dir()/'mods',item.data(Qt.UserRole)) for item in self.mod_list.selectedItems()]

    def install_mods(self):
        if not self.c.guard_idle():return
        paths,_=QFileDialog.getOpenFileNames(self,'从文件安装 Mod','','Java 模组 (*.jar)')
        try:
            folder=self.game_dir()/'mods';targets=[safe_child(folder,Path(path).name) for path in paths]
            if len({p.name for p in targets})!=len(targets) or any(p.exists() for p in targets):raise ValueError('存在同名 Mod，请先移除或重命名旧文件')
            folder.mkdir(parents=True,exist_ok=True)
            for source,target in zip(paths,targets):shutil.copy2(source,target)
            if paths:self.scan_mods()
        except (OSError,ValueError) as exc:self.c.show_error(exc)

    def toggle_mods(self):
        if not self.c.guard_idle():return
        try:
            changes=[(p,p.with_suffix('') if p.name.endswith('.disabled') else p.with_name(p.name+'.disabled')) for p in self.selected_mods()]
            if any(dst.exists() for _,dst in changes):raise ValueError('目标文件已存在，请检查是否同时安装了启用和禁用版本')
            for source,target in changes:source.rename(target)
            self.scan_mods()
        except (OSError,ValueError) as exc:self.c.show_error(exc)

    def remove_mods(self):
        if not self.c.guard_idle():return
        files=self.selected_mods()
        if not files or not self.confirm('移除 Mod','将选中的 '+str(len(files))+' 个 Mod 移至 mods/.removed？'):return
        try:
            import uuid
            for file in files:
                target=safe_child(file.parent,'.removed/'+uuid.uuid4().hex[:8]+'-'+file.name);target.parent.mkdir(exist_ok=True);file.rename(target)
            self.scan_mods()
        except (OSError,ValueError) as exc:self.c.show_error(exc)

    def download_mods(self):
        self.c.cfg.data.update(resource_target_root=str(self.root),resource_target_version=self.version);self.c.cfg.save();self.c.navigate(3)

    def check_updates(self):
        engines=installed_loaders(self.root,self.version)
        if not engines:return self.c.show_error('此版本没有可识别的 Mod 加载器')
        if not self.c.guard_idle():return
        revision=self.revision;self.mods_loading.start('正在读取资源...');self.mods_loading.show();self.mods_task_started=False
        def loaded(items):
            if revision!=self.revision:return
            self.mods_loading.hide();self.updates={item['file']:item for item in items};self.populate_mods();self.mods_status.setText('按 Modrinth 文件哈希检查完成；无法识别的本地文件保留原状。')
        self.run(dict(task='mod_updates',game_dir=str(self.game_dir()),game=self.info['base_version'],loader=sorted(engines)[0]),loaded,'检查 Mod 更新');self.mods_task_started=self.c.worker is not None

    def update_mods(self):
        files=self.selected_mods();pending=[self.updates[p.name] for p in files if p.name in self.updates]
        if not pending:return self.c.show_error('先检查更新并选择可更新的 Mod')
        if not self.c.guard_idle():return
        revision=self.revision;game=self.game_dir();engine=sorted(installed_loaders(self.root,self.version))[0];base=self.info['base_version']
        def next_item():
            if revision!=self.revision:return
            if not pending:self.updates={};self.scan_mods();return
            item=pending.pop(0);old=safe_child(game/'mods',item['file']);disabled=old.with_name(old.name+'.disabled')
            if disabled.exists():return self.c.show_error('请先处理已存在的旧版禁用文件：'+disabled.name)
            def loaded(result):
                if old.exists() and str(old) not in result['files']:old.rename(disabled)
                QTimer.singleShot(0,next_item)
            self.c.run_task(dict(task='resource',project=item['project'],resource_version=item['version'],kind='mod',platform='modrinth',game=base,loader=engine,game_dir=str(game)),loaded,'更新 Mod 与必需依赖')
        next_item()

    def make_export(self):
        _,body=self.card(3);self.pack_name=LineEdit(self);self.pack_name.setPlaceholderText('整合包名称');self.pack_version=LineEdit(self);self.pack_version.setText('1.0.0');self.pack_version.setMaximumWidth(140);body.addWidget(row(BodyLabel('整合包名称',self),self.pack_name,BodyLabel('版本',self),self.pack_version))
        self.export_card,self.export_body=self.card(3,'导出内容列表');self.export_hint=CaptionLabel('游戏本体与加载器会记录在整合包清单中。',self);self.export_hint.setWordWrap(True);self.export_body.addWidget(self.export_hint)
        advanced=StableExpandGroupCard(FluentIcon.SETTING,'高级选项',parent=self);self.panels[3].addWidget(advanced)
        self.embed_resources=CheckBox('打包资源文件，以避免在导入时下载',self);self.modrinth_only=CheckBox('仅使用 Modrinth 下载链接（其他资源随包嵌入）',self);advanced.viewLayout.addWidget(self.embed_resources);advanced.viewLayout.addWidget(self.modrinth_only)
        notice=CaptionLabel('导出配置支持精确选择文件。启动器账户和认证信息不会写入整合包。',self);notice.setWordWrap(True);advanced.viewLayout.addWidget(notice);advanced.viewLayout.addWidget(row(self.button('读取配置',self.read_export_config),self.button('保存配置',self.save_export_config),self.button('整合包制作指南',lambda:self.c.navigate(16))))
        self.export_button=self.button('开始导出',self.start_export,True);self.export_button.setMinimumWidth(180);self.panels[3].addWidget(self.export_button,0,Qt.AlignHCenter);self.panels[3].addStretch()

    def build_export_files(self):
        candidates=export_candidates(self.game_dir());signature=(str(self.game_dir()),tuple(candidates))
        if signature==self.export_snapshot:return
        old_launcher=self.include_launcher.isChecked() if self.export_snapshot and hasattr(self,'include_launcher') else False
        old_personalization=self.include_personalization.isChecked() if self.export_snapshot and hasattr(self,'include_personalization') else False
        previous=self.export_loaded_selection if self.export_loaded_selection is not None else {key for key,widget in self.export_checks.items() if widget.isChecked()} if self.export_snapshot else None
        while self.export_body.count()>2:
            item=self.export_body.takeAt(2)
            if item.widget():item.widget().hide();item.widget().deleteLater()
        self.export_checks={};self.export_groups={};self.export_snapshot=signature
        labels={'options':'游戏本体设置','mods':'Mod 模组','config':'Mod 设置与脚本','maps':'已绘制的地图','personal':'JEI / REI / EMI 个人信息','resourcepacks':'资源包','shaderpacks':'光影包与设置','screenshots':'截图','saves':'单人游戏存档'}
        for key,title in labels.items():
            files=[f for f in candidates if export_group(f)==key]
            if not files:continue
            group=CheckBox(title+' ('+str(len(files))+')',self);group.setTristate(True);self.export_groups[key]=group;self.export_body.addWidget(group);children=[]
            for relative in files:
                checked=relative in previous if previous is not None else key not in {'maps','personal','screenshots','saves'}
                if key in {'resourcepacks','shaderpacks'}:
                    check=CheckBox(Path(relative).name,self);check.setToolTip(relative);check.setChecked(checked)
                    holder=QWidget();layout=QHBoxLayout(holder);layout.setContentsMargins(28,0,0,0);layout.addWidget(check);self.export_body.addWidget(holder)
                else:check=ExportChoice(checked)
                self.export_checks[relative]=check;children.append(check)
            def sync(g=group,cs=children):
                if getattr(self,'export_batch',False):return
                count=sum(c.isChecked() for c in cs)
                g.setCheckState(Qt.Checked if count==len(cs) else Qt.PartiallyChecked if count else Qt.Unchecked)
            def toggle(checked,cs=children,refresh=sync):
                self.export_batch=True
                for check in cs:check.setChecked(checked)
                self.export_batch=False;refresh()
            group.clicked.connect(toggle)
            for check in children:
                if isinstance(check,ExportChoice):check.changed=sync
                else:check.stateChanged.connect(lambda _,refresh=sync:refresh())
            sync()
        self.include_launcher=CheckBox('CraftDock启动器源码（需要安装 Python 与依赖）',self);self.export_body.addWidget(self.include_launcher);self.include_personalization=CheckBox('CraftDock主题与主页文字',self);self.export_body.addWidget(self.include_personalization);self.include_launcher.setChecked(old_launcher);self.include_personalization.setChecked(old_personalization)
        self.export_hint.setText('游戏本体：Minecraft '+self.info['base_version']+'；加载器版本会随清单记录。\n已发现 '+str(len(candidates))+' 个可导出的内容文件。')

    def export_config(self):
        self.build_export_files()
        return dict(format='CraftDock.export',schema=1,name=self.pack_name.text().strip() or self.version,pack_version=self.pack_version.text().strip() or '1.0.0',selected_files=[key for key,widget in self.export_checks.items() if widget.isChecked()],embed_resources=self.embed_resources.isChecked(),modrinth_only=self.modrinth_only.isChecked(),include_launcher=self.include_launcher.isChecked(),include_personalization=self.include_personalization.isChecked())

    def save_export_config(self):
        path,_=QFileDialog.getSaveFileName(self,'保存导出配置',self.version+'-export.json','JSON (*.json)')
        if path:
            try:write_json(path,self.export_config());self.c.info('导出配置已保存')
            except (OSError,ValueError) as exc:self.c.show_error(exc)

    def read_export_config(self):
        path,_=QFileDialog.getOpenFileName(self,'读取导出配置','','JSON (*.json)')
        if not path:return
        try:
            data=read_json(path)
            if not isinstance(data,dict) or data.get('format') not in {'CraftDock.export', 'BlockVoyager.export'} or data.get('schema')!=1:raise ValueError('不支持的导出配置格式')
            files=data.get('selected_files',[])
            if not isinstance(files,list) or any(not isinstance(f,str) for f in files):raise ValueError('导出文件列表格式错误')
            for file in files:safe_child(self.game_dir(),file)
            missing=set(files)-set(export_candidates(self.game_dir()))
            if missing:raise ValueError('配置中的文件不存在：'+sorted(missing)[0])
            self.pack_name.setText(str(data.get('name',self.version)));self.pack_version.setText(str(data.get('pack_version','1.0.0')));self.export_loaded_selection=set(files);self.export_snapshot=None;self.build_export_files()
            for key in ['embed_resources','modrinth_only','include_launcher','include_personalization']:getattr(self,key).setChecked(bool(data.get(key,False)))
        except (ValueError,OSError,TypeError) as exc:self.c.show_error(exc)

    def start_export(self):
        if not self.c.guard_idle():return
        config=self.export_config();path,_=QFileDialog.getSaveFileName(self,'导出整合包',config['name']+'.mrpack','Modrinth 整合包 (*.mrpack)')
        if not path:return
        config.pop('format');config.pop('schema');personalization=config.pop('include_personalization')
        if personalization:config['personalization']={key:self.c.cfg.data.get(key,'') for key in ['theme','home_text']}
        config.update(task='export_pack',root=str(self.root),version=self.version,game_dir=str(self.game_dir()),target=path);self.run(config,lambda result:self.c.info('整合包已导出：'+result['path']),'导出整合包')
