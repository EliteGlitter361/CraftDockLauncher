"""Browser-assisted, hash-verified continuation for restricted pack files."""
from pathlib import Path
from PySide6.QtCore import Qt,QUrl,QStandardPaths,QSize
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import QHBoxLayout,QListWidgetItem
from .fluent_dialogs import FluentFileDialog as QFileDialog
from .qt_image_backend import install_qt_image_backend
install_qt_image_backend()
from qfluentwidgets import MessageBoxBase,SubtitleLabel,BodyLabel,CaptionLabel,ListWidget,PushButton
from .pack_files import matches


class ManualPackFilesDialog(MessageBoxBase):
    def __init__(self,missing,parent=None):
        super().__init__(parent);self.missing=missing;self.found={}
        self.viewLayout.addWidget(SubtitleLabel('补充整合包文件',self));note=BodyLabel('部分文件未提供第三方下载地址。请从项目网页下载原文件，再选择下载的文件，校验通过后继续安装。',self);note.setWordWrap(True);self.viewLayout.addWidget(note)
        self.listing=ListWidget(self);self.listing.setMinimumHeight(180);self.viewLayout.addWidget(self.listing)
        buttons=QHBoxLayout()
        for text,action in [('打开选中项目网页',self.open_page),('选择下载的文件',self.browse),('扫描下载文件夹',self.scan_downloads)]:
            button=PushButton(text,self);button.clicked.connect(action);buttons.addWidget(button)
        self.viewLayout.addLayout(buttons);self.status=CaptionLabel(self);self.status.setWordWrap(True);self.viewLayout.addWidget(self.status)
        self.yesButton.setText('校验并继续');self.cancelButton.setText('稍后继续');self.widget.setMinimumWidth(640)
        self.scan_downloads()
    def add_paths(self,paths):
        mismatches=[]
        for path in paths:
            for entry in self.missing:
                if matches(path,entry['hashes']):self.found[entry['name']]=str(Path(path).resolve())
                elif Path(path).is_file() and Path(path).name==entry['name']:mismatches.append(entry['name'])
        self.listing.clear()
        for entry in self.missing:
            item=QListWidgetItem(('✓ 已校验  ' if entry['name'] in self.found else '等待下载  ')+entry['name']);item.setData(Qt.UserRole,entry);item.setToolTip(entry['name']);item.setSizeHint(QSize(480,40));self.listing.addItem(item)
        self.listing.setCurrentRow(next((i for i,e in enumerate(self.missing) if e['name'] not in self.found),0))
        self.status.setText('已校验 '+str(len(self.found))+' / '+str(len(self.missing))+' 个文件。'+('同名文件校验不符，请下载指定版本：'+', '.join(mismatches) if mismatches else '已下载的游戏文件会保留。'))
        self.yesButton.setEnabled(len(self.found)==len(self.missing))
    def browse(self):
        paths,_=QFileDialog.getOpenFileNames(self,'选择从项目网页下载的原文件',QStandardPaths.writableLocation(QStandardPaths.DownloadLocation),'游戏资源 (*.jar *.zip *.mrpack);;所有文件 (*)')
        self.add_paths(paths)
    def scan_downloads(self):
        folder=Path(QStandardPaths.writableLocation(QStandardPaths.DownloadLocation))
        self.add_paths([folder/e['name'] for e in self.missing])
    def open_page(self):
        item=self.listing.currentItem()
        if item:QDesktopServices.openUrl(QUrl(item.data(Qt.UserRole)['url']))
    def selected_paths(self):return list(self.found.values())
