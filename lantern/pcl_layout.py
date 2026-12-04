"""Independent PCL-inspired layout using Qt and real Fluent controls.
No PCL XAML, artwork, icons or application code is included.
"""
from PySide6.QtCore import Qt,QObject,QEvent,QSize
from PySide6.QtGui import QColor,QPixmap
from PySide6.QtWidgets import QWidget,QHBoxLayout,QVBoxLayout,QSizePolicy,QApplication
from .qt_image_backend import install_qt_image_backend
install_qt_image_backend()
from qfluentwidgets import FluentIcon,SegmentedWidget,SmoothScrollArea,FluentTitleBar,Pivot,AvatarWidget,TransparentToolButton,setCustomStyleSheet,SimpleCardWidget,SubtitleLabel,BodyLabel,ImageLabel,getFont
from . import ui
from .game_art import BRAND_DIR


class TabHoverFilter(QObject):
    """Expose native enter/leave events to QSS without altering tab geometry."""
    def eventFilter(self,widget,event):
        if event.type() in {QEvent.Enter,QEvent.Leave}:
            widget.setProperty('titleHover',event.type()==QEvent.Enter)
            widget.style().unpolish(widget);widget.style().polish(widget);widget.update()
        return False


class LauncherTitleBar(FluentTitleBar):
    """Compose native Fluent title bar and Pivot; no custom painting/input."""
    HEIGHT=54
    BRAND_HEIGHT=26
    def __init__(self,window):
        super().__init__(window)
        self.setObjectName('launcherTitleBar')
        self.setAttribute(Qt.WA_StyledBackground)
        self.setFixedHeight(self.HEIGHT)
        self.setTitle(window.windowTitle())
        self.iconLabel.setFixedSize(28, 28)
        self.setIcon(window.windowIcon())
        self.titleLabel.setMinimumWidth(136)
        self.hBoxLayout.setContentsMargins(16,0,0,0)
        self.hBoxLayout.setSpacing(8)
        self.pivot=SegmentedWidget(self)
        # QFluentWidgets 1.11.3 replaces Pivot.slideAni in this subclass.
        # Reconnect repainting to the replacement animation.
        self.pivot.slideAni.valueChanged.connect(lambda _value:self.pivot.update())
        for group,text,index in [('launch','启动',0),('download','下载',2),('settings','设置',6),('more','更多',16)]:
            if group == 'download':
                self.pivot.addItem(group, text, onClick=window.open_download_workspace)
            else:
                self.pivot.addItem(group,text,onClick=lambda checked=False,n=index:window.navigate(n))
        self.hBoxLayout.insertWidget(2,self.pivot,0,Qt.AlignVCenter)
        self.hBoxLayout.insertStretch(2,1)
        self.context_row=QWidget(self);context_layout=QHBoxLayout(self.context_row);context_layout.setContentsMargins(0,0,0,0);context_layout.setSpacing(10)
        self.context_back=TransparentToolButton(FluentIcon.RETURN.icon(color=QColor('white')),self.context_row);self.context_back.clicked.connect(lambda:self._context_back() if self._context_back else None)
        self.context_back.setFixedSize(38,38);self.context_back.setCursor(Qt.PointingHandCursor);self.context_back.setToolTip('返回')
        back_style='TransparentToolButton { background:transparent; border:1px solid transparent; border-radius:7px; } TransparentToolButton:hover { background:rgba(255,255,255,65); border:1px solid rgba(255,255,255,135); } TransparentToolButton:pressed { background:rgba(255,255,255,100); border:1px solid rgba(255,255,255,190); }'
        back_style+=' TransparentToolButton[titleHover=true] { background:rgba(255,255,255,65); border:1px solid rgba(255,255,255,135); } TransparentToolButton[titleHover=true]:pressed { background:rgba(255,255,255,100); border:1px solid rgba(255,255,255,190); }'
        setCustomStyleSheet(self.context_back,back_style,back_style)
        self.context_title=BodyLabel('',self.context_row);self.context_title.setTextColor(QColor('white'),QColor('white'));self.context_title.setMinimumWidth(0);self.context_title.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Preferred)
        context_layout.addWidget(self.context_back);context_layout.addWidget(self.context_title,1);self.hBoxLayout.insertWidget(0,self.context_row,1);self.context_row.hide();self._context_back=None
        self.tabs=self.pivot.items
        self.tab_hover=TabHoverFilter(self)
        self.context_back.setProperty('titleHover',False);self.context_back.installEventFilter(self.tab_hover)
        for item in self.tabs.values():
            item.setProperty('titleHover',False);item.installEventFilter(self.tab_hover)
        self.pivot.setIndicatorColor(QColor("transparent"),QColor("transparent"))
        self.icons={'launch':FluentIcon.PLAY,'download':FluentIcon.DOWNLOAD,'settings':FluentIcon.SETTING,'more':FluentIcon.APPLICATION}
        self._selected_group=None
        self.set_accent(QColor('#42a5f5'))

    def set_accent(self,color):
        self.accent=QColor(color)
        # A darker tone keeps white caption text legible for pastel accents.
        self.header_color=self.accent.darker(145)
        hue=self.header_color.name()
        header_qss=f'LauncherTitleBar#launcherTitleBar {{ background:{hue}; }} CaptionLabel#titleLabel {{ color:white; font-size:17px; font-weight:600; }} TitleBarButton {{ qproperty-normalColor:white; qproperty-hoverColor:white; qproperty-pressedColor:white; qproperty-hoverBackgroundColor:rgba(255,255,255,30); }}'
        # The native SegmentedWidget owns the moving selection surface.
        # Keep item geometry and background identical in every interaction state.
        pivot_qss=f"""
        SegmentedWidget {{ background:transparent; border:0; }}
        SegmentedItem[isSelected=false], SegmentedItem[isSelected=false]:hover,
        SegmentedItem[isSelected=false]:pressed, SegmentedItem[isSelected=true],
        SegmentedItem[isSelected=true]:hover, SegmentedItem[isSelected=true]:pressed {{
            color:white; font-size:14px; font-weight:500;
            background:transparent; border:0; margin:0; padding:8px 12px 8px 36px;
        }}
        SegmentedItem[isSelected=true], SegmentedItem[isSelected=true]:hover,
        SegmentedItem[isSelected=true]:pressed {{ color:{hue}; }}
        """
        pivot_qss+="""
        SegmentedItem[isSelected=false][titleHover=true] { background:rgba(255,255,255,30); border-radius:5px; }
        SegmentedItem[isSelected=false][titleHover=true]:pressed { background:rgba(255,255,255,48); border-radius:5px; }
        SegmentedItem[isSelected=true][titleHover=true] { background:rgba(255,255,255,24); border-radius:5px; }
        SegmentedItem[isSelected=true][titleHover=true]:pressed { background:rgba(255,255,255,40); border-radius:5px; }
        """
        setCustomStyleSheet(self,header_qss,header_qss)
        setCustomStyleSheet(self.pivot,pivot_qss,pivot_qss)
        for item in self.pivot.items.values():
            setCustomStyleSheet(item,pivot_qss,pivot_qss)
            item.setFixedSize(92,36)
        self.titleLabel.setTextColor(QColor('white'),QColor('white'))
        self._update_icons()

    def _update_icons(self):
        for key,item in self.tabs.items():
            color=self.header_color if key==self._selected_group else QColor('white')
            item.setIcon(self.icons[key].icon(color=color))

    def select_group(self,group):
        if group==self._selected_group:return
        self._selected_group=group
        self._update_icons()
        self.pivot.setCurrentItem(group)

    def setIcon(self, icon):
        if not icon.isNull():
            self.iconLabel.setPixmap(icon.pixmap(self.iconLabel.size(), self.devicePixelRatioF()))
        else:
            self.iconLabel.clear()

    def setTitle(self, title):
        wordmark = QPixmap(str(BRAND_DIR / 'wordmark.png'))
        if wordmark.isNull():
            super().setTitle(title)
            return
        scale = self.devicePixelRatioF()
        pixmap = wordmark.scaled(round(136 * scale), round(self.BRAND_HEIGHT * scale),
                                 Qt.KeepAspectRatio, Qt.SmoothTransformation)
        pixmap.setDevicePixelRatio(scale)
        self.titleLabel.setPixmap(pixmap)
        self.titleLabel.setAccessibleName(title)

    def set_context(self,title=None,back=None):
        self._context_back=back;active=title is not None
        for index in range(self.hBoxLayout.count()):
            item=self.hBoxLayout.itemAt(index)
            if item.spacerItem() and item.expandingDirections()&Qt.Horizontal:self.hBoxLayout.setStretch(index,0 if active else 1)
        self.context_row.setVisible(active);self.iconLabel.setVisible(not active);self.titleLabel.setVisible(not active);self.pivot.setVisible(not active)
        if active:self.context_title.setText(title)

    def canDrag(self,pos):
        return not (self.pivot.isVisible() and self.pivot.geometry().contains(pos)) and super().canDrag(pos)


class WelcomePanel(SimpleCardWidget):
    """Native Fluent card/labels/image, retaining homepage configuration API."""
    def __init__(self):
        super().__init__()
        self._background_pixmap=None
        self.background=ImageLabel(self)
        self.background.setBorderRadius(8,8,8,8)
        self.background.hide()
        self.text_panel=QWidget(self)
        self.text_panel.setObjectName('welcomeTextPanel')
        form=QVBoxLayout(self.text_panel)
        form.setContentsMargins(24,18,24,18)
        form.setSpacing(12)
        wordmark = ImageLabel(self.text_panel)
        wordmark.setImage(str(BRAND_DIR / 'wordmark.png'))
        wordmark.setScaledSize(QSize(144, 27))
        wordmark.setAccessibleName('CraftDock')
        form.addWidget(wordmark, alignment=Qt.AlignLeft)
        self.heading=SubtitleLabel('欢迎回来')
        self.heading.setWordWrap(True)
        self.heading.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Preferred)
        self.heading.setTextColor(QColor('#29465f'),QColor('#eef4fa'))
        self.description=BodyLabel('选好版本，随时出发。')
        self.description.setWordWrap(True)
        self.description.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Preferred)
        self.description.setTextColor(QColor('#7b8c9e'),QColor('#bac7d5'))
        form.addWidget(self.heading);form.addWidget(self.description);form.addStretch()
        layout=QVBoxLayout(self);layout.setContentsMargins(0,0,0,0);layout.addWidget(self.text_panel)

    @property
    def custom_title(self):return self.heading.text()
    @custom_title.setter
    def custom_title(self,value):self.heading.setText(str(value))
    @property
    def custom_subtitle(self):return self.description.text()
    @custom_subtitle.setter
    def custom_subtitle(self,value):self.description.setText(str(value))
    @property
    def background_pixmap(self):return self._background_pixmap
    @background_pixmap.setter
    def background_pixmap(self,value):
        self._background_pixmap=value
        enabled=value is not None and not value.isNull()
        self.background.setImage(value if enabled else None)
        if enabled:self.background.setScaledSize(self.size())
        self.background.setVisible(enabled)
        self.background.lower()
        self.text_panel.setAttribute(Qt.WA_StyledBackground,enabled)
        self.text_panel.setStyleSheet('QWidget#welcomeTextPanel { background:rgba(255,255,255,205); border-radius:8px; }' if enabled else '')

    def resizeEvent(self,event):
        super().resizeEvent(event)
        if hasattr(self,'background') and not self.background.isNull():self.background.setScaledSize(self.size())


def pcl_home(controller):
    old=controller.stack.widget(0)
    page=QWidget();outer=QHBoxLayout(page);outer.setContentsMargins(0,0,0,0);outer.setSpacing(0)
    sidebar=QWidget();sidebar.setObjectName('launchSidebar');sidebar.setFixedWidth(340)
    sidebar.setStyleSheet('QWidget#launchSidebar { background:#fcfdff; border-right:1px solid #d5e1f0; }')
    controller.home_sidebar=sidebar
    left=QVBoxLayout(sidebar);left.setContentsMargins(18,22,18,18);left.setSpacing(12)
    controller.login_modes=SegmentedWidget(sidebar)
    active=next((a for a in controller.cfg.data['accounts'] if a['id']==controller.cfg.data['active']),{})
    def switch_kind(kind):
        account=next((a for a in controller.cfg.data['accounts'] if a['kind']==kind),None)
        if account:
            controller.cfg.data['active']=account['id'];controller.cfg.save();controller.refresh_accounts()
        else:
            controller.login_modes.setCurrentItem('microsoft' if active.get('kind')=='microsoft' else 'offline')
            controller.navigate(5)
    controller.login_modes.addItem('microsoft','正版',onClick=lambda:switch_kind('microsoft'),icon=FluentIcon.CERTIFICATE)
    controller.login_modes.addItem('offline','离线',onClick=lambda:switch_kind('offline'),icon=FluentIcon.LINK)
    controller.login_modes.setCurrentItem('microsoft' if active.get('kind')=='microsoft' else 'offline')
    left.addWidget(controller.login_modes,0,Qt.AlignHCenter);left.addStretch(1)
    controller.home_avatar=AvatarWidget(sidebar);controller.home_avatar.setRadius(40)
    controller.home_avatar.setText(active.get('name','?'));controller.home_avatar.setBackgroundColor(QColor('#edf5fd'),QColor('#203647'))
    controller.home_avatar.setToolTip('点击管理账户；默认显示账号首字母')
    controller.home_avatar.clicked.connect(lambda:controller.navigate(5));left.addWidget(controller.home_avatar,0,Qt.AlignHCenter)
    controller.home_account.setObjectName('activeAccount');controller.home_account.setAlignment(Qt.AlignCenter);controller.home_account.setWordWrap(True)
    left.addWidget(controller.home_account)
    manage=ui.button('管理账号',lambda:controller.navigate(5));left.addWidget(manage,0,Qt.AlignHCenter);left.addStretch(1)
    controller.version_combo.setParent(sidebar);controller.version_combo.hide()
    controller.launch_button=ui.QPushButton('启动游戏');controller.launch_button.clicked.connect(controller.launch);controller.launch_button.setMinimumHeight(44)
    launch,bl=ui.card();bl.setContentsMargins(8,5,8,10);bl.setSpacing(0)
    setCustomStyleSheet(controller.launch_button,'PushButton { border:none; background:transparent; color:#1477cf; font-size:18px; }','')
    bl.addWidget(controller.launch_button)
    controller.selected_label.setFont(getFont(12));controller.selected_label.setTextColor(QColor('#8d9299'),QColor('#c6d3df'));controller.selected_label.setObjectName('selectedVersion');controller.selected_label.setWordWrap(False);controller.selected_label.setAlignment(Qt.AlignCenter);controller.selected_label.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Fixed)
    bl.addWidget(controller.selected_label);left.addWidget(launch)
    def version_settings():
        selected=controller.cfg.data.get('selected','')
        for i in range(controller.version_list.count()):
            if controller.version_list.item(i).data(Qt.UserRole)==selected:controller.version_list.setCurrentRow(i);break
        controller.version_options()
    links=QHBoxLayout();links.addWidget(ui.button('版本选择',lambda:controller.navigate(1)));links.addWidget(ui.button('版本设置',version_settings));left.addLayout(links)
    outer.addWidget(sidebar)
    canvas=QWidget();canvas.setObjectName('homeCanvas');canvas.setStyleSheet('QWidget#homeCanvas { background:qlineargradient(x1:0,y1:1,x2:1,y2:0,stop:0 #dbe4f5,stop:1 #d0eef3); }')
    body=QVBoxLayout(canvas);body.setContentsMargins(24,24,24,24)
    old_hero=controller.home_hero;hero=WelcomePanel();hero.setMinimumSize(0,0);hero.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Preferred)
    for name in ['custom_title','custom_subtitle','background_pixmap']:
        if hasattr(old_hero,name):setattr(hero,name,getattr(old_hero,name))
    controller.home_hero=hero;controller.home_intro_container=hero
    body.addWidget(hero);hero.setVisible(bool(controller.cfg.data.get('home_definition')) or bool(controller.cfg.data.get('background')))
    body.addWidget(controller.home_links,0,Qt.AlignLeft);body.addStretch(1)
    controller.home_hint.setParent(canvas);controller.home_hint.hide()
    outer.addWidget(canvas,1)
    controller.stack.removeWidget(old);controller.stack.insertWidget(0,page);old.deleteLater()
