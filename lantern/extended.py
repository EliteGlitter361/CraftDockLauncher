from __future__ import annotations
import json,os,shutil,sys,time
from pathlib import Path
from PySide6.QtCore import Qt,QTimer,QUrl,QProcess,QProcessEnvironment
from PySide6.QtGui import QPixmap,QImage,QDesktopServices
from PySide6.QtWidgets import (QWidget,QVBoxLayout,QHBoxLayout,QFormLayout,QLineEdit,QComboBox,QSpinBox,QCheckBox,QListWidget,QListWidgetItem,QPushButton,QTextEdit,QLabel,QScrollArea,QTabWidget)
from .fluent_dialogs import FluentFileDialog as QFileDialog, FluentFormDialog, FluentMessageBox as QMessageBox, FluentInputDialog as QInputDialog
from .ui import Launcher,label,button,row,card,STYLE
from .core import protect,offline_account,read_json,write_json,resolve_version,safe_child

NETWORK_KEYS=['download_source','resource_source','download_threads','speed_limit','bmcl_url','mcim_url','proxy']
DOWNLOAD_TASKS={'install','resource','mrpack','import_pack','download_pack','java_runtime','restore','backup','export_pack','optifine_download','optifine_install','liteloader_install'}
ADVANCED_KEYS=['verify_before_launch','install_java','gc','fullscreen','game_args','server','server_port','pre_command','wait_pre_command','visibility','priority','auto_memory','window_title','maximize','gpu_preference']


class ExtendedLauncher(Launcher):
    def __init__(self,settings=None):
        self.pending=[]
        self.history=[]
        self.active_payload=None
        self.music_player=None
        self.music_output=None
        super().__init__(settings)
        self.setWindowTitle('CraftDock · v0.2.0 · Java Edition')
        self.pending=[(p,None,'恢复下载任务') for p in self.cfg.data.get('queue',[]) if p.get('task') in DOWNLOAD_TASKS]
        self.history=self.cfg.data.get('history',[])[-60:]
        pages=[('下载与网络',self.network_page),('任务与实例',self.task_page),('高级与外观',self.advanced_page)]
        sidebar=self.nav[0].parentWidget().layout()
        for text,make in pages:
            index=self.stack.count()
            widget=QWidget()
            layout=QVBoxLayout(widget)
            layout.setContentsMargins(30,24,30,22)
            layout.setSpacing(14)
            layout.addWidget(label(text,'title'))
            make(layout)
            self.stack.addWidget(widget)
            nav=button(f'{index+1:02d}   {text}',lambda checked=False,n=index:self.navigate(n))
            nav.setObjectName('nav')
            nav.setCheckable(True)
            sidebar.insertWidget(len(self.nav)+3,nav)
            self.nav.append(nav)
        self.setStyleSheet(STYLE+'\nQPushButton#nav { padding: 8px 15px; }\nQTabWidget::pane { border: 1px solid #30445b; } QTabBar::tab { background: #1c2c40; padding: 9px; } QTabBar::tab:selected { background: #2c554e; }')
        self.refresh_queue()
        self.refresh_roots()
        self.apply_appearance()
        self.navigate(0)

    def resources_page(self,layout):
        super().resources_page(layout)
        self.resource_kind.addItem('整合包','modpack')
        self.resource_kind.addItem('数据包','datapack')
        self.resource_platform=QComboBox()
        self.resource_platform.addItem('Modrinth','modrinth')
        self.resource_platform.addItem('CurseForge','curseforge')
        self.resource_sort=QComboBox()
        for text,key in [('相关度','relevance'),('下载量','downloads'),('最近更新','updated'),('最新发布','newest')]:self.resource_sort.addItem(text,key)
        layout.insertLayout(2,row('资源平台',self.resource_platform,'排序',self.resource_sort))

    def versions_page(self,layout):
        super().versions_page(layout)
        layout.addLayout(row(button('校验依赖清单',self.audit_dependencies),button('导出标准 .mrpack',self.export_pack),button('实例显示名',self.rename_instance)))

    def mods_page(self,layout):
        super().mods_page(layout)
        layout.addLayout(row(button('查看模组信息与依赖',self.inspect_mods),button('检查更新',self.check_mod_updates),button('移除模组（保留备份）',self.remove_mod)))

    def accounts_page(self,layout):
        super().accounts_page(layout)
        layout.addLayout(row(button('添加第三方认证',self.add_ygg),button('正版皮肤 / 披风',self.skin_dialog),button('离线皮肤资源包',self.offline_skin)))

    def download_page(self,layout):
        super().download_page(layout)
        layout.addLayout(row(button('安装 Java 运行时',self.install_runtime),button('OptiFine 自动安装',self.optifine_dialog),button('LiteLoader 安装',self.liteloader_dialog)))

    def network_page(self,layout):
        box,bl=card()
        form=QFormLayout()
        self.network_fields={}
        for key,title in [('download_source','游戏与依赖下载源'),('resource_source','社区资源下载源')]:
            widget=QComboBox()
            for text,value in [('优先国内镜像，失败回退官方','mirror'),('官方优先，失败切换镜像','auto'),('仅官方源','official')]:widget.addItem(text,value)
            widget.setCurrentIndex(max(0,widget.findData(self.cfg.data[key])))
            self.network_fields[key]=widget
            form.addRow(title,widget)
        for key,title in [('bmcl_url','BMCLAPI 根地址'),('mcim_url','MCIM 根地址'),('proxy','HTTP(S) 代理')]:
            widget=QLineEdit(self.cfg.data[key])
            self.network_fields[key]=widget
            form.addRow(title,widget)
        for key,title,maximum in [('download_threads','并发下载线程',32),('speed_limit','总下载限速 KB/s（0 不限）',1048576)]:
            widget=QSpinBox()
            widget.setRange(1 if key=='download_threads' else 0,maximum)
            widget.setValue(self.cfg.data[key])
            self.network_fields[key]=widget
            form.addRow(title,widget)
        self.cf_key=QLineEdit()
        self.cf_key.setEchoMode(QLineEdit.Password)
        self.cf_key.setPlaceholderText('已加密保存；留空保留' if self.cfg.data.get('cf_key') else '自己的 CurseForge API Key（官方源需要）')
        form.addRow('CurseForge API Key',self.cf_key)
        bl.addLayout(form)
        bl.addLayout(row(button('保存网络配置',self.save_network,True),button('测试四个服务',self.test_sources),button('清除 API Key',self.clear_cf_key)))
        layout.addWidget(box)
        note=label('BMCLAPI：版本、本体、Java、运行库、assets、加载器。\nMCIM：Modrinth / CurseForge 信息与文件。认证请求不会转发给镜像。\n未完成文件保留 .part 断点；重试时按校验值检查。取消任务后可重新加入队列继续。','muted')
        note.setWordWrap(True)
        layout.addWidget(note)
        self.source_results=QTextEdit()
        self.source_results.setReadOnly(True)
        layout.addWidget(self.source_results,1)

    def task_page(self,layout):
        self.task_tabs=QTabWidget()
        queue_page=QWidget()
        ql=QVBoxLayout(queue_page)
        ql.addWidget(label('下载任务排队执行；任务内的依赖使用并发下载。取消时保留文件断点。','muted'))
        self.queue_list=QListWidget()
        ql.addWidget(self.queue_list)
        ql.addLayout(row(button('继续队列',self.run_next),button('移除所选',self.remove_queued),button('优先所选',self.prioritize_queued),button('停止并清空队列',self.stop_all)))
        self.history_list=QListWidget()
        ql.addWidget(label('最近任务','eyebrow'))
        ql.addWidget(self.history_list)
        self.task_tabs.addTab(queue_page,'下载任务')
        roots=QWidget()
        rl=QVBoxLayout(roots)
        self.root_list=QListWidget()
        rl.addWidget(self.root_list)
        rl.addLayout(row(button('添加已有目录',self.add_root),button('切换目录',self.switch_root),button('打开目录',self.open_root),button('忘记目录',self.forget_root)))
        rl.addWidget(label('仅移除列表记录，不删除磁盘内容。每个整合包有独立目录与依赖。','muted'))
        self.task_tabs.addTab(roots,'游戏目录 / 实例')
        help_page=QWidget()
        hl=QVBoxLayout(help_page)
        help_text=QTextEdit()
        help_text.setReadOnly(True)
        help_text.setPlainText('使用帮助\n\n1. 添加账户 → 获取版本列表 → 选择加载器 → 安装 → 启动。安装同时补齐依赖与所需 Java。\n\n2. 国内下载慢：在下载与网络中选择国内镜像优先，可配置兼容的 API 根地址。不要将任意赞助文件地址当作游戏镜像。\n\n3. 模组：选择对应加载器与游戏版本。资源中心会下载必需依赖。可检查本地模组更新并查看 JAR 内元数据。\n\n4. 整合包：导入 Modrinth / CurseForge / MultiMC / Prism / HMCL 或标准游戏目录 ZIP。仅解包游戏数据，不执行包内启动脚本。\n\n5. Java：可以手动选择或自动安装官方运行时。高级页可开启启动前补全和自定义参数。\n\n6. 自定义启动前命令只执行你在设置中填写的内容。导入整合包不会自动添加命令。\n\n本程序不提供联机大厅。连接现有 Minecraft 服务器可在高级启动设置填写地址。\n\n本项目独立实现；PCL 参考源码作者为龙腾猫跃及贡献者，源仓库 github.com/Meloong-Git/PCL。当前开发核对范围及未覆盖项见 PCL_SOURCE_AUDIT.md。')
        hl.addWidget(help_text)
        hl.addLayout(row(button('PCL 原项目',lambda:QDesktopServices.openUrl(QUrl('https://github.com/Meloong-Git/PCL'))),button('Minecraft 官网',lambda:QDesktopServices.openUrl(QUrl('https://www.minecraft.net/'))),button('打开启动器日志',lambda:self.open_path(self.log_path.parent))))
        self.task_tabs.addTab(help_page,'帮助与关于')
        layout.addWidget(self.task_tabs)

    def advanced_page(self,layout):
        tabs=QTabWidget()
        widget=QWidget()
        widget.setStyleSheet('background: transparent;')
        form=QFormLayout(widget)
        form.setVerticalSpacing(8)
        self.advanced_fields={}
        self.advanced_scope=QComboBox()
        self.advanced_scope.addItem('全局默认','global')
        self.advanced_scope.addItem('当前启动版本','version')
        self.advanced_scope.currentIndexChanged.connect(self.load_advanced)
        form.addRow('配置范围',self.advanced_scope)
        for key,title in [('auto_memory','按可用内存和模组数量自动分配内存'),('maximize','游戏窗口最大化'),('gpu_preference','为所选 Java 配置 Windows 高性能显卡偏好'),('verify_before_launch','启动前校验并补全游戏依赖'),('install_java','安装游戏后补齐 Java 运行时'),('fullscreen','全屏启动'),('wait_pre_command','等待启动前命令结束')]:
            w=QCheckBox(title)
            self.advanced_fields[key]=w
            form.addRow('',w)
        choices={'gc':[('Java 默认','default'),('G1GC','g1'),('ZGC（Java 17+）','zgc')],
                 'visibility':[('保持显示','keep'),('最小化','minimize'),('隐藏，游戏退出后显示','hide'),('隐藏，游戏退出后关闭','exit_after')],
                 'priority':[('正常','normal'),('高','high'),('低','low')]}
        for key,title in [('gc','垃圾回收器'),('visibility','启动器可见性'),('priority','游戏进程优先级')]:
            w=QComboBox()
            for text,value in choices[key]:w.addItem(text,value)
            self.advanced_fields[key]=w
            form.addRow(title,w)
        for key,title in [('window_title','游戏窗口标题'),('game_args','附加游戏参数'),('server','自动连接服务器'),('pre_command','启动前执行命令')]:
            w=QLineEdit()
            self.advanced_fields[key]=w
            form.addRow(title,w)
        port=QSpinBox()
        port.setRange(1,65535)
        self.advanced_fields['server_port']=port
        form.addRow('服务器端口',port)
        form.addRow(button('保存高级设置',self.save_advanced,True),button('读取所选范围',self.load_advanced))
        scroll=QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setWidget(widget)
        tabs.addTab(scroll,'高级启动')
        look=QWidget()
        fl=QFormLayout(look)
        self.home_text=QLineEdit(self.cfg.data['home_text'])
        self.theme=QComboBox()
        for text,value in [('薄荷绿','mint'),('天空蓝','blue'),('暮光紫','purple')]:self.theme.addItem(text,value)
        self.theme.setCurrentIndex(max(0,self.theme.findData(self.cfg.data['theme'])))
        self.page_animation=QComboBox()
        for text,value in [('DrillIn（钻入，默认）','drillin'),('Entrance（进入）','entrance'),('无动画','none')]:self.page_animation.addItem(text,value)
        self.page_animation.setCurrentIndex(max(0,self.page_animation.findData(self.cfg.data.get('page_animation','drillin'))))
        self.background=QLineEdit(self.cfg.data['background'])
        self.music=QLineEdit(self.cfg.data['music'])
        fl.addRow('主页提示语',self.home_text)
        fl.addRow('配色',self.theme)
        fl.addRow('页面切换动画',self.page_animation)
        bg=QWidget();bg.setLayout(row(self.background,button('选择图片',self.pick_background)))
        fl.addRow('主页背景',bg)
        audio=QWidget();audio.setLayout(row(self.music,button('选择音乐',self.pick_music)))
        fl.addRow('背景音乐',audio)
        fl.addRow(button('保存并应用',self.save_appearance,True),button('播放 / 停止音乐',self.toggle_music))
        note=label('支持本地图片与音频。主题与文字只作用于本程序；不执行远程主页脚本。','muted')
        note.setWordWrap(True)
        fl.addRow(note)
        tabs.addTab(look,'主页与外观')
        layout.addWidget(tabs)
        self.load_advanced()

    def run_task(self,payload,callback=None,title='正在处理'):
        payload=dict(payload)
        if self.game is not None and payload['task'] in DOWNLOAD_TASKS:
            self.show_error('请先保存并退出游戏，再修改或备份文件')
            return
        if self.worker is not None and payload['task'] in DOWNLOAD_TASKS:
            self.pending.append((payload,callback,title))
            self.persist_queue()
            self.refresh_queue()
            self.log('已加入下载队列：'+title)
            return
        if self.worker is not None:
            return super().run_task(payload,callback,title)
        if payload['task'] in {'install','launch','import_pack','mrpack'}:
            options=self.cfg.options(payload.get('version',''))
            for key in ADVANCED_KEYS:payload.setdefault(key,options.get(key,self.cfg.data[key]))
        payload['_network']={key:self.cfg.data[key] for key in NETWORK_KEYS}
        if self.cfg.data.get('cf_key'):
            try:payload['_api_key']=protect(self.cfg.data['cf_key'],True)
            except OSError:
                self.show_error('无法解密 CurseForge API Key，请重新配置')
                return
        self.active_payload={k:v for k,v in payload.items() if k not in {'_api_key','password','refresh_token','access_token','client_token','url','verifier','state','account'}}
        self.active_title=title
        super().run_task(payload,callback,title)
        self.refresh_queue()

    def persist_queue(self):
        self.cfg.data['queue']=[{k:v for k,v in p.items() if k not in {'_api_key','_network'}} for p,_,_ in self.pending]
        self.cfg.data['history']=self.history[-60:]
        self.cfg.save()

    def refresh_queue(self):
        if not hasattr(self,'queue_list'):return
        self.queue_list.clear()
        if self.worker:
            item=QListWidgetItem('▶ 当前：'+getattr(self,'active_title','后台任务'))
            item.setData(Qt.UserRole,-1)
            self.queue_list.addItem(item)
        for i,(payload,_,title) in enumerate(self.pending):
            item=QListWidgetItem(f'{i+1}. {title}\n'+str(payload.get('version',payload.get('project',payload.get('path','')))))
            item.setData(Qt.UserRole,i)
            self.queue_list.addItem(item)
        self.history_list.clear()
        for item in reversed(self.history[-60:]):
            self.history_list.addItem(item['time']+'  '+item['state']+'  '+item['title'])

    def worker_finished(self,code,status):
        title=getattr(self,'active_title','任务')
        if self.worker:self.read_worker()
        success=self.had_result and not self.failed and code==0
        waiting=success and isinstance(self.pending_result,dict) and self.pending_result.get('status')=='needs_manual_files'
        super().worker_finished(code,status)
        self.history.append({'time':time.strftime('%m-%d %H:%M'),'title':title,'state':'等待补充文件' if waiting else '完成' if success else '失败/取消'})
        self.active_payload=None
        self.persist_queue()
        self.refresh_queue()
        if self.pending:QTimer.singleShot(100,self.run_next)

    def run_next(self):
        if self.worker or self.game or not self.pending:return
        payload,callback,title=self.pending.pop(0)
        self.persist_queue()
        if callback is None:
            if payload['task'] in {'install','optifine_install','liteloader_install'}:callback=self.installed
            elif payload['task'] in {'mrpack','import_pack','download_pack'}:callback=self.pack_installed
            else:callback=lambda result:self.log('队列任务完成')
        self.run_task(payload,callback,title)

    def remove_queued(self):
        item=self.queue_list.currentItem()
        if item and item.data(Qt.UserRole)>=0:
            self.pending.pop(item.data(Qt.UserRole))
            self.persist_queue();self.refresh_queue()

    def prioritize_queued(self):
        item=self.queue_list.currentItem()
        if item and item.data(Qt.UserRole)>=0:
            task=self.pending.pop(item.data(Qt.UserRole))
            self.pending.insert(0,task)
            self.persist_queue();self.refresh_queue()

    def stop_all(self):
        self.pending=[]
        self.persist_queue();self.refresh_queue()
        self.cancel_task()

    def save_network(self):
        from .network import Network
        options={}
        for key,w in self.network_fields.items():
            options[key]=w.currentData() if isinstance(w,QComboBox) else w.value() if isinstance(w,QSpinBox) else w.text().strip()
        try:
            Network(options)
            proxy=options.get('proxy','')
            if proxy:
                from urllib.parse import urlsplit
                parsed=urlsplit(proxy)
                if parsed.scheme not in {'http','https'} or not parsed.hostname:raise ValueError('代理地址格式无效')
                if parsed.username or parsed.password:raise ValueError('此版本代理设置不接受内嵌用户名密码')
            if self.cf_key.text().strip():
                self.cfg.data['cf_key']=protect(self.cf_key.text().strip())
                self.cf_key.clear()
                self.cf_key.setPlaceholderText('已加密保存；留空保留')
            self.cfg.data.update(options)
            self.cfg.save()
            self.info('网络配置已保存，新任务将使用此配置')
        except (ValueError,OSError) as exc:self.show_error(exc)

    def clear_cf_key(self):
        self.cfg.data['cf_key']=''
        self.cfg.save()
        self.cf_key.clear();self.cf_key.setPlaceholderText('自己的 CurseForge API Key')

    def test_sources(self):
        def done(results):
            self.source_results.setPlainText('\n'.join(f'{r["name"]}: '+(str(r['ms'])+' ms' if r['ok'] else '不可用 · '+r['error']) for r in results))
        self.run_task({'task':'source_test'},done,'测试官方与国内镜像服务')

    def refresh_roots(self):
        if not hasattr(self,'root_list'):return
        self.root_list.clear()
        roots=list(dict.fromkeys([str(self.cfg.root),*self.cfg.data['game_roots']]))
        self.cfg.data['game_roots']=roots
        for path in roots:
            info=read_json(Path(path)/'instance.json',{})
            item=QListWidgetItem(('● 当前  ' if path==str(self.cfg.root) else '')+info.get('name',Path(path).name)+'\n'+path)
            item.setData(Qt.UserRole,path)
            self.root_list.addItem(item)
        self.cfg.save()

    def add_root(self):
        path=QFileDialog.getExistingDirectory(self,'添加 .minecraft 或实例目录')
        if path:self.cfg.data['game_roots'].append(path);self.refresh_roots()

    def switch_root(self):
        if not self.guard_idle():return
        item=self.root_list.currentItem()
        if item:
            self.cfg.data['root']=item.data(Qt.UserRole)
            self.root_edit.setText(self.cfg.data['root'])
            self.cfg.save();self.refresh_local();self.refresh_roots()
            self.navigate(0)

    def open_root(self):
        item=self.root_list.currentItem()
        if item:self.open_path(item.data(Qt.UserRole))

    def forget_root(self):
        item=self.root_list.currentItem()
        if not item:return
        path=item.data(Qt.UserRole)
        if path==str(self.cfg.root):return self.show_error('先切换到其他目录，再移除此记录')
        self.cfg.data['game_roots']=[p for p in self.cfg.data['game_roots'] if p!=path]
        self.refresh_roots()

    def load_advanced(self):
        if not hasattr(self,'advanced_fields'):return
        options=self.cfg.data
        if self.advanced_scope.currentData()=='version' and self.cfg.data['selected']:options=self.cfg.options(self.cfg.data['selected'])
        for key,w in self.advanced_fields.items():
            value=options.get(key,self.cfg.data[key])
            if isinstance(w,QCheckBox):w.setChecked(bool(value))
            elif isinstance(w,QComboBox):w.setCurrentIndex(max(0,w.findData(value)))
            elif isinstance(w,QSpinBox):w.setValue(value)
            else:w.setText(value)

    def save_advanced(self):
        if not self.guard_idle():return
        target=self.cfg.data
        if self.advanced_scope.currentData()=='version':
            try:version=self.current_version()
            except ValueError as exc:return self.show_error(exc)
            target=self.cfg.version_override(version)
        for key,w in self.advanced_fields.items():
            target[key]=w.isChecked() if isinstance(w,QCheckBox) else w.currentData() if isinstance(w,QComboBox) else w.value() if isinstance(w,QSpinBox) else w.text().strip()
        self.cfg.save();self.info('高级设置已保存')

    def pick_background(self):
        path,_=QFileDialog.getOpenFileName(self,'选择主页背景','','图片 (*.png *.jpg *.jpeg *.webp)')
        if path:self.background.setText(path)

    def pick_music(self):
        path,_=QFileDialog.getOpenFileName(self,'选择音乐','','音频 (*.mp3 *.wav *.ogg *.flac)')
        if path:self.music.setText(path)

    def save_appearance(self):
        self.cfg.data.update(page_animation=self.page_animation.currentData(),home_text=self.home_text.text(),theme=self.theme.currentData(),background=self.background.text().strip(),music=self.music.text().strip())
        self.cfg.save();self.apply_appearance()

    def apply_appearance(self):
        theme=self.cfg.data.get('theme','mint')
        accent={'mint':'#65dfb6','blue':'#71b7ff','purple':'#c0a0ff'}[theme]
        self.setStyleSheet(STYLE.replace('#65dfb6',accent).replace('#7aeac3',accent)+'\nQPushButton#nav { padding: 8px 15px; } QTabBar::tab { background: #1c2c40; padding: 9px; } QTabBar::tab:selected { background: #2c554e; }')
        if self.cfg.data.get('home_text'):self.home_hint.setText(self.cfg.data['home_text'])
        landscape=self.home_hero
        path=self.cfg.data.get('background','')
        landscape.background_pixmap=QPixmap(path) if path and Path(path).is_file() else None
        landscape.update()

    def toggle_music(self):
        from PySide6.QtMultimedia import QMediaPlayer,QAudioOutput
        if not self.music_player:
            self.music_player=QMediaPlayer(self)
            self.music_output=QAudioOutput(self)
            self.music_output.setVolume(.25)
            self.music_player.setAudioOutput(self.music_output)
        if self.music_player.playbackState()==QMediaPlayer.PlayingState:self.music_player.stop();return
        path=self.cfg.data.get('music','')
        if not Path(path).is_file():return self.show_error('先选择并保存本地音乐文件')
        self.music_player.setSource(QUrl.fromLocalFile(path))
        self.music_player.setLoops(QMediaPlayer.Infinite)
        self.music_player.play()

    def search_resources(self,step=0):
        if isinstance(step,bool):step=0
        page=max(0,self.resource_page+step) if step else 0
        filters=dict(kind=self.resource_kind.currentData(),game=self.resource_game.text().strip(),loader=self.resource_loader.currentText(),query=self.resource_query.text().strip(),platform=self.resource_platform.currentData(),sort=self.resource_sort.currentData())
        def loaded(result):
            self.resource_page=page
            self.resource_list.clear()
            for hit in result['hits']:
                item=QListWidgetItem(f'{hit["title"]}  ·  {hit["platform"]}  ·  ↓ {hit["downloads"]:,}\n{hit["description"][:150]}')
                item.setData(Qt.UserRole,{**hit,'_filters':filters})
                self.resource_list.addItem(item)
            self.task_status.setText(f'第 {page+1} 页 · 共 {result["total_hits"]} 个结果')
        self.run_task(dict(task='search',offset=page*30,**filters),loaded,'搜索社区资源')

    def open_resource(self):
        item=self.resource_list.currentItem()
        if not item:return
        hit=item.data(Qt.UserRole)
        url=hit.get('website') or f'https://modrinth.com/{hit["project_type"]}/{hit["slug"]}'
        QDesktopServices.openUrl(QUrl(url))

    def install_resource(self):
        item=self.resource_list.currentItem()
        if not item:return
        hit=item.data(Qt.UserRole)
        filters=hit['_filters']
        kind=filters['kind']
        try:
            if kind=='modpack':
                target=self.cfg.root/'.launcher-downloads'
            else:
                version=self.current_version()
                metadata=resolve_version(self.cfg.root,version)
                if not filters['game'] or filters['game']!=metadata['base_version']:raise ValueError('先按当前启动版本重新筛选资源')
                if kind=='mod':
                    actual=next((x for x in ['fabric','quilt','neoforge','forge'] if x in version.lower()),'')
                    if actual!=filters['loader']:raise ValueError('当前启动版本的加载器与筛选条件不匹配')
                target=self.game_dir(version)
                if kind=='datapack':
                    world=QFileDialog.getExistingDirectory(self,'选择存档目录（含 level.dat）',str(target/'saves'))
                    if not world:return
                    if not (Path(world)/'level.dat').is_file():raise ValueError('所选目录不是有效存档目录')
                    target=Path(world)
            if QMessageBox.question(self,'安装资源',f'下载 {hit["title"]} 及必需依赖？\n目标：{target}')!=QMessageBox.Yes:return
            def done(result):
                if result.get('pack_path'):QTimer.singleShot(0,lambda:self.import_pack_path(result['pack_path']))
                else:self.info('已下载 '+str(len(result['files']))+' 个文件')
            self.run_task(dict(task='resource',project=hit['project_id'],game_dir=str(target),**{k:filters[k] for k in ['game','loader','kind','platform']}),done,'下载 '+hit['title'])
        except ValueError as exc:self.show_error(exc)

    def import_pack(self):
        from .pack_destination import pick_pack_archive
        parent=self.window() if self.isVisible() else self.home_hero.window()
        path=pick_pack_archive(parent,self.cfg.root.parent)
        if path:self.import_pack_path(path)

    def import_pack_path(self,path,base=None):
        if not self.guard_idle():return
        # Resume the same archive at its previous explicit destination, without
        # requiring it to be empty after a partially completed installation.
        for pending in self.cfg.data.get('pending_pack_imports',[]):
            retry=pending.get('retry',{})
            if Path(retry.get('path','')).resolve()==Path(path).resolve():
                self.run_task(retry,self.pack_installed,'继续安装整合包');return
        from .pack_destination import pick_pack_destination,empty_pack_destination
        parent=self.window() if self.isVisible() else self.home_hero.window()
        selected=pick_pack_destination(parent,base or self.cfg.root.parent)
        if not selected:return
        try:target=empty_pack_destination(selected)
        except (ValueError,OSError) as exc:self.show_error(str(exc));return
        self.run_task(dict(task='import_pack',path=path,root=str(target),game_dir=str(target/'game'),java=self.cfg.data['java'],require_empty=True),self.pack_installed,'导入整合包并下载依赖')

    def pack_installed(self,result):
        if result.get('status')=='needs_manual_files':
            result['retry'].pop('require_empty',None)
            pending=self.cfg.data.setdefault('pending_pack_imports',[])
            pending[:]=[item for item in pending if item.get('game_dir')!=result['game_dir']];pending.append(result);self.cfg.save()
            names='、'.join(item['name'] for item in result['missing_files'])
            self.task_status.setText(f"仍有 {len(result['missing_files'])} 个文件暂不可用，安装进度已保存")
            self.task_status.setToolTip(names)
            self.log('自动检索未找到校验一致的文件：'+names)
            return
        root=Path(result['root']).resolve();version=result['version']
        previous=str(self.cfg.root)
        self.cfg.data['pending_pack_imports']=[item for item in self.cfg.data.get('pending_pack_imports',[]) if Path(item.get('game_dir','')).resolve()!=Path(result['game_dir']).resolve()]
        self.cfg.data['game_roots']=list(dict.fromkeys([*self.cfg.data['game_roots'],previous,str(root)]))
        self.cfg.data.update(root=str(root),selected=version,resource_target_root=str(root),resource_target_version=version)
        self.cfg.version_override(version,root)['game_dir']=str(Path(result['game_dir']).resolve())
        if result.get('pack_name'):self.cfg.metadata(version,root,create=True)['name']=result['pack_name']
        self.cfg.save();self.root_edit.setText(str(root))
        host=self.home_hero.window()
        selector=getattr(host,'version_selection',None)
        if selector is not None:selector.folder=root
        self.installed(result);self.refresh_roots()

    def export_pack(self):
        try:
            version=self.current_version(True)
            target,_=QFileDialog.getSaveFileName(self,'导出 Modrinth 整合包',version+'.mrpack','Modrinth Pack (*.mrpack)')
            if not target:return
            name,ok=QInputDialog.getText(self,'整合包名称','名称',text=version)
            if not ok:return
            include=QMessageBox.question(self,'包含存档','是否将存档也打包进 overrides？',QMessageBox.Yes|QMessageBox.No,QMessageBox.No)==QMessageBox.Yes
            self.run_task(dict(task='export_pack',root=str(self.cfg.root),version=version,game_dir=str(self.game_dir(version)),target=target,name=name,include_saves=include),lambda r:self.info('已导出：'+r['path']),'导出标准整合包')
        except ValueError as exc:self.show_error(exc)

    def rename_instance(self):
        name,ok=QInputDialog.getText(self,'实例显示名','给当前游戏目录设置名称：')
        if ok and name.strip():
            path=self.cfg.root/'instance.json'
            info=read_json(path,{})
            info['name']=name.strip();write_json(path,info);self.refresh_roots()

    def audit_dependencies(self):
        try:
            version=self.current_version(True)
            def done(result):
                lines=[f'检查文件：{result["checked"]}，异常：{len(result["problems"])}']
                lines += [x['state']+'  '+x['path'] for x in result['problems'][:500]]
                self.text_dialog('依赖校验结果','\n'.join(lines)+'\n\n可点击「补全文件」修复；Java 也可以单独安装。')
            self.run_task(dict(task='dependency_audit',root=str(self.cfg.root),version=version),done,'校验本体、资源和依赖')
        except ValueError as exc:self.show_error(exc)

    def install_runtime(self):
        def loaded(components):
            selected,ok=QInputDialog.getItem(self,'安装 Java','选择官方 Java 运行时组件：',components,0,False)
            if ok:QTimer.singleShot(0,lambda:self.run_task(dict(task='java_runtime',root=str(self.cfg.root),component=selected),lambda r:self.info('Java 已安装：'+str(r['path'])),'下载并校验 Java 运行时'))
        self.run_task({'task':'runtime_list'},loaded,'获取 Java 运行时列表')

    def optifine_dialog(self):
        game=self.resource_game.text().strip()
        def loaded(entries):
            if not entries:return self.info('所选版本没有可用 OptiFine 条目')
            names=[e.get('filename',e.get('type','')+' '+e.get('patch','')) for e in entries]
            choice,ok=QInputDialog.getItem(self,'OptiFine','选择版本；调用原版安装逻辑并补全依赖：',names,0,False)
            if not ok:return
            QTimer.singleShot(0,lambda:self.run_task(dict(task='optifine_install',root=str(self.cfg.root),item=entries[names.index(choice)],java=self.cfg.data['java']),self.installed,'安装 OptiFine 并补全依赖'))
        import minecraft_launcher_lib as mc
        self.run_task(dict(task='optifine_list',game=game),loaded,'查询 OptiFine 版本')

    def text_dialog(self,title,text):
        dialog = FluentFormDialog(self, title, 700)
        editor = QTextEdit()
        editor.setReadOnly(True)
        editor.setPlainText(text)
        editor.setMinimumHeight(330)
        dialog.viewLayout.addWidget(editor)
        dialog.use_close_button()
        dialog.exec()

    def inspect_mods(self):
        try:
            self.run_task(dict(task='inspect_mods',game_dir=str(self.game_dir(self.current_version()))),lambda r:self.text_dialog('模组元数据与依赖',json.dumps(r,ensure_ascii=False,indent=2)),'读取本地模组元数据')
        except ValueError as exc:self.show_error(exc)

    def remove_mod(self):
        if not self.guard_idle():return
        item=self.mod_list.currentItem()
        if not item:return
        file=Path(item.data(Qt.UserRole))
        destination=file.parent/'.removed'/(file.name+'-'+str(int(time.time())))
        if QMessageBox.question(self,'移除模组','移至 mods/.removed 保留备份：'+file.name+'？')==QMessageBox.Yes:
            destination.parent.mkdir(parents=True,exist_ok=True)
            file.rename(destination);self.refresh_mods()

    def check_mod_updates(self):
        try:
            version=self.current_version()
            game=self.game_dir(version)
            base=resolve_version(self.cfg.root,version)['base_version']
            loader=next((x for x in ['fabric','quilt','neoforge','forge'] if x in version.lower()),'')
            if not loader:raise ValueError('请选择可安装模组的版本')
            def loaded(items):
                if not items:return self.info('未发现可识别模组的更新；当前使用 Modrinth 文件哈希匹配。')
                names=[f'{i["file"]}: {i["old"]} → {i["new"]}' for i in items]
                chosen,ok=QInputDialog.getItem(self,'可用模组更新','选择要更新的模组：',names,0,False)
                if not ok:return
                item=items[names.index(chosen)]
                old=safe_child(game/'mods',item['file'])
                def installed(result):
                    if old.exists() and str(old) not in result['files']:
                        disabled=old.with_name(old.name+'.disabled')
                        if not disabled.exists():old.rename(disabled)
                    self.refresh_mods();self.info('模组已更新；旧版本已禁用保留')
                QTimer.singleShot(0,lambda:self.run_task(dict(task='resource',project=item['project'],resource_version=item['version'],kind='mod',game=base,loader=loader,platform='modrinth',game_dir=str(game)),installed,'更新模组与依赖'))
            self.run_task(dict(task='mod_updates',game_dir=str(game),game=base,loader=loader),loaded,'通过文件哈希检查模组更新')
        except ValueError as exc:self.show_error(exc)

    def refresh_accounts(self):
        super().refresh_accounts()
        for i,account in enumerate(self.cfg.data['accounts']):
            if account['kind'] in {'yggdrasil','nide'}:
                self.account_list.item(i).setText(('● 当前  ' if account['id']==self.cfg.data['active'] else '○  ')+account['name']+'  ·  第三方认证\n'+account['server'])

    def add_ygg(self):
        dialog = FluentFormDialog(self, '第三方 Yggdrasil 账户', 560)
        layout = dialog.viewLayout
        form = QFormLayout()
        server=QLineEdit('https://littleskin.cn/api/yggdrasil')
        username=QLineEdit();password=QLineEdit();password.setEchoMode(QLineEdit.Password)
        nide=QCheckBox('统一通行证（下方填写服务器 ID）')
        form.addRow('',nide)
        for title,w in [('HTTPS API 根地址 / 服务器 ID',server),('用户名 / 邮箱',username),('密码',password)]:form.addRow(title,w)
        layout.addLayout(form)
        note=label('密码只发送给你填写的认证服务，不保存到设置。刷新凭据使用 DPAPI 加密。','muted');note.setWordWrap(True);layout.addWidget(note)
        if not dialog.exec():return
        from .auth import api_root
        server_id=server.text().strip()
        try:
            if nide.isChecked():
                import re
                if not re.fullmatch(r'[0-9a-fA-F]{32}',server_id):raise ValueError('服务器 ID 必须为 32 位十六进制字符')
                root='https://auth.mc-user.com:233/'+server_id+'/'
            else:root=api_root(server_id)
        except ValueError as exc:return self.show_error(exc)
        payload=dict(task='ygg_login',server=root,username=username.text().strip(),password=password.text())
        password.clear()
        def done(result):
            names=[p['name'] for p in result['profiles']]
            name,ok=QInputDialog.getItem(self,'选择角色','角色',names,0,False)
            if not ok:return
            profile=result['profiles'][names.index(name)]
            account=dict(id=profile['id'],name=profile['name'],kind='yggdrasil',server=result['server'],access=protect(result['access_token']),client=protect(result['client_token']))
            if nide.isChecked():account.update(kind='nide',server_id=server_id)
            self.cfg.data['accounts']=[a for a in self.cfg.data['accounts'] if a['id']!=account['id']]
            self.cfg.data['accounts'].append(account);self.cfg.data['active']=account['id'];self.cfg.save();self.refresh_accounts()
        self.run_task(payload,done,'登录第三方认证服务')

    def store_ygg_refresh(self,profile):
        account=next((a for a in self.cfg.data['accounts'] if a['id']==profile['id'] and a['kind'] in {'yggdrasil','nide'}),None)
        if account:
            account.update(name=profile['name'],access=protect(profile['access_token']),client=protect(profile['client_token']))
            self.secrets.extend([profile['access_token'],profile['client_token']])
            self.cfg.save();self.refresh_accounts()

    def active_account(self):
        return next((a for a in self.cfg.data['accounts'] if a['id']==self.cfg.data['active']),None)

    def launch(self):
        if not self.guard_idle():return
        try:
            version=self.current_version()
            account=self.active_account()
            if not account:self.navigate(5);raise ValueError('请先添加账户')
            options=self.cfg.options(version)
            from .version_actions import validate_login_mode
            validate_login_mode(options.get('login_mode','follow'),account['kind'])
            keys=['java','jvm','memory','width','height','client_id','redirect','custom_info','optimize_memory',*ADVANCED_KEYS]
            payload={key:options.get(key,self.cfg.data[key]) for key in keys}
            self.launch_options=dict(payload)
            payload.update(task='launch',version=version,root=str(self.cfg.root),game_dir=str(self.game_dir(version)),account=account)
            if account['kind']=='microsoft':
                payload['client_id']=account.get('client_id',payload['client_id'])
                payload['redirect']=account.get('redirect',payload['redirect'])
                payload['refresh_token']=protect(account['refresh'],True)
                self.secrets.append(payload['refresh_token'])
            elif account['kind'] in {'yggdrasil','nide'}:
                payload['access_token']=protect(account['access'],True)
                payload['client_token']=protect(account['client'],True)
                self.secrets.extend([payload['access_token'],payload['client_token']])
            self.run_task(payload,self.start_game,'校验、补全依赖并准备启动')
        except (ValueError,OSError,RuntimeError) as exc:self.show_error(exc)

    def start_game(self,result):
        super().start_game(result)
        proc=self.game
        opts=getattr(self,'launch_options',{})
        def started():
            if opts.get('gpu_preference'):
                from .platform_features import set_gpu_preference
                try:set_gpu_preference(result['command'][0])
                except OSError as e:self.log('无法设置显卡偏好：'+type(e).__name__)
            if opts.get('window_title') or opts.get('maximize'):
                from .platform_features import set_game_window
                timer=QTimer(proc);timer.setInterval(1000)
                attempts=[0]
                def apply_window():
                    attempts[0]+=1
                    if self.game is None or attempts[0]>60 or set_game_window(proc.processId(),opts.get('window_title',''),opts.get('maximize',False)):timer.stop()
                timer.timeout.connect(apply_window);timer.start()
            if os.name=='nt' and opts.get('priority','normal')!='normal':
                import ctypes
                from ctypes import wintypes
                kernel=ctypes.WinDLL('kernel32',use_last_error=True)
                kernel.OpenProcess.argtypes=[wintypes.DWORD,wintypes.BOOL,wintypes.DWORD]
                kernel.OpenProcess.restype=wintypes.HANDLE
                kernel.SetPriorityClass.argtypes=[wintypes.HANDLE,wintypes.DWORD]
                kernel.CloseHandle.argtypes=[wintypes.HANDLE]
                handle=kernel.OpenProcess(0x0200,False,proc.processId())
                if handle:
                    kernel.SetPriorityClass(handle,0x80 if opts['priority']=='high' else 0x40);kernel.CloseHandle(handle)
            visibility=opts.get('visibility','keep')
            if visibility=='minimize':self.showMinimized()
            elif visibility in {'hide','exit_after'}:self.hide()
        def finished(*_):
            visibility=opts.get('visibility','keep')
            if visibility=='exit_after':self.close()
            elif visibility=='hide':self.showNormal()
            if self.pending:QTimer.singleShot(100,self.run_next)
        proc.started.connect(started);proc.finished.connect(finished)

    def skin_task(self,operation,extra=None,callback=None):
        account=self.active_account()
        if not account or account['kind']!='microsoft':return self.show_error('请先设为当前微软正版账户；第三方皮肤请在认证站管理')
        try:
            payload=dict(task='profile',operation=operation,client_id=account.get('client_id',self.cfg.data['client_id']),redirect=account.get('redirect',self.cfg.data['redirect']),refresh_token=protect(account['refresh'],True))
            payload.update(extra or {})
            self.run_task(payload,callback or (lambda _:self.info('账户操作已完成')),'刷新账户并操作皮肤 / 披风')
        except OSError as exc:self.show_error(exc)

    def skin_dialog(self):
        def loaded(profile):
            dialog = FluentFormDialog(self, '正版皮肤与披风 · ' + profile.get('name', ''), 590)
            layout = dialog.viewLayout
            display=QTextEdit();display.setReadOnly(True);display.setMinimumHeight(180)
            skins=profile.get('skins',[])
            active=next((skin for skin in skins if skin.get('state')=='ACTIVE'),skins[0] if skins else {})
            model='纤细手臂' if active.get('variant')=='SLIM' else '标准手臂'
            cape_names=[cape.get('alias','已拥有的披风') for cape in profile.get('capes',[])]
            display.setPlainText('玩家：'+profile.get('name','')+'\n\n皮肤模型：'+model+'\n\n披风：'+('、'.join(cape_names) or '暂无披风')+'\n\n可上传新的 PNG 皮肤、重置为默认皮肤，或切换账户已拥有的披风。')
            layout.addWidget(display)
            def upload():
                path,_=QFileDialog.getOpenFileName(dialog,'选择皮肤','','PNG (*.png)')
                if not path:return
                image=QImage(path)
                if image.width()!=64 or image.height() not in {32,64}:return self.show_error('请选择 64×64 或 64×32 PNG')
                model,ok=QInputDialog.getItem(dialog,'模型','模型',['classic','slim'],0,False)
                if ok:dialog.accept();QTimer.singleShot(0,lambda:self.skin_task('upload_skin',{'path':path,'variant':model}))
            def reset():dialog.accept();QTimer.singleShot(0,lambda:self.skin_task('reset_skin'))
            def cape():
                capes=profile.get('capes',[])
                if not capes:return self.info('此账户没有可用披风')
                selected,ok=QInputDialog.getItem(dialog,'选择披风','已拥有的披风',[c.get('alias',c['id']) for c in capes],0,False)
                if ok:
                    item=next(c for c in capes if c.get('alias',c['id'])==selected)
                    dialog.accept();QTimer.singleShot(0,lambda:self.skin_task('cape',{'cape_id':item['id']}))
            def hide_cape():dialog.accept();QTimer.singleShot(0,lambda:self.skin_task('hide_cape'))
            layout.addLayout(row(button('上传皮肤',upload),button('重置皮肤',reset),button('切换披风',cape),button('隐藏披风',hide_cape)))
            dialog.use_close_button()
            dialog.exec()
        self.skin_task('profile',callback=loaded)

    def offline_skin(self):
        try:
            version=self.current_version()
            path,_=QFileDialog.getOpenFileName(self,'生成离线皮肤资源包','','PNG (*.png)')
            if not path:return
            self.run_task(dict(task='offline_skin',game_dir=str(self.game_dir(version)),path=path),lambda r:self.info('已生成：'+r['path']+'\n请在游戏内启用此资源包；本地皮肤替换不等同于服务器皮肤服务，部分版本可能不支持。'),'生成本地离线皮肤资源包')
        except ValueError as exc:self.show_error(exc)

    def liteloader_dialog(self):
        game=self.resource_game.text().strip()
        def loaded(entries):
            if not entries:return self.info('所选 Minecraft 版本没有 LiteLoader')
            names=[e['mcversion']+' · '+e['version']+' · '+e['type'] for e in entries]
            choice,ok=QInputDialog.getItem(self,'LiteLoader','选择旧版加载器',names,0,False)
            if ok:QTimer.singleShot(0,lambda:self.run_task(dict(task='liteloader_install',root=str(self.cfg.root),item=entries[names.index(choice)]),self.installed,'安装 LiteLoader 并补全依赖'))
        self.run_task(dict(task='liteloader_list',game=game),loaded,'查询 LiteLoader 版本')

    def installed(self,result):
        payload=getattr(self,'active_payload',None) or {}
        root=payload.get('root')
        if root and root!=str(self.cfg.root):
            self.cfg.data['game_roots'].append(str(self.cfg.root))
            self.cfg.data['root']=root
            self.root_edit.setText(root)
        super().installed(result)
        if hasattr(self,'root_list'):self.refresh_roots()

    def failed_start(self,proc):
        title=getattr(self,'active_title','任务')
        super().failed_start(proc)
        self.history.append({'time':time.strftime('%m-%d %H:%M'),'title':title,'state':'无法启动'})
        self.active_payload=None
        self.persist_queue();self.refresh_queue()
        if self.pending:QTimer.singleShot(100,self.run_next)
