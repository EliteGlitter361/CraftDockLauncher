"""Extra product pages authored independently of the PCL implementation."""
import json,time
from pathlib import Path
from PySide6.QtCore import Qt,QUrl
from PySide6.QtGui import QAction
from PySide6.QtWidgets import QWidget,QVBoxLayout,QFormLayout
from .fluent_dialogs import FluentFileDialog as QFileDialog, FluentMessageBox as QMessageBox
from .qt_image_backend import install_qt_image_backend
install_qt_image_backend()
from qfluentwidgets import TextEdit,LineEdit,PushButton,PrimaryPushButton,RoundMenu,DropDownPushButton,FluentIcon,SubtitleLabel,BodyLabel
from .extended import ExtendedLauncher
from .customization import validate_home
from .ui import label,row,button


class CompleteController(ExtendedLauncher):
    def __init__(self,settings=None):
        super().__init__(settings)
        page=QWidget()
        layout=QVBoxLayout(page);layout.setContentsMargins(30,24,30,22);layout.setSpacing(14)
        layout.addWidget(label('主页与维护','title'))
        layout.addWidget(BodyLabel('独立主页配置：标题、说明和 HTTPS 快捷入口。'))
        definition=self.cfg.data.get('home_definition') or validate_home({})
        self.home_editor=TextEdit()
        self.home_editor.setPlainText(json.dumps(definition,ensure_ascii=False,indent=2))
        self.home_editor.setMinimumHeight(180)
        layout.addWidget(self.home_editor,1)
        save=PrimaryPushButton('应用主页配置');save.clicked.connect(self.save_home)
        export=PushButton('导出配置');export.clicked.connect(self.export_home)
        load=PushButton('导入配置');load.clicked.connect(self.import_home)
        layout.addLayout(row(save,load,export))
        layout.addWidget(SubtitleLabel('启动器更新'))
        self.update_endpoint=LineEdit()
        self.update_endpoint.setText(self.cfg.data.get('update_url',''))
        self.update_endpoint.setPlaceholderText('自己的 HTTPS 更新清单地址；不填写时关闭在线更新检查')
        layout.addWidget(self.update_endpoint)
        check=PushButton('检查更新');check.clicked.connect(self.check_updates)
        clean=PushButton('清理未完成下载');clean.clicked.connect(self.clean_parts)
        folder=PushButton('打开更新目录');folder.clicked.connect(lambda:self.open_path(self.cfg.directory/'updates'))
        layout.addLayout(row(check,folder,clean))
        description=BodyLabel('更新文件按 SHA-256 校验后保存到本地，退出程序后可用解压包替换。\n更新清单字段：version、url、sha256、notes。清理断点不会删除已安装游戏。')
        description.setWordWrap(True);layout.addWidget(description)
        self.stack.addWidget(page)
        self.apply_custom_home()

    def home_page(self,layout):
        super().home_page(layout)
        self.home_links=DropDownPushButton('主页链接')
        quick=layout.itemAt(3).layout()
        quick.addWidget(self.home_links)

    def apply_custom_home(self):
        definition=validate_home(self.cfg.data.get('home_definition') or {})
        hero=self.home_hero
        if hasattr(self,'home_intro_container'):hero.setVisible(bool(self.cfg.data.get('home_definition')) or bool(self.cfg.data.get('background')))
        hero.custom_title=definition['title'];hero.custom_subtitle=definition['subtitle'];hero.update()
        menu=RoundMenu(parent=self.home_links)
        from PySide6.QtGui import QDesktopServices
        for item in definition['links']:
            action=QAction(item['text'],menu)
            action.triggered.connect(lambda checked=False,url=item['url']:QDesktopServices.openUrl(QUrl(url)))
            menu.addAction(action)
        self.home_links.setMenu(menu)
        self.home_links.setEnabled(bool(definition['links']))
        self.home_links.setVisible(bool(definition['links']))

    def save_home(self):
        try:
            definition=validate_home(json.loads(self.home_editor.toPlainText()))
            self.cfg.data['home_definition']=definition;self.cfg.save();self.apply_custom_home()
            self.info('主页配置已应用')
        except (ValueError,TypeError) as exc:self.show_error(exc)

    def import_home(self):
        path,_=QFileDialog.getOpenFileName(self,'导入独立主页配置','','JSON (*.json)')
        if not path:return
        try:
            definition=validate_home(json.loads(Path(path).read_text(encoding='utf-8-sig')))
            self.home_editor.setPlainText(json.dumps(definition,ensure_ascii=False,indent=2))
        except (ValueError,OSError) as exc:self.show_error(exc)

    def export_home(self):
        try:definition=validate_home(json.loads(self.home_editor.toPlainText()))
        except ValueError as exc:return self.show_error(exc)
        path,_=QFileDialog.getSaveFileName(self,'导出主页配置','homepage.json','JSON (*.json)')
        if path:Path(path).write_text(json.dumps(definition,ensure_ascii=False,indent=2),encoding='utf-8')

    def check_updates(self):
        url=self.update_endpoint.text().strip()
        if not url:return self.show_error('请先填写自己的更新清单地址')
        self.cfg.data['update_url']=url;self.cfg.save()
        def done(info):
            if not info['available']:return self.info('当前已是此更新源的最新版本')
            if QMessageBox.question(self,'发现新版本',info['version']+'\n'+info['notes']+'\n\n下载并验证更新包？')==QMessageBox.Yes:
                from PySide6.QtCore import QTimer
                QTimer.singleShot(0,lambda:self.run_task({'task':'download_update','url':info['url'],'sha256':info['sha256'],'target':str(self.cfg.directory/'updates'/('CraftDock-'+info['version']+'.zip'))},lambda r:self.info('已下载并校验更新：'+r['path']),'下载并验证启动器更新'))
        self.run_task({'task':'check_update','url':url},done,'检查启动器更新')

    def clean_parts(self):
        if not self.guard_idle():return
        root=self.cfg.root.resolve()
        files=[p for p in root.rglob('*') if p.is_file() and (p.name.endswith('.part') or p.name.endswith('.part.json')) and p.resolve().is_relative_to(root)]
        if QMessageBox.question(self,'清理断点',f'移除 {len(files)} 个未完成文件及断点记录？已下载部分将无法续传。')!=QMessageBox.Yes:return
        for file in files:file.unlink(missing_ok=True)
        self.info('断点缓存已清理；已安装游戏文件保留')
