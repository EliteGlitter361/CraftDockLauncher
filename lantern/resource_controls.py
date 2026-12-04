"""Native Fluent loading cards, compact paging and project details."""
from PySide6.QtCore import Qt,Signal,QPointF,QSize
from PySide6.QtWidgets import QWidget,QVBoxLayout,QHBoxLayout
from PySide6.QtGui import QPixmap,QPainter,QPen,QIcon,QPolygonF
from .qt_image_backend import install_qt_image_backend
install_qt_image_backend()
from qfluentwidgets import (IndeterminateProgressRing,BodyLabel,CaptionLabel,
    TransparentToolButton,FluentIcon,PushButton,MessageBoxBase,SubtitleLabel,ListWidget,themeColor)
from .fluent_components import SurfaceCard


class TaskLoadingView(QWidget):
    def __init__(self,cancel=None,parent=None,backdrop=False):
        super().__init__(parent)
        if backdrop:
            self.setObjectName('taskLoadingBackdrop');self.setAttribute(Qt.WA_StyledBackground)
            self.setStyleSheet('QWidget#taskLoadingBackdrop { background:#dceaf4; }')
        layout=QVBoxLayout(self);layout.addStretch()
        self.card=SurfaceCard(self);self.card.setFixedWidth(292)
        body=QVBoxLayout(self.card);body.setContentsMargins(22,22,22,18);body.setSpacing(12)
        self.spinner=IndeterminateProgressRing();self.spinner.setFixedSize(38,38);body.addWidget(self.spinner,0,Qt.AlignHCenter)
        self.status=BodyLabel('正在读取资源...',self.card);self.status.setAlignment(Qt.AlignCenter);body.addWidget(self.status)
        self.status.setWordWrap(True)
        self.phase = BodyLabel('', self.card) if backdrop else None
        if self.phase is not None:
            self.phase.setAlignment(Qt.AlignCenter)
            self.phase.setWordWrap(True)
            body.addWidget(self.phase)
            self.phase.hide()
        self.percentage=BodyLabel('0%',self.card);self.percentage.setAlignment(Qt.AlignCenter);body.addWidget(self.percentage)
        self.files = ListWidget(self.card) if backdrop else None
        if self.files is not None:
            self.files.setAccessibleName('下载项目')
            self.files.setFixedHeight(144)
            self.files.hide()
            body.addWidget(self.files)
        self.file_rows = ()
        layout.addWidget(self.card,0,Qt.AlignHCenter);layout.addStretch();self.spinner.stop()
    def update_files(self, transfers):
        if self.files is None:
            return
        rows = []
        for item in sorted(transfers, key=lambda item: item['state'] != 'active'):
            if item['state'] == 'complete':
                status = '已完成'
            elif item['state'] == 'failed':
                status = '失败'
            elif item['size']:
                status = f"{min(100, item['received'] * 100 // item['size'])}%"
            else:
                status = f"{item['received'] / 1024:.0f} KiB"
            rows.append(f"{status}  {item['name']}")
        rows = tuple(rows)
        if rows != self.file_rows:
            position = self.files.verticalScrollBar().value()
            self.files.clear()
            self.files.addItems(rows)
            for index, row in enumerate(rows):
                self.files.item(index).setToolTip(row)
            self.files.verticalScrollBar().setValue(position)
            self.file_rows = rows
        self.files.setVisible(bool(rows))
    def start(self,status='', *, title=''):
        self.status.setText(title or '正在读取资源...')
        if self.phase is not None:
            self.phase.hide()
        self.percentage.setText('0%');self.spinner.start()
    def update_progress(self,value,maximum,status=''):
        if self.phase is not None:
            self.phase.setText(status)
            self.phase.setVisible(bool(status and status != self.status.text()))
        value=max(0,int(value));maximum=max(0,int(maximum))
        self.percentage.setText(str(min(100,value*100//maximum) if maximum else 0)+'%')
    def stop(self):self.spinner.stop()
    def showEvent(self,event):super().showEvent(event);self.spinner.start()
    def hideEvent(self,event):self.spinner.stop();super().hideEvent(event)


def pager_icon(direction,color):
    image=QPixmap(48,48);image.setDevicePixelRatio(2);image.fill(Qt.transparent)
    painter=QPainter(image);painter.setRenderHint(QPainter.Antialiasing)
    painter.setPen(QPen(color,1.7,Qt.SolidLine,Qt.RoundCap,Qt.RoundJoin))
    paths={'first':[[(11,5),(5,12),(11,19)],[(19,5),(13,12),(19,19)]],
           'previous':[[(14,5),(8,12),(14,19)]],'next':[[(9,5),(15,12),(9,19)]]}
    for points in paths[direction]:painter.drawPolyline(QPolygonF([QPointF(x,y) for x,y in points]))
    painter.end();return QIcon(image)


class CompactPager(SurfaceCard):
    firstRequested=Signal()
    previousRequested=Signal()
    nextRequested=Signal()
    def __init__(self,parent=None):
        super().__init__(parent);self.setFixedSize(166,52)
        layout=QHBoxLayout(self);layout.setContentsMargins(10,7,10,7);layout.setSpacing(0)
        self.first=TransparentToolButton(FluentIcon.SKIP_BACK);self.first.setToolTip('第一页')
        self.previous=TransparentToolButton(FluentIcon.PAGE_LEFT);self.previous.setToolTip('上一页')
        self.number=BodyLabel('1');self.number.setAlignment(Qt.AlignCenter);self.number.setFixedWidth(24)
        self.next=TransparentToolButton(FluentIcon.CHEVRON_RIGHT);self.next.setToolTip('下一页')
        for button in [self.first,self.previous,self.next]:button.setFixedSize(36,36)
        layout.addWidget(self.first);layout.addWidget(self.previous);layout.addWidget(self.number);layout.addWidget(self.next)
        self.first.clicked.connect(self.firstRequested);self.previous.clicked.connect(self.previousRequested);self.next.clicked.connect(self.nextRequested)
        self.set_page(0,False)
    def set_page(self,page,more):
        self.number.setText(str(page+1));self.first.setEnabled(page>0);self.previous.setEnabled(page>0);self.next.setEnabled(more)
        self.refresh_colors()
    def refresh_colors(self):
        color=themeColor();self.number.setTextColor(color,color)
        for button,direction in [(self.first,'first'),(self.previous,'previous'),(self.next,'next')]:
            button.setIcon(pager_icon(direction,color));button.setIconSize(QSize(18,18))
    def set_busy(self):
        for button in [self.first,self.previous,self.next]:button.setEnabled(False)


class ResourceDetails(MessageBoxBase):
    def __init__(self,browser,item):
        super().__init__(browser.window());self.browser=browser;hit=item.data(Qt.UserRole)
        from .resource_names import resource_name
        title=SubtitleLabel(resource_name(hit));title.setWordWrap(True);self.viewLayout.addWidget(title)
        description=BodyLabel(hit.get('description',''));description.setWordWrap(True);self.viewLayout.addWidget(description)
        tips={'mod':'安装时校验游戏版本和加载器，并补全必需依赖。','modpack':'导入独立实例，并补齐游戏与运行依赖。','datapack':'选择包含 level.dat 的存档，安装到 datapacks。','resourcepack':'安装后请在游戏的资源包设置中启用。','shader':'需要 Iris 或 OptiFine，安装后在游戏内启用。'}
        note=CaptionLabel(tips[browser.kind]);note.setWordWrap(True);self.viewLayout.addWidget(note)
        website=PushButton('项目网页');website.clicked.connect(browser.open_resource);self.viewLayout.addWidget(website)
        self.yesButton.setText('下载并安装' if browser.kind=='modpack' else '安装到当前版本');self.cancelButton.setText('返回')
        self.yesButton.clicked.connect(browser.install_resource);self.widget.setMinimumWidth(450)
