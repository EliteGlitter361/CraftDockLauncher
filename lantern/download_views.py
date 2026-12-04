"""Independent category browsers with isolated filters and search results."""
from PySide6.QtCore import Qt,QSize,QRectF,QRect,QTimer
from PySide6.QtGui import QColor,QFont,QPainter,QPen,QPainterPath,QFontMetrics
from PySide6.QtWidgets import QWidget,QVBoxLayout,QHBoxLayout,QListWidgetItem,QStyledItemDelegate,QStyle,QSizePolicy,QGridLayout
from .fluent_dialogs import FluentFileDialog as QFileDialog
from .qt_image_backend import install_qt_image_backend
install_qt_image_backend()
from qfluentwidgets import LineEdit,ComboBox,ListWidget,PushButton,PrimaryPushButton,SimpleCardWidget,FluentIcon,EditableComboBox,IndeterminateProgressRing,getFont,CheckBox
from qfluentwidgets.components.widgets.list_view import ListItemDelegate
from .fluent_components import SurfaceCard
from .page_transitions import TransitionStack
from .resource_images import ResourceImageCache
from .cover_resolver import CoverResolver
from .resource_controls import TaskLoadingView,CompactPager,ResourceDetails
from .mcmod import annotate
from .resource_names import resource_name
from . import ui
from pathlib import Path
from .extended import ExtendedLauncher

CATEGORIES=[('mod','Mod','为游戏添加新的功能和玩法'),('modpack','整合包','下载并安装完整配置的游戏实例'),('datapack','数据包','为存档添加规则、配方和内容'),('resourcepack','资源包','更换方块、物品、声音与界面'),('shader','光影包','改变游戏光照、阴影与水面效果')]


def draw_category(painter,kind,rect,color):
    icons={'vanilla':FluentIcon.GAME,'mod':FluentIcon.APPLICATION,'modpack':FluentIcon.FOLDER,'datapack':FluentIcon.TILES,'resourcepack':FluentIcon.PHOTO,'shader':FluentIcon.BRIGHTNESS}
    icons[kind].render(painter,rect,fill=color)


def one_line(value):return ' '.join(str(value or '').split())


def download_count(value):
    number=max(0,int(value or 0))
    return (f'{number/100_000_000:.2f} 亿' if number>=100_000_000 else f'{number/10_000:.1f} 万' if number>=10_000 else str(number))


def resource_metadata(hit):
    from datetime import datetime,timezone
    loaders=hit.get('loaders') or [c for c in hit.get('categories',[]) if c in {'fabric','forge','quilt','neoforge'}]
    label=' / '.join({'fabric':'Fabric','forge':'Forge','neoforge':'NeoForge','quilt':'Quilt'}.get(c,c) for c in loaders)
    versions=hit.get('versions') or []
    if versions:
        import re
        releases=[v for v in versions if re.fullmatch(r'\d+(?:\.\d+)+',v)]
        if releases:
            ordered=sorted(releases,key=lambda v:tuple(map(int,v.split('.'))))
            label+='  '+(ordered[0] if len(ordered)==1 else ordered[0]+' … '+ordered[-1])
        else:label+='  '+one_line(versions[-1])
    updated=''
    try:
        days=max(0,(datetime.now(timezone.utc)-datetime.fromisoformat(hit.get('modified','').replace('Z','+00:00'))).days)
        updated='今天更新' if days==0 else str(days)+' 天前'
    except (ValueError,TypeError):pass
    platform='Modrinth' if hit.get('platform')=='modrinth' else 'CurseForge'
    return [one_line(label).strip(),download_count(hit.get('downloads',0)),updated,platform]


class ResourceDelegate(ListItemDelegate):
    def __init__(self,kind,parent=None,images=None):
        super().__init__(parent);self.kind=kind;self.images=images
    def sizeHint(self,option,index):return QSize(160,84)
    def paint(self,painter,option,index):
        hit=index.data(Qt.UserRole) or {}
        painter.save();painter.setRenderHint(QPainter.Antialiasing)
        painter.setClipRect(option.rect)
        rect=option.rect.adjusted(1,3,-2,-3)
        selected=bool(option.state & QStyle.State_Selected)
        hovered=bool(option.state & QStyle.State_MouseOver) or index.row()==self.hoverRow
        painter.setPen(QPen(QColor('#bad9f6' if selected else '#edf0f3')))
        painter.setBrush(QColor('#eef6ff' if selected else '#f6faff' if hovered else '#ffffff'));painter.drawRoundedRect(rect,7,7)
        icon=QRectF(rect.x()+10,rect.y()+(rect.height()-52)/2,52,52)
        image=next((pix for url in [hit.get('icon_url',''),*hit.get('icon_urls',[])] if (pix:=self.images.pixmap(url)) is not None),None) if self.images else None
        if image is not None:
            painter.save();path=QPainterPath();path.addRoundedRect(icon,6,6);painter.setClipPath(path,Qt.IntersectClip)
            painter.setRenderHint(QPainter.SmoothPixmapTransform)
            fitted=image.size().scaled(QSize(52,52),Qt.KeepAspectRatio)
            target=QRectF(icon.x()+(52-fitted.width())/2,icon.y()+(52-fitted.height())/2,fitted.width(),fitted.height())
            painter.drawPixmap(target,image,QRectF(image.rect()));painter.restore()
        else:
            painter.setPen(Qt.NoPen);painter.setBrush(QColor('#eff6fd'));painter.drawRoundedRect(icon,6,6)
            draw_category(painter,self.kind,icon.adjusted(13,13,-13,-13),'#5485ad')
        x=rect.x()+72;width=max(1,rect.width()-84);y=rect.y()+7
        painter.setFont(getFont(14));metrics=painter.fontMetrics();height=metrics.height()
        painter.setPen(QColor('#293b4b'))
        painter.drawText(QRect(x,y,width,height),Qt.AlignVCenter|Qt.AlignLeft,metrics.elidedText(resource_name(hit),Qt.ElideRight,width))
        y+=height+2;painter.setFont(getFont(12));metrics=painter.fontMetrics();height=metrics.height()
        painter.setPen(QColor('#8b939b'))
        cursor=x
        translations={'optimization':'性能优化','performance':'性能优化','technology':'科技','utility':'实用','adventure':'冒险','magic':'魔法','worldgen':'世界生成','mobs':'生物'}
        tags=[one_line(c) for c in hit.get('categories',[]) if c.lower() not in {'fabric','forge','quilt','neoforge'}][:2]
        for tag in tags:
            text=translations.get(tag.lower(),tag);chip=min(metrics.horizontalAdvance(text)+8,max(1,width//5))
            if cursor+chip>x+width//3:break
            painter.setPen(Qt.NoPen);painter.setBrush(QColor('#eef0f2'));painter.drawRoundedRect(QRectF(cursor,y,chip,height),2,2)
            painter.setPen(QColor('#888f96'));painter.drawText(QRect(cursor+4,y,chip-8,height),Qt.AlignVCenter|Qt.AlignLeft,metrics.elidedText(text,Qt.ElideRight,max(1,chip-8)))
            cursor+=chip+5
        painter.setPen(QColor('#8b939b'))
        available=max(1,x+width-cursor)
        painter.drawText(QRect(cursor,y,available,height),Qt.AlignVCenter|Qt.AlignLeft,metrics.elidedText(one_line(hit.get('description','')),Qt.ElideRight,available))
        y+=height+2;painter.setPen(QColor('#939aa2'))
        # Each metadata cell has its own clip and ellipsis, including narrow windows.
        metadata=resource_metadata(hit);weights=[.38,.20,.20,.22];cursor=x
        for text,weight,icon_name in zip(metadata,weights,['SETTING','DOWNLOAD','HISTORY','GLOBE']):
            cell=max(1,int(width*weight));glyph=getattr(FluentIcon,icon_name,FluentIcon.INFO)
            painter.save();painter.setClipRect(QRect(cursor,y,cell,height),Qt.IntersectClip)
            if text:
                glyph.render(painter,QRectF(cursor,y+2,12,12),fill='#939aa2')
                painter.drawText(QRect(cursor+16,y,max(1,cell-22),height),Qt.AlignVCenter|Qt.AlignLeft,metrics.elidedText(text,Qt.ElideRight,max(1,cell-22)))
            painter.restore();cursor+=cell
        painter.restore()


class ResourceBrowser(QWidget):
    def __init__(self,controller,kind,title,description):
        super().__init__();self.controller=controller;self.kind=kind;self.resource_page=0;self.searching=False;self.revision=0;self.detail_page=None;self._selection_signature=None;self._recent_downloads=set()
        self.outer_layout=QVBoxLayout(self);self.outer_layout.setContentsMargins(0,0,0,0)
        self.page_stack=TransitionStack(self);self.outer_layout.addWidget(self.page_stack);self.search_body=QWidget(self);self.page_stack.addWidget(self.search_body)
        layout=QVBoxLayout(self.search_body);layout.setContentsMargins(24,20,24,18);layout.setSpacing(12)
        card=SurfaceCard();form=QVBoxLayout(card);form.setContentsMargins(20,16,20,18);form.setSpacing(14)
        form.addWidget(ui.label('搜索 '+title,'sectionTitle'))
        grid=QGridLayout();grid.setHorizontalSpacing(14);grid.setVerticalSpacing(12);grid.setColumnStretch(1,5);grid.setColumnStretch(3,2)
        self.resource_query=LineEdit();self.resource_query.setPlaceholderText('中文名 / 英文名 / 缩写' if kind=='mod' else '资源名称');self.resource_query.returnPressed.connect(self.search_resources)
        self.resource_game=EditableComboBox();self.resource_game.addItem('全部（也可自行输入）');self.resource_game.setPlaceholderText('全部（也可自行输入）');self.resource_game.setText('');self.resource_game.setMinimumWidth(0);self.resource_game.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Fixed)
        self.resource_loader=ComboBox(self)
        for text,key in [('任意 Mod 加载器',''),('Forge','forge'),('NeoForge','neoforge'),('Fabric','fabric'),('Quilt','quilt'),('LiteLoader','liteloader')]:self.resource_loader.addItem(text,userData=key)
        self.resource_platform=ComboBox()
        for text,key in [('全部','all'),('Modrinth','modrinth'),('CurseForge','curseforge')]:self.resource_platform.addItem(text,userData=key)
        self.resource_sort=ComboBox()
        for text,key in [('相关度','relevance'),('下载最多','downloads'),('最近更新','updated'),('最新发布','newest')]:self.resource_sort.addItem(text,userData=key)
        grid.addWidget(ui.label('名称'),0,0);grid.addWidget(self.resource_query,0,1);grid.addWidget(ui.label('来源'),0,2);grid.addWidget(self.resource_platform,0,3)
        game_row=QWidget(self);game_layout=QHBoxLayout(game_row);game_layout.setContentsMargins(0,0,0,0);game_layout.setSpacing(10);game_layout.addWidget(self.resource_game,1);game_layout.addWidget(self.resource_loader,1)
        grid.addWidget(ui.label('版本'),1,0);grid.addWidget(game_row,1,1);grid.addWidget(ui.label('排序'),1,2);grid.addWidget(self.resource_sort,1,3)
        self.resource_game.textChanged.connect(self.update_loader_visibility);self.update_loader_visibility()
        form.addLayout(grid);row=QHBoxLayout()
        search=PrimaryPushButton('搜索');search.setMinimumWidth(110);search.clicked.connect(self.search_resources)
        reset=PushButton('重置条件');reset.setMinimumWidth(110);reset.clicked.connect(self.reset_filters)
        row.addWidget(search);row.addWidget(reset)
        if kind=='modpack':
            local=PushButton('安装已有整合包');local.clicked.connect(controller.import_pack);row.addWidget(local)
        row.addStretch()
        form.addLayout(row)
        self.search_note=ui.label('','muted');self.search_note.setParent(self);self.search_note.hide()
        layout.addWidget(card)
        self.resource_kind=ComboBox(self);self.resource_kind.addItem(title,userData=kind);self.resource_kind.hide()
        cache_dir=controller.cfg.directory/'cache'/'resource-icons' if hasattr(controller,'cfg') else None
        self.images=ResourceImageCache(cache_dir,self)
        self.cover_resolver=CoverResolver(controller.cfg.directory/'cache' if hasattr(controller,'cfg') else None,self)
        self.cover_resolver.resolved.connect(self._cover_resolved)
        self.images.unavailable.connect(self._cover_failed)
        self.resource_list=ListWidget();self.resource_list.setMouseTracking(True);self.resource_list.setWordWrap(False);self.resource_list.setItemDelegate(ResourceDelegate(kind,self.resource_list,self.images));self.resource_list.setMinimumHeight(100)
        self.images.ready.connect(lambda _url:self.resource_list.viewport().update())
        results=layers=TransitionStack();self.result_layers=layers;layers.addWidget(self.resource_list)
        self.empty=ui.label('搜索你需要的'+title+'\n\n在上方输入关键词，或留空浏览热门项目。','emptyState');self.empty.setAlignment(Qt.AlignCenter);self.empty.setWordWrap(True);self.empty.setAttribute(Qt.WA_TransparentForMouseEvents);layers.addWidget(self.empty)
        self.loading_overlay=TaskLoadingView(getattr(controller,'cancel_task',None));self.spinner=self.loading_overlay.spinner
        layers.addWidget(self.loading_overlay);self.result_layers.setCurrentWidget(self.empty)
        layout.addWidget(results,1)
        self.task_status=ui.label('尚未搜索','muted');self.task_status.setParent(self);self.task_status.hide()
        self.pager=CompactPager();self.previous=self.pager.previous;self.next=self.pager.next
        self.pager.firstRequested.connect(lambda:self.search_resources(0))
        self.pager.previousRequested.connect(lambda:self.search_resources(-1));self.pager.nextRequested.connect(lambda:self.search_resources(1))
        paging=QHBoxLayout();paging.addStretch();paging.addWidget(self.pager);paging.addStretch();layout.addLayout(paging)
        self.website_button=PushButton('项目网页',self);self.website_button.hide()
        self.install_button=PushButton('安装到当前版本',self);self.install_button.hide()
        self.resource_list.itemClicked.connect(self.show_resource_details)
        self.resource_list.setToolTip('点击资源查看详情与安装')
        self.details_dialog=None

    def update_loader_visibility(self,*args):
        game=self.resource_game.text().strip()
        self.resource_loader.setVisible(self.kind=='mod' and bool(game) and not game.startswith('全部'))
        if not game or game.startswith('全部'):self.resource_loader.setCurrentIndex(0)

    def selected_filters(self):
        if not hasattr(self.controller,'cfg'):return ('','')
        from .core import resolve_version
        from .resource_targets import installed_loaders
        cfg=self.cfg;root=cfg.data.get('resource_target_root') or str(cfg.root);version=cfg.data.get('resource_target_version') or cfg.data.get('selected','')
        try:return resolve_version(root,version)['base_version'],next(iter(sorted(installed_loaders(root,version))),'')
        except (ValueError,OSError):
            try:return resolve_version(cfg.root,cfg.data.get('selected',''))['base_version'],next(iter(sorted(installed_loaders(cfg.root,cfg.data.get('selected','')))),'')
            except (ValueError,OSError):return ('','')

    def sync_selected_version(self):
        game,loader=self.selected_filters()
        signature=(game,loader,self.cfg.data.get('resource_target_root','')) if hasattr(self.controller,'cfg') else ('','')
        if signature==self._selection_signature:return
        self._selection_signature=signature
        if game:
            self.resource_game.setText(game);self.resource_loader.setCurrentIndex(max(0,self.resource_loader.findData(loader)))
        self.update_loader_visibility()
        if self.detail_page and self.page_stack.currentWidget() is self.detail_page and game:
            self.detail_page.game=game;self.detail_page.loader=loader if self.kind=='mod' else ''
            self.detail_page.loader_filter.blockSignals(True);self.detail_page.loader_filter.setCurrentIndex(max(0,self.detail_page.loader_filter.findData(self.detail_page.loader)));self.detail_page.loader_filter.blockSignals(False)
            self.detail_page.fetch()

    def show_resource_details(self,item):
        from .resource_detail_page import ResourceDetailPage
        self.resource_list.setCurrentItem(item);hit=dict(item.data(Qt.UserRole));filters=dict(hit.get('_filters',{}))
        game,loader=self.selected_filters();filters['game']=filters.get('game') or game;filters['loader']=filters.get('loader') or loader;hit['_filters']=filters
        if self.detail_page:
            self.detail_page.revision+=1;self.page_stack.removeWidget(self.detail_page);self.detail_page.hide();self.detail_page.deleteLater()
        self.detail_page=ResourceDetailPage(self,hit,self.show_search,self);self.detail_page.hide();self.page_stack.addWidget(self.detail_page)
        self.setMinimumHeight(0)
        self.sync_context(True)
        self.page_stack.setCurrentWidget(self.detail_page)
        self.detail_page.fetch()

    def show_search(self):
        self.setMinimumHeight(0)
        self.sync_context(False)
        self.page_stack.setCurrentWidget(self.search_body,isBack=True)

    def sync_context(self, detail_open):
        window=self.window()
        if hasattr(window,'sync_context_header') and self.isVisible():
            window.sync_context_header(resource_detail=detail_open)
            self.outer_layout.activate()
            self.page_stack.box.activate()

    def download_version(self,file,game,loader,note=None):
        from .resource_targets import locate
        from .core import resolve_version
        cfg=self.cfg
        if self.kind == 'modpack':
            self.download_pack(file)
            return
        target=locate(cfg,file,self.kind)
        directory=target['game_dir'];destination=target['destination']
        if self.kind=='datapack':
            world=QFileDialog.getExistingDirectory(self,'选择存档目录（含 level.dat）',str(Path(directory)/'saves'))
            if not world:return
            if not (Path(world)/'level.dat').is_file():return self.show_error('所选目录不是有效存档目录')
            directory=world;destination=str(Path(world)/'datapacks')
        identity=(self.resource_list.currentItem().data(Qt.UserRole)['project_id'],file['id'],directory)
        if identity in self._recent_downloads:return
        self._recent_downloads.add(identity);QTimer.singleShot(1500,lambda:self._recent_downloads.discard(identity))
        hit=self.detail_page.hit if self.detail_page else self.resource_list.currentItem().data(Qt.UserRole)
        actual_game=game if game in file.get('games',[]) else next(iter(file.get('games',[])),'')
        actual_loader=loader if loader in file.get('loaders',[]) else next(iter(file.get('loaders',[])),'')
        if not target['fallback'] and target.get('version'):
            from .resource_targets import installed_loaders
            actual_game=resolve_version(target['root'],target['version'])['base_version']
            if self.kind=='mod':actual_loader=next(iter(sorted(installed_loaders(target['root'],target['version'])&set(file.get('loaders',[])))),'')
        payload=dict(task='resource',project=hit['project_id'],resource_version=file['id'],platform=hit['platform'],kind=self.kind,game=actual_game,loader=actual_loader,game_dir=directory)
        if destination:payload['destination']=destination
        if note:note.show();note.setText(('没有兼容的已安装版本，文件保存到：' if target['fallback'] else '下载目录：')+(destination or directory))
        def done(result):
            self.info('已下载 '+str(len(result.get('files',[])))+' 个文件到 '+(destination or directory))
        category = {key: name for key, name, _ in CATEGORIES}[self.kind]
        prefix = 'Mod 下载' if self.kind == 'mod' else f'{category}下载'
        filename = file.get('filename') or file.get('name') or resource_name(hit)
        title = f'{prefix}：{Path(filename).stem if file.get("filename") else filename}'
        self.run_task(payload, done, title)

    def download_pack(self, file):
        from .pack_destination import empty_pack_destination, pick_pack_destination

        if not self.controller.guard_idle():
            return
        hit = self.detail_page.hit if self.detail_page else self.resource_list.currentItem().data(Qt.UserRole)
        project_name = resource_name(hit)
        selected = pick_pack_destination(self.window(), self.cfg.root.parent)
        if not selected:
            return
        try:
            root = empty_pack_destination(selected)
        except (ValueError, OSError) as exc:
            self.show_error(str(exc))
            return
        platform = hit['platform']
        title_platform = {'modrinth': 'Modrinth', 'curseforge': 'CurseForge'}.get(platform, platform)
        payload = dict(task='download_pack', kind='modpack', project=hit['project_id'],
                       resource_version=file['id'], platform=platform, root=str(root),
                       java=self.cfg.data['java'])
        self.run_task(payload, self.controller.pack_installed, f'{title_platform} 整合包下载：{project_name}')

    def _start_cover(self,hit):
        fallback=hit.get('mcmod_icon','')
        if fallback and fallback not in self.images.failed:self.images.fetch(fallback)
        urls=list(dict.fromkeys([url for url in [hit.get('icon_url',''),*hit.get('icon_urls',[])] if url]))
        for url in urls:
            if self.images.pixmap(url) is not None:return
            if url not in self.images.failed and self.images.fetch(url) is not False:return
        if self.kind=='mod' and hasattr(self.controller,'cfg'):
            self.cover_resolver.request(hit,self.revision)

    def _cover_failed(self,url):
        for i in range(self.resource_list.count()):
            hit=self.resource_list.item(i).data(Qt.UserRole)
            if url in [hit.get('icon_url',''),*hit.get('icon_urls',[])]:self._start_cover(hit)

    def _cover_resolved(self,original,entry,revision):
        if revision!=self.revision or not entry:return
        for i in range(self.resource_list.count()):
            item=self.resource_list.item(i);hit=item.data(Qt.UserRole)
            if (hit.get('platform'),hit.get('project_id'))==(original.get('platform'),original.get('project_id')):
                annotate(hit,entry);item.setText(resource_name(hit));item.setData(Qt.UserRole,hit);self._start_cover(hit)

    @property
    def cfg(self):return self.controller.cfg
    def current_version(self,*args):return self.controller.current_version(*args)
    def game_dir(self,version):return self.controller.game_dir(version)
    def show_error(self,message):return self.controller.show_error(message)
    def info(self,message):return self.controller.info(message)
    def import_pack_path(self,path):return self.controller.import_pack_path(path)
    def run_task(self,payload,callback,title):
        if payload.get('task')=='resource_details' and hasattr(self.controller,'cfg'):payload={**payload,'_cache':str(self.cfg.directory/'cache'/'resource-files')}
        if payload.get('task')=='search' and hasattr(self.controller,'cfg'):
            payload={**payload,'_search_cache':str(self.cfg.directory/'cache'/'resource-search')}
        return self.controller.run_task(payload,callback,title)
    def open_resource(self):return ExtendedLauncher.open_resource(self)
    def install_resource(self):
        item=self.resource_list.currentItem()
        if not item:return
        original=item.data(Qt.UserRole);hit={**original,'_filters':dict(original['_filters'])}
        if self.kind!='modpack':
            try:
                from .core import resolve_version
                version=self.current_version();hit['_filters']['game']=hit['_filters'].get('game') or resolve_version(self.cfg.root,version)['base_version']
                if self.kind=='mod' and not hit['_filters'].get('loader'):
                    hit['_filters']['loader']=next((key for key in ['fabric','quilt','neoforge','forge'] if key in version.lower()),'')
                    if not hit['_filters']['loader']:return self.show_error('安装模组需要先选择 Fabric、Forge 等加载器版本')
            except ValueError as exc:return self.show_error(exc)
        item.setData(Qt.UserRole,hit)
        try:return ExtendedLauncher.install_resource(self)
        finally:item.setData(Qt.UserRole,original)

    def reset_filters(self):
        self.revision+=1;self.searching=False;self.spinner.stop();self.result_layers.setCurrentWidget(self.empty)
        self.search_note.hide();self.cover_resolver.reset(self.revision);self.resource_query.clear();self.resource_game.setText('');self.resource_loader.setCurrentIndex(0);self.resource_platform.setCurrentIndex(0);self.resource_sort.setCurrentIndex(0)
        self.resource_list.clear();self.resource_page=0;self.previous.setEnabled(False);self.next.setEnabled(False);self.pager.set_page(0,False);self.task_status.setText('条件已重置');self.empty.setText('输入关键词，或直接搜索浏览资源。');self.result_layers.setCurrentWidget(self.empty)

    def version_choices(self,entries):
        text=self.resource_game.text();loader=self.resource_loader.currentData()
        blocked=self.resource_game.blockSignals(True)
        self.resource_game.clear();self.resource_game.addItem('全部（也可自行输入）')
        for entry in [e for e in entries if e['type']=='release'][:80]:self.resource_game.addItem(entry['id'])
        self.resource_game.setText(text);self.resource_game.blockSignals(blocked)
        self.resource_loader.setCurrentIndex(max(0,self.resource_loader.findData(loader)));self.update_loader_visibility()


    def search_resources(self,step=0):
        if isinstance(step,bool):step=0
        if self.controller.worker is not None:return self.show_error('请等待当前任务完成后再搜索')
        page=max(0,self.resource_page+step) if step else 0
        game=self.resource_game.text().strip();game='' if game.startswith('全部') else game
        loader=self.resource_loader.currentData() or ''
        if hasattr(self.controller,'cfg'):self.images.set_proxy(self.cfg.data.get('proxy',''))
        filters=dict(kind=self.kind,game=game,loader=loader,query=self.resource_query.text().strip(),platform=self.resource_platform.currentData(),sort=self.resource_sort.currentData())
        self.revision+=1;revision=self.revision
        self.images.retry_failed();self.cover_resolver.reset(revision,self.cfg.data.get('proxy','') if hasattr(self.controller,'cfg') else '')
        self.searching=True;self.task_status.setText('正在搜索…');self.loading_overlay.start('正在检索资源');self.result_layers.setCurrentWidget(self.loading_overlay);self.pager.set_busy();self.website_button.setEnabled(False);self.install_button.setEnabled(False);self.previous.setEnabled(False);self.next.setEnabled(False)
        def loaded(result):
            if revision!=self.revision:return
            self.searching=False;self.spinner.stop();self.resource_page=page;self.resource_list.clear()
            for hit in result['hits']:
                item=QListWidgetItem(resource_name(hit));item.setData(Qt.UserRole,{**hit,'_filters':{**filters,'platform':hit['platform']}});self.resource_list.addItem(item)
                self._start_cover(hit)
                if self.kind=='mod' and hasattr(self.controller,'cfg') and not hit.get('mcmod_url'):
                    self.cover_resolver.request(hit,revision)
            total=result['total_hits'];self.pager.set_page(page,result.get('has_more',(page+1)*30<total))
            self.result_layers.setCurrentWidget(self.resource_list if result['hits'] else self.empty);self.empty.setText('没有找到匹配的'+self.resource_kind.currentText()+'\n\n试试其他关键词或游戏版本。')
            self.task_status.setText('共 '+format(total,',')+' 个结果   ·   第 '+str(page+1)+' 页'+('  ·  部分来源不可用' if result.get('warnings') else ''));self.task_status.setToolTip('\n'.join(result.get('warnings',[])))
        self.run_task(dict(task='search',offset=page*30,_mcmod=self.kind=='mod',**filters),loaded,'搜索'+self.resource_kind.currentText())
        worker=self.controller.worker
        if worker is not None and hasattr(worker,'finished'):
            def finished(*_):
                if revision==self.revision and self.searching:
                    self.searching=False;self.spinner.stop();self.empty.setText('搜索未完成：'+(self.controller.task_status.text() if hasattr(self.controller,'task_status') else '请稍后重试'));self.result_layers.setCurrentWidget(self.empty);self.task_status.setText('搜索未完成，请查看下方任务提示')
            worker.finished.connect(finished)


def redesign_vanilla(controller):
    from .reference_pages import VersionCatalog,retain_page
    page=VersionCatalog(controller);controller.version_catalog=page
    retain_page(controller,2,page)
