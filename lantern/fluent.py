"""QFluentWidgets shell and native Fluent controls for the launcher.
UI is separated from the existing controller so downloads retain one lifecycle.
"""
from __future__ import annotations
import sys
from pathlib import Path
from PySide6.QtCore import Qt,QTimer,QAbstractAnimation
from PySide6.QtGui import QFont,QColor,QPalette,QAction
from PySide6.QtWidgets import QApplication,QWidget,QVBoxLayout,QHBoxLayout,QStackedWidget,QSizeGrip,QSizePolicy,QStackedLayout,QGraphicsOpacityEffect
from .qt_image_backend import install_qt_image_backend
install_qt_image_backend()
from qfluentwidgets import (FluentWindow,FluentIcon,NavigationItemPosition,
    Theme,setTheme,setThemeColor,PushButton,PrimaryPushButton,LineEdit,
    EditableComboBox,ComboBox,SpinBox,CheckBox,ListWidget,TextEdit,ProgressBar,
    SimpleCardWidget,SmoothScrollArea,SegmentedWidget,MessageBox,FluentStyleSheet,RoundMenu,setFontFamilies,NavigationInterface,BodyLabel,CaptionLabel,SubtitleLabel,InfoBar)
from . import ui,extended
from .fluent_components import SurfaceCard
from .page_transitions import TransitionStack,apply_animation_mode
from .resource_controls import TaskLoadingView
from .extra_pages import CompleteController


class CompatibleLineEdit(LineEdit):
    def __init__(self,text='',parent=None):
        if not isinstance(text,str):
            parent,text=text,''
        super().__init__(parent)
        self.setText(text)


class CompatibleSpinBox(SpinBox):
    """Keep the native Fluent editor usable with Qt 6.12's spin-box geometry."""
    def resizeEvent(self,event):
        super().resizeEvent(event)
        self._fit_editor()
    def showEvent(self,event):
        super().showEvent(event)
        self._fit_editor()
    def _fit_editor(self):
        reserve=80 if not self.isReadOnly() and self.property('symbolVisible') is not False else 10
        self.lineEdit().setGeometry(10,1,max(1,self.width()-reserve-12),max(1,self.height()-2))


class CompatibleComboBox(ComboBox):
    """Native choice-only Fluent menu, with Qt's positional userData overload."""
    def addItem(self,text,userData=None):
        return super().addItem(text,userData=userData)


class FluentTabs(QWidget):
    def __init__(self,parent=None):
        super().__init__(parent)
        self.pivot=SegmentedWidget(self)
        self.pages=TransitionStack(self)
        self.keys=[]
        layout=QVBoxLayout(self)
        layout.setContentsMargins(0,0,0,0)
        layout.setSpacing(10)
        layout.addWidget(self.pivot,0,Qt.AlignLeft)
        layout.addWidget(self.pages,1)
    def addTab(self,widget,text):
        index=self.pages.addWidget(widget)
        key='tab-'+str(index)
        self.keys.append(key)
        self.pivot.addItem(routeKey=key,text=text,onClick=lambda checked=False,i=index:self.setCurrentIndex(i))
        if index==0:self.setCurrentIndex(0)
        return index
    def setCurrentIndex(self,index):
        self.pages.setCurrentIndex(index)
        self.pivot.setCurrentItem(self.keys[index])
    def currentIndex(self):return self.pages.currentIndex()


def fluent_button(text,fn,primary=False):
    primary=primary or text.startswith('▶')
    widget=(PrimaryPushButton if primary else PushButton)(text)
    widget.setMinimumHeight(56 if text.startswith('▶') else 32)
    widget.clicked.connect(fn)
    return widget


def fluent_card():
    widget=SurfaceCard()
    layout=QVBoxLayout(widget)
    layout.setContentsMargins(18,16,18,16)
    layout.setSpacing(10)
    return widget,layout


FLUENT_STYLE='''
QWidget { font-family: "Microsoft YaHei UI", "Segoe UI"; }
QLabel { color: #26364a; }
QLabel#title { font-size: 23px; font-weight: 600; }
QLabel#brand { font-size: 20px; font-weight: 700; }
QLabel#muted { color: #7a8796; font-size: 12px; }
QLabel#eyebrow { color: #1681d7; font-size: 11px; font-weight: 700; }
QLabel#sectionTitle { color:#46728f; font-size:14px; font-weight:600; }
QDialog { background: #ffffff; }
QTextEdit { selection-background-color: #235e8a; }
QLabel#emptyState { color:#8b9cad; font-size:13px; background:transparent; }
'''


def fluent_label(text,name=None):
    label_class=SubtitleLabel if name in {'title','brand','sectionTitle'} else CaptionLabel if name in {'muted','eyebrow'} else BodyLabel
    widget=label_class(text)
    color='#7a8796' if name in {'muted','emptyState'} else '#1681d7' if name=='eyebrow' else '#26364a'
    widget.setTextColor(QColor(color),QColor('#e4eaf2'))
    if name:widget.setObjectName(name)
    return widget


def install_fluent_controls():
    aliases=dict(QLabel=BodyLabel,QPushButton=PushButton,QLineEdit=CompatibleLineEdit,QComboBox=CompatibleComboBox,
                 QSpinBox=CompatibleSpinBox,QCheckBox=CheckBox,QListWidget=ListWidget,
                 QTextEdit=TextEdit,QProgressBar=ProgressBar,QScrollArea=SmoothScrollArea,
                 QTabWidget=FluentTabs)
    for module in [ui,extended]:
        for key,value in aliases.items():
            if hasattr(module,key):setattr(module,key,value)
        module.label=fluent_label
        module.button=fluent_button
        module.card=fluent_card
        module.STYLE=FLUENT_STYLE


from .pcl_layout import LauncherTitleBar,pcl_home
from .download_views import CATEGORIES,ResourceBrowser,redesign_vanilla
from .reference_pages import rebuild_settings,more_pages


class FluentLauncher(FluentWindow):
    def __init__(self,settings=None):
        setTheme(Theme.LIGHT)
        setThemeColor(QColor('#42a5f5'))
        setFontFamilies(["Microsoft YaHei UI","Microsoft YaHei","Segoe UI"])
        install_fluent_controls()
        super().__init__()
        old_view=self.stackedWidget.view
        self.stackedWidget.hBoxLayout.removeWidget(old_view);old_view.hide();old_view.deleteLater()
        self.stackedWidget.view=TransitionStack(self.stackedWidget)
        self.stackedWidget.hBoxLayout.addWidget(self.stackedWidget.view)
        self.stackedWidget.isAnimationEnabled=self.stackedWidget.view.isAnimationEnabled
        self.stackedWidget.view.currentChanged.connect(self.stackedWidget.currentChanged)
        self.controller=CompleteController(settings)
        apply_animation_mode(self.controller.cfg.data.get('page_animation','drillin'))
        pcl_home(self.controller)
        redesign_vanilla(self.controller)
        self.resource_browsers={kind:ResourceBrowser(self.controller,kind,title,description) for kind,title,description in CATEGORIES}
        legacy=self.controller.stack.widget(3)
        self.controller.stack.removeWidget(legacy)
        legacy.setParent(self.controller);legacy.hide()
        self.legacy_resource_page=legacy
        self.controller.stack.insertWidget(3,self.resource_browsers['mod'])
        for kind in ['modpack','datapack','resourcepack','shader']:self.controller.stack.addWidget(self.resource_browsers[kind])
        rebuild_settings(self.controller)
        from .version_selection import VersionSelectionPage
        from .reference_pages import retain_page
        self.version_selection=VersionSelectionPage(self.controller)
        retain_page(self.controller,1,self.version_selection)
        for page in more_pages(self.controller):self.controller.stack.addWidget(page)
        self.version_catalog=self.controller.version_catalog
        original_manifest=self.controller.manifest_loaded
        def manifest_ready(entries):
            original_manifest(entries)
            for browser in self.resource_browsers.values():browser.version_choices(entries)
        self.controller.manifest_loaded=manifest_ready
        self.setWindowTitle('CraftDock')
        self.setWindowIcon(self.controller.windowIcon())
        self.resize(1000,650)
        self.setMinimumSize(760,500)
        self.setResizeEnabled(True)
        self.BORDER_WIDTH=max(10,round(8*self.devicePixelRatioF()))
        self.apply_style()
        pages=[self.controller.stack.widget(i) for i in range(self.controller.stack.count())]
        names=['启动游戏','版本管理','原版游戏','Mod','本地模组','账户管理','启动设置','日志与诊断','下载与网络','任务与实例','高级与外观','主页与维护','整合包','数据包','资源包','光影包','帮助','关于与鸣谢','百宝箱']
        icon_names=['HOME','FOLDER','GAME','APPLICATION','APPLICATION','PEOPLE','SETTING','DOCUMENT','GLOBE','HISTORY','PALETTE','DEVELOPER_TOOLS','FOLDER','TILES','PHOTO','BRIGHTNESS','HELP','INFO','APPLICATION']
        self.page_widgets=pages
        self.page_loading = {}
        self.more_menu=RoundMenu(parent=self)
        primary={0:'首页',1:'版本',2:'下载',3:'资源',6:'设置'}
        for index,(page,name,icon_name) in enumerate(zip(pages,names,icon_names)):
            page.setObjectName('content-'+str(index))
            if index:
                viewport=SmoothScrollArea(self)
                viewport.setWidgetResizable(True)
                viewport.setFrameShape(SmoothScrollArea.NoFrame)
                viewport.setWidget(page)
                viewport.enableTransparentBackground()
            else:viewport=page
            region = QWidget(self)
            layers = QStackedLayout(region)
            layers.setContentsMargins(0, 0, 0, 0)
            layers.setStackingMode(QStackedLayout.StackAll)
            layers.addWidget(viewport)
            loading = TaskLoadingView(parent=region, backdrop=True)
            layers.addWidget(loading)
            loading.hide()
            self.page_loading[index] = loading
            viewport = region
            viewport.setObjectName('page-'+str(index))
            if index in primary:
                position=NavigationItemPosition.BOTTOM if index==6 else NavigationItemPosition.TOP
                self.addSubInterface(viewport,getattr(FluentIcon,icon_name,FluentIcon.HOME),primary[index],position)
            else:
                self.stackedWidget.addWidget(viewport)
                action=QAction(name,self)
                action.triggered.connect(lambda checked=False,n=index:self.navigate(n))
                self.more_menu.addAction(action)
        self.download_tasks_page = QWidget(self)
        self.download_tasks_page.setObjectName('downloadTasksPage')
        tasks_layout = QHBoxLayout(self.download_tasks_page)
        tasks_layout.setContentsMargins(24, 20, 24, 20)
        tasks_layout.setSpacing(18)
        summary = SurfaceCard(self.download_tasks_page)
        summary.setFixedWidth(216)
        summary_layout = QVBoxLayout(summary)
        summary_layout.setContentsMargins(16, 16, 16, 16)
        summary_layout.addWidget(SubtitleLabel('当前任务', summary))
        self.download_summary_title = BodyLabel('', summary)
        self.download_summary_title.setWordWrap(True)
        summary_layout.addWidget(self.download_summary_title)
        self.download_summary_progress = ProgressBar(summary)
        summary_layout.addWidget(self.download_summary_progress)
        self.download_speed = BodyLabel('平均速度：—', summary)
        self.download_active_files = BodyLabel('传输中的文件：0', summary)
        self.download_slots = BodyLabel('可用连接：—', summary)
        for metric in (self.download_speed, self.download_active_files, self.download_slots):
            summary_layout.addWidget(metric)
        self.cancel_download = PushButton('取消下载', summary)
        self.cancel_download.clicked.connect(self.controller.cancel_task)
        summary_layout.addWidget(self.cancel_download)
        summary_layout.addStretch()
        tasks_layout.addWidget(summary)
        self.download_task_progress = TaskLoadingView(parent=self.download_tasks_page, backdrop=True)
        tasks_layout.addWidget(self.download_task_progress, 1)
        self.download_tasks_index = self.stackedWidget.count()
        self.stackedWidget.addWidget(self.download_tasks_page)
        self.download_tasks_origin = 2
        self.navigationInterface.addItem('more',FluentIcon.MORE,'更多',self.show_more,selectable=False,position=NavigationItemPosition.BOTTOM)
        for i in range(self.stackedWidget.count()):self.stackedWidget.widget(i).setProperty('isStackedTransparent',True)
        footer=self.controller.task_status.parentWidget()
        self.footer_bar=footer
        footer.setStyleSheet('QFrame { background: transparent; }')
        footer.layout().setContentsMargins(20,6,20,8)
        self.controller.progress.setMaximumHeight(3)
        self.controller.cancel_button.setMinimumHeight(28)
        self.widgetLayout.removeWidget(self.stackedWidget)
        content=QWidget(self)
        content.setObjectName('referenceContent');content.setAttribute(Qt.WA_StyledBackground)
        content.setStyleSheet('QWidget#referenceContent { background:qlineargradient(x1:0,y1:1,x2:1,y2:0,stop:0 #dce4f5,stop:1 #cfeaf2); }')
        layout=QVBoxLayout(content)
        layout.setContentsMargins(0,0,0,0)
        layout.setSpacing(0)
        layout.addWidget(self.stackedWidget, 1)
        footer.hide()
        self.section_rail=NavigationInterface(self,showMenuButton=False,showReturnButton=False,collapsible=False)
        self.section_rail.setExpandWidth(192)
        self.section_rail.setFixedWidth(192)
        self.section_rail.setAcrylicEnabled(False)
        self.rail_opacity = QGraphicsOpacityEffect(self.section_rail)
        self.rail_opacity.setEnabled(False)
        self.section_rail.setGraphicsEffect(self.rail_opacity)
        self.section_buttons={}
        for index in [0,1,2,3,4,5,6,8,10,11,12,13,14,15,16,17,18,7,9]:
            name=names[index]
            if index==3:self.community_heading=self.section_rail.addItemHeader('社区资源')
            icon=getattr(FluentIcon,icon_names[index],FluentIcon.HOME)
            self.section_buttons[index]=self.section_rail.addItem('section-'+str(index),icon,name,onClick=lambda checked=False,n=index:self.navigate(n),tooltip=name)
        self.section_rail.expand(useAni=False)
        self.widgetLayout.addWidget(self.section_rail)
        self.widgetLayout.addWidget(content,1)
        self.navigationInterface.hide()
        self.hBoxLayout.removeWidget(self.navigationInterface)
        self.widgetLayout.setContentsMargins(0,54,0,0)
        self.setTitleBar(LauncherTitleBar(self))
        self.titleBar.raise_()
        self.download_task_button = PushButton(self)
        self.download_task_button.setAccessibleName('下载任务')
        self.download_task_button.setToolTip('查看下载任务')
        self.download_task_button.setFixedSize(48, 48)
        self.download_task_button.setStyleSheet(
            'PushButton { border-radius:24px; background:#205c77; color:white; }'
            'PushButton:hover { background:#297491; }'
            'PushButton:pressed { background:#17465b; }')
        self.download_task_button.setIcon(FluentIcon.DOWNLOAD.icon(color=QColor('white')))
        self.download_task_button.clicked.connect(self.open_download_tasks)
        self.controller.taskStarted.connect(self.show_started_download)
        self.download_task_button.hide()
        self.stackedWidget.currentChanged.connect(self.sync_navigation)

        self.stack=self.stackedWidget
        self.controller.stack=self.stackedWidget
        self.controller.navigate=self.navigate
        self.controller.version_options=self.open_version_settings
        self.controller.show_error=lambda message:self.message('操作提示',message)
        self.controller.info=lambda message:self.message('CraftDock',message)
        self.controller.showNormal=self.showNormal
        self.controller.showMinimized=self.showMinimized
        self.controller.hide=self.hide
        self.controller.close=self.close
        self.controller.setStyleSheet=lambda _style:self.apply_style()
        original_appearance=self.controller.apply_appearance
        def appearance():
            accent={'mint':'#65dfb6','blue':'#42a5f5','purple':'#b69bff'}.get(self.controller.cfg.data.get('theme'),'#42a5f5')
            setThemeColor(QColor(accent))
            self.titleBar.set_accent(QColor(accent))
            for browser in self.resource_browsers.values():browser.pager.refresh_colors()
            original_appearance()
            apply_animation_mode(self.controller.cfg.data.get('page_animation','drillin'))
            self.apply_style()
        self.controller.apply_appearance=appearance
        appearance()
        self.setMicaEffectEnabled(False)
        self.navigationInterface.setCollapsible(True)
        self.navigationInterface.setMinimumExpandWidth(860)
        self.section_rail.setExpandWidth(192)
        self.section_rail.expand(useAni=False)
        self.navigationInterface.setMenuButtonVisible(False)
        self.size_grip=QSizeGrip(self)
        self.size_grip.setFixedSize(18,18)
        self.size_grip.setToolTip('拖动调整窗口大小')
        self.footer_timer=QTimer(self)
        self.footer_timer.timeout.connect(self.sync_footer)
        self.stackedWidget.view.currentChanged.connect(self.sync_footer)
        self.stackedWidget.view.transitionFinished.connect(self.sync_footer, Qt.QueuedConnection)
        self.version_catalog.page_stack.currentChanged.connect(self.sync_footer)
        self.version_catalog.page_stack.transitionFinished.connect(self.sync_footer, Qt.QueuedConnection)
        self.footer_timer.start(150)
        self.controller.progress.valueChanged.connect(lambda *_:self.sync_footer())
        self.sync_footer()
        self.navigate(0)
        self.controller.centralWidget().hide()

    def apply_style(self):
        FluentStyleSheet.FLUENT_WINDOW.apply(self)
        QWidget.setStyleSheet(self,self.styleSheet()+FLUENT_STYLE+'\nFluentLauncher { background:qlineargradient(x1:0,y1:1,x2:1,y2:0,stop:0 #dce4f5,stop:1 #cfeaf2); }')

    def showEvent(self,event):
        super().showEvent(event)
        QTimer.singleShot(0,self.update_navigation_width)

    def update_navigation_width(self):
        self.navigationInterface.hide()

    def sync_navigation(self,index):
        if index == self.download_tasks_index:
            self.sync_context_header()
            return
        group = next(key for key, indices in self.SECTION_GROUPS.items() if index in indices)
        self.titleBar.select_group(group)
        self.prepare_section_group(index)
        self.sync_context_header()

    SECTION_GROUPS = {
        'launch': {0, 1, 4, 5}, 'download': {2, 3, 12, 13, 14, 15},
        'settings': {6, 8, 10, 11}, 'more': {7, 9, 16, 17, 18},
    }

    def prepare_section_group(self, index):
        group, indices = next((key, pages) for key, pages in self.SECTION_GROUPS.items()
                              if index in pages)
        panel = self.section_rail.panel
        changed = group != getattr(self, '_navigation_group', None)
        if changed:
            panel.indicator.stopAnimation()
            panel.setIndicatorAnimationEnabled(False)
            self.community_heading.setVisible(group == 'download')
            for number, button in self.section_buttons.items():
                button.setVisible(number in indices)
            panel.layout().activate()
        animate = self.stackedWidget.view.isAnimationEnabled()
        panel.setIndicatorAnimationEnabled(animate and not changed)
        self.section_rail.setCurrentItem('section-' + str(index))
        panel.setIndicatorAnimationEnabled(animate)
        if changed:
            self._navigation_group = group

    def sync_context_header(self, resource_detail=None):
        index=self.stackedWidget.currentIndex()
        if index == self.download_tasks_index:
            self.set_content_rail_visible(False)
            self.titleBar.set_context('下载任务', self.close_download_tasks)
            return
        if index==1:
            self.set_content_rail_visible(False)
            page=self.version_selection.settings_page
            if self.version_selection.in_settings():self.titleBar.set_context('版本设置 - '+page.summary.text(),self.version_selection.leave_settings)
            else:self.titleBar.set_context('版本选择',lambda:self.navigate(0))
            return
        for kind,number in [('mod',3),('modpack',12),('datapack',13),('resourcepack',14),('shader',15)]:
            page=self.resource_browsers[kind]
            detail_open = (page.page_stack.currentWidget() is page.detail_page
                           if resource_detail is None else resource_detail)
            if index==number and page.detail_page and detail_open:
                from .resource_names import resource_name
                self.set_content_rail_visible(False);self.titleBar.set_context(resource_name(page.detail_page.hit),page.detail_page.leave);return
        self.titleBar.set_context();self.set_content_rail_visible(index not in {0,1})

    def set_content_rail_visible(self, visible):
        if self.section_rail.isHidden() == (not visible):
            return
        # Stop the rail's indicator before its geometry changes. Content
        # transitions capture only the page, at the destination width.
        self.section_rail.panel.indicator.stopAnimation()
        self.rail_opacity.setEnabled(False)
        self.section_rail.setVisible(visible)
        self.widgetLayout.activate()
        self.stackedWidget.hBoxLayout.activate()
        self.stackedWidget.view.box.activate()

    def prepare_initial_geometry(self):
        # Native hidden-window events can restore qframelesswindow's 500x500
        # bootstrap geometry while the splash is running. Restore once at reveal.
        available=self.screen().availableGeometry().adjusted(16,16,-16,-16)
        width=min(1000,available.width());height=min(650,available.height())
        self.setMinimumSize(min(760,width),min(500,height))
        self.resize(width,height)
        self.move(available.center()-self.rect().center())
        if self.windowHandle() is not None:self.windowHandle().setGeometry(self.geometry())

    def resizeEvent(self,event):
        super().resizeEvent(event)
        self.titleBar.move(0,0)
        self.titleBar.resize(self.width(),54)
        self.titleBar.raise_()
        if hasattr(self,'size_grip'):
            self.size_grip.move(self.width()-21,self.height()-21)
            self.size_grip.setVisible(not self.isMaximized() and not self.isFullScreen())
            self.size_grip.raise_()
        if hasattr(self, 'download_task_button'):
            button = self.download_task_button
            button.move(self.width() - button.width() - 24, self.height() - button.height() - 24)
        if hasattr(self,'controller'):
            self.update_navigation_width()
            if hasattr(self.controller,'home_sidebar'):self.controller.home_sidebar.setFixedWidth(max(260,min(360,round(self.width()*.34))))
            if hasattr(self.controller,'home_avatar'):
                self.controller.home_avatar.setRadius(32 if self.height()<600 else 40)
                self.controller.home_avatar.show()

    def sync_footer(self):
        active=self.controller.worker is not None
        self.footer_bar.hide();self.controller.progress.hide();self.controller.cancel_button.hide()
        status=self.controller.task_status.text()
        task=getattr(self.controller,'task_name','')
        index = self.stackedWidget.currentIndex()
        downloading = active and task in self.DOWNLOAD_TASKS
        tasks_open = index == self.download_tasks_index
        self.download_task_button.setVisible(downloading and not tasks_open)
        if downloading and not tasks_open:
            button = self.download_task_button
            button.move(self.width() - button.width() - 24, self.height() - button.height() - 24)
            maximum = self.controller.progress.maximum()
            value = self.controller.progress.value()
            name = getattr(self.controller, 'task_title', '') or status
            button.setToolTip(f'{name} · {min(100, max(0, value) * 100 // maximum)}%' if maximum else name)
            button.raise_()
        elif tasks_open:
            if not downloading:
                self.close_download_tasks()
                return
            title = getattr(self.controller, 'task_title', '') or status
            self.download_summary_title.setText(title)
            self.download_summary_progress.setRange(0, self.controller.progress.maximum())
            self.download_summary_progress.setValue(self.controller.progress.value())
            self.download_task_progress.status.setText(title)
            self.download_task_progress.update_progress(
                self.controller.progress.value(), self.controller.progress.maximum(), status)
            files = getattr(self.controller, 'download_files', {}).values()
            self.download_task_progress.update_files(files)
            active_files = sum(file['state'] == 'active' for file in files)
            self.download_active_files.setText(f'传输中的文件：{active_files}')
            metrics = getattr(self.controller, 'download_metrics', {})
            speed = metrics.get('speed')
            self.download_speed.setText('平均速度：—' if speed is None else f'平均速度：{speed / 1024:,.1f} KiB/s')
            limit = metrics.get('thread_limit')
            self.download_slots.setText('可用连接：—' if limit is None else
                                        f"可用连接：{limit - metrics['connections']} / {limit}")

        is_search=task=='search'
        if active and is_search:
            for page in self.resource_browsers.values():
                if page.searching:page.loading_overlay.update_progress(self.controller.progress.value(),self.controller.progress.maximum(),status)
        if active and task=='resource_details':
            for page in self.resource_browsers.values():
                if page.detail_page and page.detail_page.loading_state:page.detail_page.loading.update_progress(self.controller.progress.value(),self.controller.progress.maximum(),status)
        local_mods=task in {'inspect_mods','mod_updates'} and self.stackedWidget.currentIndex()==1 and self.version_selection.settings_page is not None and self.version_selection.settings_page.isVisible()
        show=active and not downloading and not is_search and not local_mods and task not in {'loaders','optifine_list','resource_details'} and index not in {7, 9, self.download_tasks_index}
        transitioning = self.stackedWidget.view.isTransitionRunning() or (
            self.stackedWidget.currentIndex() == 2
            and self.version_catalog.page_stack.isTransitionRunning()
        )
        loading = self.page_loading.get(index)
        for overlay in self.page_loading.values():
            if overlay is not loading or not show or transitioning:
                overlay.hide()
        if loading is not None and show and not transitioning:
            if not loading.isVisible():
                loading.start(status, title=getattr(self.controller, 'task_title', '') or status)
            loading.update_progress(self.controller.progress.value(), self.controller.progress.maximum(), status)
            loading.update_files(getattr(self.controller, 'download_files', {}).values())
            loading.show()
            loading.raise_()
        if not active and self.controller.failed and status!=getattr(self,'_shown_task_error',None):
            self._shown_task_error=status;InfoBar.error('任务失败',status,parent=self,duration=8000)
        elif active:self._shown_task_error=None
        account=next((a for a in self.cfg.data['accounts'] if a['id']==self.cfg.data['active']),{})
        self.controller.home_avatar.setText(account.get('name','?'))
        self.controller.selected_label.setToolTip(self.controller.selected_label.text())
        if getattr(self,'display_account_id',None)!=account.get('id',''):
            self.display_account_id=account.get('id','')
            self.controller.login_modes.setCurrentItem('microsoft' if account.get('kind')=='microsoft' else 'offline')

    def show_more(self):
        item=self.titleBar.tabs['more']
        self.more_menu.exec(item.mapToGlobal(item.rect().topRight()))

    @property
    def cfg(self):return self.controller.cfg
    @property
    def worker(self):return self.controller.worker
    @property
    def game(self):return self.controller.game

    def open_version_settings(self):
        try:
            version=self.controller.current_version(True)
            origin=self.stackedWidget.currentIndex()
            self.version_selection.show_settings(self.controller.cfg.root,version,origin)
            self.navigate(1,reset_version=False)
        except (ValueError,OSError) as exc:self.controller.show_error(exc)

    DOWNLOAD_TASKS = {
        'install', 'resource', 'mrpack', 'import_pack', 'download_pack', 'java_runtime',
        'download_update', 'optifine_download', 'optifine_install', 'liteloader_install',
    }

    def show_started_download(self, task):
        if task in self.DOWNLOAD_TASKS:
            self.open_download_tasks()

    def open_download_tasks(self):
        if self.controller.worker is None or self.controller.task_name not in self.DOWNLOAD_TASKS:
            return
        index = self.stackedWidget.currentIndex()
        if index != self.download_tasks_index:
            self.download_tasks_origin = index
            self.navigate(self.download_tasks_index)
        self.sync_footer()

    def close_download_tasks(self):
        self.navigate(self.download_tasks_origin, isBack=True, reset_version=False)

    def open_download_workspace(self):
        self.navigate(getattr(self, '_last_download_page', 2))

    def navigate(self,index,isBack=False,reset_version=True):
        if index in self.SECTION_GROUPS['download']:
            self._last_download_page = index
        previous=self.stackedWidget.currentIndex()
        if previous==1 and index!=1 and self.version_selection.in_settings():
            page=self.version_selection.settings_page;page.save_timer.stop();page.save_settings()
        if index==1 and reset_version:self.version_selection.show_selection();self.version_selection.refresh()
        detail = None
        for kind,page_index in [('mod',3),('modpack',12),('datapack',13),('resourcepack',14),('shader',15)]:
            if index==page_index:
                detail = self.resource_browsers[kind]
                detail.sync_selected_version()
                break
        if index==4:self.controller.refresh_mods()
        if index==2:QTimer.singleShot(0,self.version_catalog.ensure_loaded)
        page=self.stackedWidget.widget(index)
        # Capture the transition at the destination content width.
        show_rail = index not in {0, 1} and not (
            detail and detail.detail_page and detail.page_stack.currentWidget() is detail.detail_page
        )
        if index == self.download_tasks_index:
            show_rail = False
        group = next((key for key, indices in self.SECTION_GROUPS.items() if index in indices), None)
        if group is not None and group != getattr(self, '_navigation_group', None):
            self.prepare_section_group(index)
        reveal_rail = show_rail and self.section_rail.isHidden()
        self.set_content_rail_visible(show_rail)
        view = self.stackedWidget.view
        view.setCurrentWidget(page,isBack=isBack)
        if reveal_rail:
            self.sync_rail_transition(view.engine, isBack)
        if previous==index:self.sync_navigation(index)

    def sync_rail_transition(self, engine, is_back):
        group = getattr(engine, '_aniGroup', None)
        if group is None or group.state() != QAbstractAnimation.Running:
            return

        if hasattr(engine, 'nextFadeInAni'):
            animation = engine.nextFadeInAni
            opacity = float
        elif is_back:
            animation = engine.currentFadeOutAni
            opacity = lambda value: 1.0 - value
        else:
            animation = engine.nextSlideInAni
            opacity = lambda value: 1.0 - value.y() / engine.offset

        def update(value):
            self.rail_opacity.setOpacity(opacity(value))

        def finish(state, _previous):
            if state == QAbstractAnimation.Stopped:
                animation.valueChanged.disconnect(update)
                group.stateChanged.disconnect(finish)
                self.rail_opacity.setEnabled(False)

        update(animation.currentValue())
        self.rail_opacity.setEnabled(True)
        animation.valueChanged.connect(update)
        group.stateChanged.connect(finish)

    def message(self,title,text):
        dialog=MessageBox(title,str(text),self)
        dialog.yesButton.setText('确定')
        dialog.cancelButton.hide()
        dialog.exec()

    def closeEvent(self,event):
        page=self.version_selection.settings_page
        if page is not None and self.version_selection.in_settings():page.save_timer.stop();page.save_settings()
        self.controller.closeEvent(event)
        if event.isAccepted():super().closeEvent(event)


def main():
    if sys.platform=='win32':
        import ctypes
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID('CraftDock.Desktop')
    import argparse
    parser=argparse.ArgumentParser(add_help=False);parser.add_argument('--profile-dir');parser.add_argument('--game-root');parser.add_argument('--launch-version');args,_=parser.parse_known_args()
    from .core import Settings,resolve_version
    settings=Settings(args.profile_dir) if args.profile_dir else Settings()
    if args.game_root:settings.data['root']=args.game_root
    if args.launch_version:
        resolve_version(settings.root,args.launch_version);settings.data['selected']=args.launch_version;settings.save()
    app=QApplication(sys.argv)
    from .game_art import launcher_icon
    app.setWindowIcon(launcher_icon())
    app.setApplicationName('CraftDock')
    app.setOrganizationName('CraftDock')
    app.setFont(QFont('Microsoft YaHei UI',10))
    palette=app.palette()
    for role,color in [(QPalette.Window,'#f7f9fc'),(QPalette.Base,'#ffffff'),(QPalette.WindowText,'#26364a'),(QPalette.Text,'#26364a'),(QPalette.Button,'#ffffff'),(QPalette.ButtonText,'#26364a')]:palette.setColor(role,QColor(color))
    app.setPalette(palette)
    from .startup import StartupSequence
    startup=StartupSequence(app,lambda:FluentLauncher(settings))
    if args.launch_version:startup.finished.connect(lambda:QTimer.singleShot(0,startup.window.controller.launch))
    startup.start()
    sys.exit(app.exec())
