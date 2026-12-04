from __future__ import annotations
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time
import minecraft_launcher_lib as mc
from PySide6.QtCore import Qt, QProcess, QUrl, QPointF, Signal
from PySide6.QtGui import QColor, QDesktopServices, QFont, QPainter, QLinearGradient, QPolygonF, QIcon, QPixmap
from PySide6.QtWidgets import (QApplication, QMainWindow, QWidget, QFrame, QLabel,
    QPushButton, QVBoxLayout, QHBoxLayout, QStackedWidget, QComboBox,
    QLineEdit, QSpinBox, QCheckBox, QListWidget, QListWidgetItem, QTextEdit,
    QProgressBar, QFormLayout)
from .fluent_dialogs import FluentFileDialog as QFileDialog, FluentFormDialog, FluentMessageBox as QMessageBox, FluentInputDialog as QInputDialog
from .core import APP_NAME, Settings, installed_versions, resolve_version, version_dir, safe_child, offline_account, protect, diagnose

STYLE = '''
* { font-family: "Microsoft YaHei UI", "Segoe UI"; font-size: 13px; }
QMainWindow, QDialog { background: #0c131e; }
QWidget { color: #dce7ef; }
QWidget#sidebar { background: #101a27; border-right: 1px solid #243242; }
QFrame#card { background: #142131; border: 1px solid #293b4e; border-radius: 14px; }
QLabel#title { font-size: 28px; font-weight: 700; }
QLabel#muted { color: #8fa4b8; }
QLabel#eyebrow { color: #5edab4; font-size: 11px; font-weight: 700; }
QLabel#brand { color: #e9fff8; font-size: 20px; font-weight: 700; }
QPushButton { background: #1c2c40; border: 1px solid #30445b; padding: 10px 17px; border-radius: 8px; }
QPushButton:hover { background: #2a4058; border-color: #5b849c; }
QPushButton:disabled { color: #65788b; background: #192331; }
QPushButton#primary { background: #65dfb6; color: #09251e; font-weight: 700; border: none; }
QPushButton#primary:hover { background: #8bf2cc; }
QPushButton#launch { background: #65dfb6; color: #08251c; font-size: 20px; font-weight: 700; border: none; padding: 19px; }
QPushButton#nav { text-align: left; background: transparent; border: none; padding: 13px 18px; color: #95aabe; }
QPushButton#nav:checked { background: #203a3d; color: #7aeac3; border-left: 3px solid #65dfb6; border-radius: 6px; }
QLineEdit, QComboBox, QSpinBox { background: #0e1927; border: 1px solid #30455a; padding: 9px; border-radius: 7px; selection-background-color: #27634f; }
QComboBox QAbstractItemView { background: #172638; selection-background-color: #2c554e; }
QListWidget, QTextEdit { background: #101c2a; border: 1px solid #2b4054; border-radius: 10px; padding: 7px; }
QListWidget::item { padding: 13px; border-bottom: 1px solid #213246; }
QListWidget::item:selected { background: #20483f; color: #99f1d1; border-radius: 5px; }
QProgressBar { background: #213448; border: none; border-radius: 4px; height: 7px; text-align: center; }
QProgressBar::chunk { background: #65dfb6; border-radius: 4px; }
QScrollBar:vertical { background: #112030; width: 8px; }
QScrollBar::handle:vertical { background: #395369; min-height: 30px; border-radius: 4px; }
QCheckBox { spacing: 10px; }
QToolTip { background: #20364a; color: #fff; border: 1px solid #47617a; }
'''


def label(text, name=None):
    w = QLabel(text)
    if hasattr(w,'setTextColor'):
        w.setTextColor(QColor('#7a8796' if name in {'muted','emptyState'} else '#26364a'),QColor('#e4eaf2'))
    if name:
        w.setObjectName(name)
    return w


def button(text, fn, primary=False):
    w = QPushButton(text)
    if primary:
        w.setObjectName('primary')
    w.clicked.connect(fn)
    return w


def row(*widgets):
    layout = QHBoxLayout()
    layout.setSpacing(10)
    for w in widgets:
        layout.addWidget(label(w) if isinstance(w, str) else w)
    return layout


def card():
    w = QFrame()
    w.setObjectName('card')
    layout = QVBoxLayout(w)
    layout.setContentsMargins(22, 20, 22, 20)
    layout.setSpacing(14)
    return w, layout


class Landscape(QWidget):
    def __init__(self):
        super().__init__()
        self.setMinimumHeight(270)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        background=getattr(self,'background_pixmap',None)
        if background is not None and not background.isNull():
            p.drawPixmap(self.rect(),background)
            return
        gradient = QLinearGradient(0, 0, self.width(), self.height())
        gradient.setColorAt(0, QColor('#153b45'))
        gradient.setColorAt(1, QColor('#19273d'))
        p.setPen(Qt.NoPen)
        p.setBrush(gradient)
        p.drawRoundedRect(self.rect(), 16, 16)
        p.setBrush(QColor('#c5edd3'))
        p.drawEllipse(QPointF(self.width() * .80, 67), 28, 28)
        def polygon(points, color):
            p.setBrush(QColor(color))
            p.drawPolygon(QPolygonF([QPointF(x, y) for x, y in points]))
        w, h = self.width(), self.height()
        polygon([(w*.3,h),(w*.6,100),(w*.85,h)], '#214752')
        polygon([(w*.55,h),(w*.84,116),(w*1.1,h)], '#28505a')
        def block(x, y, size, height, top='#60b18b'):
            a, b = size, size*.48
            polygon([(x,y),(x+a,y-b),(x+2*a,y),(x+a,y+b)], top)
            polygon([(x,y),(x+a,y+b),(x+a,y+b+height),(x,y+height)], '#2a695b')
            polygon([(x+a,y+b),(x+2*a,y),(x+2*a,y+height),(x+a,y+b+height)], '#214d48')
        for x, y, size, height in [(w*.57,h*.65,55,85),(w*.75,h*.78,47,100),(w*.87,h*.58,34,100)]:
            block(x,y,size,height)
        block(w*.65,h*.43,15,55,'#4a7562')
        block(w*.62,h*.30,35,42,'#579976')
        block(w*.64,h*.23,25,32,'#70b78d')
        p.setPen(QColor('#81ddbf'))
        p.setFont(QFont('Segoe UI', 10, QFont.Bold))
        p.drawText(28, 42, 'YOUR NEXT ADVENTURE')
        p.setPen(QColor('#effbf7'))
        p.setFont(QFont('Microsoft YaHei UI', 26, QFont.Bold))
        p.drawText(28, 100, getattr(self,'custom_title','从这里，开启新世界。'))
        p.setPen(QColor('#afcfc9'))
        p.setFont(QFont('Microsoft YaHei UI', 11))
        p.drawText(30, 140, getattr(self,'custom_subtitle','每一个方块，都是新的可能。'))
        p.setPen(QColor('#91b8b6'))
        p.drawText(30, h-28, 'JAVA EDITION  /  CraftDock')


class Launcher(QMainWindow):
    taskStarted = Signal(str)
    def __init__(self, settings=None):
        super().__init__()
        self.cfg = settings or Settings()
        self.worker = self.game = self.done_callback = None
        self.buffer = b''
        self.had_result = self.failed = False
        self.manifest, self.secrets = [], []
        self.login_data = None
        self.setWindowTitle(APP_NAME + ' · Minecraft Java 启动器')
        self.resize(1180, 800)
        self.setMinimumSize(1060, 730)
        self.setStyleSheet(STYLE)
        self.log_path = self.cfg.directory / 'logs' / 'launcher.log'
        self.setWindowIcon(self.make_icon())
        central = QWidget()
        self.setCentralWidget(central)
        outer = QHBoxLayout(central)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        side = QWidget()
        side.setObjectName('sidebar')
        side.setFixedWidth(196)
        sl = QVBoxLayout(side)
        sl.setContentsMargins(16, 26, 16, 22)
        sl.setSpacing(7)
        sl.addWidget(label(APP_NAME, 'brand'))
        sl.addSpacing(28)
        self.nav = []
        self.stack = QStackedWidget()
        titles = ['启动游戏', '版本管理', '下载游戏', '资源中心', '本地模组', '账户管理', '启动设置', '日志与诊断']
        methods = [self.home_page, self.versions_page, self.download_page, self.resources_page,
                   self.mods_page, self.accounts_page, self.settings_page, self.logs_page]
        for i, (title, make) in enumerate(zip(titles, methods)):
            nav = button(f'{i+1:02d}   {title}', lambda checked=False, n=i: self.navigate(n))
            nav.setCheckable(True)
            nav.setObjectName('nav')
            self.nav.append(nav)
            sl.addWidget(nav)
            page = QWidget()
            layout = QVBoxLayout(page)
            layout.setContentsMargins(30, 24, 30, 22)
            layout.setSpacing(17)
            layout.addWidget(label(title, 'title'))
            make(layout)
            self.stack.addWidget(page)
        sl.addStretch()
        sl.addWidget(label('独立实现 · v0.2.0', 'muted'))
        sl.addWidget(label('Python  /  PySide6', 'muted'))
        outer.addWidget(side)
        right = QVBoxLayout()
        right.setSpacing(0)
        right.addWidget(self.stack)
        footer = QFrame()
        footer.setStyleSheet('QFrame { background: #101c2a; }')
        fl = QVBoxLayout(footer)
        fl.setContentsMargins(30, 10, 30, 13)
        self.task_status = label('就绪 · 选择版本，开始你的旅程', 'muted')
        self.task_status.setWordWrap(True)
        self.task_status.setMinimumWidth(0)
        self.cancel_button = button('取消任务', self.cancel_task)
        self.cancel_button.setEnabled(False)
        fl.addLayout(row(self.task_status, self.cancel_button))
        self.progress = QProgressBar()
        self.progress.setTextVisible(False)
        self.progress.setRange(0, 100)
        self.progress.setValue(0)
        fl.addWidget(self.progress)
        right.addWidget(footer)
        outer.addLayout(right, 1)
        self.refresh_local()
        self.refresh_accounts()
        self.navigate(0)

    @staticmethod
    def make_icon():
        from .game_art import launcher_icon
        return launcher_icon()

    def navigate(self, n):
        self.stack.setCurrentIndex(n)
        for i, nav in enumerate(self.nav):
            nav.setChecked(n == i)
        if n == 4:
            self.refresh_mods()

    def home_page(self, layout):
        self.home_hero = Landscape()
        layout.addWidget(self.home_hero)
        box, bl = card()
        bl.addWidget(label('READY TO PLAY', 'eyebrow'))
        self.selected_label = label('尚未安装游戏', 'title')
        self.selected_label.setWordWrap(True)
        bl.addWidget(self.selected_label)
        self.version_combo = QComboBox()
        self.version_combo.setMinimumWidth(260)
        self.version_combo.currentTextChanged.connect(self.select_version)
        self.home_account = label('请先添加账户', 'muted')
        bl.addLayout(row(self.version_combo, self.home_account))
        self.launch_button = button('▶   启动游戏', self.launch)
        self.launch_button.setObjectName('launch')
        bl.addWidget(self.launch_button)
        layout.addWidget(box)
        layout.addLayout(row(button('↓  安装新版本', lambda: self.navigate(2)),
                             button('▦  打开游戏目录', self.open_game_dir),
                             button('◎  管理账户', lambda: self.navigate(5))))
        self.home_hint = label('支持原版与常用加载器 · 每个版本可独立配置', 'muted')
        layout.addWidget(self.home_hint)
        layout.addStretch()

    def versions_page(self, layout):
        layout.addWidget(label('读取标准 .minecraft/versions 目录；可在设置中切换游戏目录。', 'muted'))
        self.version_list = QListWidget()
        self.version_list.itemDoubleClicked.connect(lambda _: self.use_selected_version())
        layout.addWidget(self.version_list, 1)
        layout.addLayout(row(button('设为启动版本', self.use_selected_version, True),
                             button('刷新', self.refresh_local), button('补全文件', self.repair),
                             button('独立设置', self.version_options)))
        layout.addLayout(row(button('导入 .mrpack', self.import_pack),
                             button('备份存档与配置', self.backup), button('恢复备份', self.restore),
                             button('移至回收目录', self.trash_version)))
        layout.addWidget(label('移除版本保留在 .voyager-trash 中，可手动恢复。\n备份为本启动器 ZIP 格式，不等同于标准整合包。', 'muted'))

    def download_page(self, layout):
        layout.addWidget(label('Mojang 官方版本列表 · 游戏本体、依赖、资源与 Java 运行时', 'muted'))
        self.download_filter = QComboBox()
        for title, value in [('正式版', 'release'), ('快照 / 预发布', 'snapshot'), ('远古版本', 'old'), ('全部版本', 'all')]:
            self.download_filter.addItem(title, value)
        self.download_filter.currentIndexChanged.connect(self.filter_manifest)
        self.download_query = QLineEdit()
        self.download_query.setPlaceholderText('筛选版本，例如 1.21、1.20.1')
        self.download_query.textChanged.connect(self.filter_manifest)
        layout.addLayout(row(self.download_filter, self.download_query, button('获取版本列表', self.fetch_manifest, True)))
        self.download_list = QListWidget()
        layout.addWidget(self.download_list, 1)
        self.loader = QComboBox()
        for title, value in [('原版 Vanilla', 'vanilla'), ('Fabric', 'fabric'), ('Forge', 'forge'), ('NeoForge', 'neoforge'), ('Quilt', 'quilt')]:
            self.loader.addItem(title, value)
        self.loader.currentIndexChanged.connect(self.clear_loader_versions)
        self.download_list.currentItemChanged.connect(self.clear_loader_versions)
        self.loader_version = QComboBox()
        self.loader_version.addItem('自动选择最新', '')
        layout.addLayout(row(self.loader, self.loader_version, button('查询加载器版本', self.fetch_loaders)))
        layout.addLayout(row(button('安装所选版本', self.install_selected, True),
                             label('自动补齐本体、依赖与 Java。', 'muted')))

    def resources_page(self, layout):
        layout.addWidget(label('Modrinth · 按游戏版本与加载器过滤；递归补齐必需依赖。', 'muted'))
        self.resource_query = QLineEdit()
        self.resource_query.setPlaceholderText('搜索模组、材质包、光影，例如 Sodium')
        self.resource_query.returnPressed.connect(self.search_resources)
        self.resource_kind = QComboBox()
        for title, value in [('模组', 'mod'), ('材质包', 'resourcepack'), ('光影', 'shader')]:
            self.resource_kind.addItem(title, value)
        layout.addLayout(row(self.resource_query, self.resource_kind, button('搜索', self.search_resources, True)))
        self.resource_game = QLineEdit()
        self.resource_game.setPlaceholderText('Minecraft 版本（如 1.20.1）')
        self.resource_loader = QComboBox()
        self.resource_loader.addItems(['fabric', 'forge', 'neoforge', 'quilt'])
        layout.addLayout(row('兼容版本', self.resource_game, '加载器', self.resource_loader))
        self.resource_list = QListWidget()
        layout.addWidget(self.resource_list, 1)
        self.resource_page = 0
        layout.addLayout(row(button('上一页', lambda: self.search_resources(-1)),
                             button('下一页', lambda: self.search_resources(1)),
                             button('项目网页', self.open_resource),
                             button('安装到当前启动版本', self.install_resource, True)))
        layout.addWidget(label('光影需 Iris / OptiFine 等组件；下载文件后仍需在游戏内启用。', 'muted'))

    def mods_page(self, layout):
        self.mods_hint = label('', 'muted')
        self.mods_hint.setWordWrap(True)
        layout.addWidget(self.mods_hint)
        self.mod_list = QListWidget()
        layout.addWidget(self.mod_list, 1)
        layout.addLayout(row(button('添加 .jar 文件', self.add_mod), button('启用 / 禁用', self.toggle_mod),
                             button('打开目录', lambda: self.open_game_subdir('mods')), button('刷新', self.refresh_mods)))
        layout.addWidget(label('禁用使用 .jar.disabled 后缀，保留原文件。', 'muted'))

    def accounts_page(self, layout):
        layout.addWidget(label('离线账户用于离线游戏；正版服务器需要拥有 Java 版的微软账户。', 'muted'))
        self.account_list = QListWidget()
        layout.addWidget(self.account_list, 1)
        layout.addLayout(row(button('添加离线账户', self.add_offline, True),
                             button('设为当前账户', self.activate_account), button('移除账户', self.remove_account)))
        box, bl = card()
        bl.addWidget(label('MICROSOFT ACCOUNT', 'eyebrow'))
        hint = label('先在启动设置中填写自己的 Microsoft Client ID 与重定向 URI。\n在系统浏览器授权，然后复制最终跳转地址回来，无需输入密码。', 'muted')
        hint.setWordWrap(True)
        bl.addWidget(hint)
        bl.addLayout(row(button('① 打开微软授权', self.start_login), button('② 粘贴回调并完成登录', self.finish_login, True)))
        bl.addWidget(label('Windows DPAPI 加密刷新凭据；每次启动自动刷新会话。', 'muted'))
        layout.addWidget(box)

    def settings_page(self, layout):
        box, bl = card()
        form = QFormLayout()
        form.setVerticalSpacing(12)
        self.root_edit = QLineEdit(self.cfg.data['root'])
        root_row = QWidget()
        root_row.setLayout(row(self.root_edit, button('选择', self.pick_root)))
        form.addRow('游戏目录', root_row)
        self.java_edit = QLineEdit(self.cfg.data['java'])
        self.java_edit.setPlaceholderText('留空：自动下载游戏要求的 Java')
        java_row = QWidget()
        java_row.setLayout(row(self.java_edit, button('选择', self.pick_java), button('扫描', self.scan_java)))
        form.addRow('Java 路径', java_row)
        self.memory = QSpinBox()
        self.memory.setRange(512, 65536)
        self.memory.setSingleStep(512)
        self.memory.setSuffix(' MB')
        self.memory.setValue(self.cfg.data['memory'])
        form.addRow('最大内存', self.memory)
        self.width_edit, self.height_edit = QSpinBox(), QSpinBox()
        for spin, value in [(self.width_edit, self.cfg.data['width']), (self.height_edit, self.cfg.data['height'])]:
            spin.setRange(320, 7680)
            spin.setValue(value)
        resolution = QWidget()
        resolution.setLayout(row(self.width_edit, '×', self.height_edit))
        form.addRow('游戏分辨率', resolution)
        self.jvm_edit = QLineEdit(self.cfg.data['jvm'])
        self.jvm_edit.setPlaceholderText('带空格的值使用双引号')
        form.addRow('JVM 参数', self.jvm_edit)
        self.isolated = QCheckBox('按版本隔离存档、模组和配置')
        self.isolated.setChecked(self.cfg.data['isolated'])
        form.addRow('', self.isolated)
        self.client_id = QLineEdit(self.cfg.data['client_id'])
        self.client_id.setPlaceholderText('自己的 Microsoft 应用 Client ID')
        form.addRow('微软 Client ID', self.client_id)
        self.redirect = QLineEdit(self.cfg.data['redirect'])
        form.addRow('重定向 URI', self.redirect)
        bl.addLayout(form)
        bl.addWidget(button('保存设置', self.save_settings, True))
        layout.addWidget(box)
        note = label('微软应用需允许个人账户、公用客户端，并获得 Minecraft API 许可。\n切换目录或隔离选项不会自动移动已有存档，请先备份。', 'muted')
        note.setWordWrap(True)
        layout.addWidget(note)
        layout.addStretch()

    def logs_page(self, layout):
        layout.addLayout(row(button('诊断当前日志', self.analyze_logs, True),
                             button('读取游戏日志', self.load_game_log),
                             button('导出日志', self.export_logs), button('清空显示', lambda: self.logs.clear())))
        self.logs = QTextEdit()
        self.logs.setReadOnly(True)
        self.logs.setFont(QFont('Consolas', 10))
        self.logs.document().setMaximumBlockCount(5000)
        layout.addWidget(self.logs, 1)
        self.stop_game_button = button('停止游戏进程', self.stop_game)
        self.stop_game_button.setEnabled(False)
        layout.addWidget(self.stop_game_button)

    def show_error(self, message):
        QMessageBox.warning(self, APP_NAME, str(message))

    def info(self, message):
        QMessageBox.information(self, APP_NAME, str(message))

    def guard_idle(self):
        if self.worker is not None or self.game is not None:
            self.show_error('请先完成或取消后台任务，并关闭正在运行的游戏。')
            return False
        return True

    def log(self, message):
        message = str(message)
        for secret in self.secrets:
            if secret and len(secret) > 5:
                message = message.replace(secret, '[已隐藏凭据]')
        import re
        message = re.sub(r'(?i)(accessToken|access_token|refresh_token|Authorization)([\s=:"\x27]+)([^\s,"\x27]+)', r'\1\2[已隐藏]', message)
        line = time.strftime('%H:%M:%S') + '  ' + message
        self.logs.append(line.replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;'))
        try:
            self.log_path.parent.mkdir(parents=True, exist_ok=True)
            if self.log_path.exists() and self.log_path.stat().st_size > 4 * 1024**2:
                self.log_path.replace(self.log_path.with_suffix('.previous.log'))
            with self.log_path.open('a', encoding='utf-8') as f:
                f.write(line + '\n')
        except OSError:
            pass

    def run_task(self, payload, callback=None, title='正在处理'):
        if self.worker is not None:
            self.show_error('已有后台任务正在运行，请稍候或取消。')
            return
        if self.game is not None and payload['task'] in {'install', 'mrpack', 'resource', 'download_pack', 'restore', 'backup', 'launch'}:
            self.show_error('请先关闭游戏，再修改或备份游戏文件。')
            return
        self.done_callback = callback
        self.buffer = b''
        self.failed = self.had_result = False
        self.task_name = payload['task']
        self.task_title = title
        self.download_files = {}
        self.download_metrics = {}
        self.task_status.setText(title)
        self.progress.setRange(0, 0)
        self.cancel_button.setEnabled(True)
        self.launch_button.setEnabled(False)
        proc = QProcess(self)
        self.worker = proc
        proc.setWorkingDirectory(str(Path(__file__).resolve().parents[1]))
        from PySide6.QtCore import QProcessEnvironment
        env = QProcessEnvironment.systemEnvironment()
        env.insert('PYTHONIOENCODING', 'utf-8')
        env.insert('PYTHONUNBUFFERED', '1')
        proc.setProcessEnvironment(env)
        args = ['--worker'] if getattr(sys, 'frozen', False) else [str(Path(__file__).resolve().parents[1] / 'main.py'), '--worker']
        proc.readyReadStandardOutput.connect(self.read_worker)
        proc.readyReadStandardError.connect(self.read_worker_error)
        proc.finished.connect(self.worker_finished)
        proc.errorOccurred.connect(lambda error: self.failed_start(proc) if error == QProcess.FailedToStart else None)
        proc.started.connect(lambda: (proc.write((json.dumps(payload, ensure_ascii=False) + '\n').encode('utf-8')), proc.closeWriteChannel()))
        self.log(title)
        proc.start(sys.executable, args)
        if self.worker is proc:
            self.taskStarted.emit(self.task_name)

    def failed_start(self, proc):
        self.worker_error(proc.errorString())
        self.worker = None
        self.cancel_button.setEnabled(False)
        self.launch_button.setEnabled(self.game is None)
        self.progress.setRange(0, 100)
        self.progress.setValue(0)
        proc.deleteLater()

    def worker_error(self, message):
        self.failed = True
        self.log(message)
        self.task_status.setText('任务失败 · ' + message[:90])

    def read_worker_error(self):
        data = bytes(self.worker.readAllStandardError()).decode('utf-8', errors='replace')
        if data.strip() and self.task_name not in {'login', 'launch','profile','ygg_login'}:
            self.log(data[-5000:])

    def read_worker(self):
        self.buffer += bytes(self.worker.readAllStandardOutput())
        while b'\n' in self.buffer:
            line, self.buffer = self.buffer.split(b'\n', 1)
            try:
                event = json.loads(line)
            except (ValueError, UnicodeError):
                continue
            kind, data = event['event'], event['data']
            if kind == 'status':
                self.task_status.setText(str(data)[:110])
            elif kind=='source':
                self.task_status.setText('备用下载源：'+str(data.get('to','')))
            elif kind == 'download_file':
                self.download_files[data['id']] = data
                self.download_metrics = data
                finished = [key for key, item in self.download_files.items() if item['state'] != 'active']
                for key in finished[:-8]:
                    del self.download_files[key]
            elif kind=='network_summary':
                self.log('下载统计：'+str(data['downloads'])+' 个文件；请求 '+str(data['requests'])+' 次；来源 '+', '.join(data['hosts']))
            elif kind=='ygg_account':
                self.store_ygg_refresh(data)
            elif kind == 'maximum':
                self.progress.setRange(0, max(0,min(2147483647,int(data))))
            elif kind == 'progress':
                self.progress.setValue(min(int(data), self.progress.maximum()))
            elif kind == 'error':
                self.worker_error(data)
            elif kind == 'account':
                try:
                    self.store_microsoft(data)
                except Exception:
                    self.worker_error('无法加密保存凭据，请重新登录')
            elif kind == 'result':
                self.had_result = True
                self.pending_result = data

    def worker_finished(self, code, status):
        self.read_worker()
        old = self.worker
        self.worker = None
        old.deleteLater()
        self.cancel_button.setEnabled(False)
        self.launch_button.setEnabled(self.game is None)
        self.progress.setRange(0, 100)
        success = self.had_result and not self.failed and code == 0
        self.progress.setValue(100 if success else 0)
        if success:
            self.task_status.setText('任务完成')
            callback, self.done_callback = self.done_callback, None
            try:
                if callback:
                    callback(self.pending_result)
            except Exception as exc:
                self.show_error(str(exc))
                self.log(str(exc))
        elif not self.failed:
            self.task_status.setText('任务已取消或中断 · 可重新执行以补全文件')
        self.done_callback = None
        self.pending_result = None

    def cancel_task(self):
        if self.worker:
            self.log('取消后台任务')
            self.failed = True
            self.task_status.setText('任务已取消；重新安装可补全未完成文件')
            if os.name == 'nt':
                subprocess.run(['taskkill', '/PID', str(self.worker.processId()), '/T', '/F'], capture_output=True, creationflags=0x08000000)
            else:
                self.worker.kill()

    def refresh_local(self):
        from .version_settings import version_name
        entries = installed_versions(self.cfg.root)
        selected = self.cfg.data['selected']
        self.version_combo.blockSignals(True)
        self.version_combo.clear()
        self.version_list.clear()
        for entry in entries:
            self.version_combo.addItem(entry['id'])
            item = QListWidgetItem(version_name(self.cfg, entry['id']) + '\n' + entry['type'] + '   ·   基础版本 ' + entry['base'])
            item.setData(Qt.UserRole, entry['id'])
            self.version_list.addItem(item)
        if selected in [e['id'] for e in entries]:
            self.version_combo.setCurrentText(selected)
        self.version_combo.blockSignals(False)
        if self.version_combo.count():
            self.select_version(self.version_combo.currentText())
        else:
            self.cfg.data['selected'] = ''
            self.selected_label.setText('尚未安装游戏')
            self.home_hint.setText('先在「下载游戏」安装版本，或在「启动设置」选择已有游戏目录。')

    def select_version(self, version):
        self.cfg.data['selected'] = version
        self.cfg.save()
        from .version_settings import version_name
        self.selected_label.setText(version_name(self.cfg, version) if version else '尚未安装游戏')
        if version:
            opts = self.cfg.options(version)
            self.home_hint.setText(f'{opts["memory"]} MB 内存  ·  ' + ('版本隔离已启用' if opts['isolated'] else '共享游戏目录'))
            try:
                info = resolve_version(self.cfg.root, version)
                self.resource_game.setText(info['base_version'])
                for loader in ['fabric', 'quilt', 'neoforge', 'forge']:
                    if loader in version.lower():
                        self.resource_loader.setCurrentText(loader)
                        break
            except ValueError:
                pass

    def current_version(self, list_selection=False):
        if list_selection and self.version_list.currentItem():
            return self.version_list.currentItem().data(Qt.UserRole)
        version = self.cfg.data['selected']
        if not version:
            raise ValueError('请先选择一个已安装的游戏版本')
        return version

    def use_selected_version(self):
        if self.version_list.currentItem():
            self.version_combo.setCurrentText(self.version_list.currentItem().data(Qt.UserRole))
            self.navigate(0)

    def game_dir(self, version):
        override = self.cfg.options(version).get('game_dir')
        return Path(override) if override else self.cfg.game_dir(version)

    def open_path(self, path):
        path = Path(path)
        path.mkdir(parents=True, exist_ok=True)
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(path.resolve())))

    def open_game_dir(self):
        try:
            self.open_path(self.game_dir(self.current_version()))
        except ValueError as exc:
            self.show_error(exc)

    def open_game_subdir(self, name):
        try:
            self.open_path(self.game_dir(self.current_version()) / name)
        except ValueError as exc:
            self.show_error(exc)

    def fetch_manifest(self):
        self.run_task({'task': 'manifest'}, self.manifest_loaded, '正在获取 Mojang 版本列表')

    def manifest_loaded(self, data):
        self.manifest = data
        self.filter_manifest()
        self.log(f'获取到 {len(data)} 个 Minecraft 版本')

    def filter_manifest(self):
        selected = self.download_filter.currentData()
        query = self.download_query.text().strip().lower()
        self.download_list.clear()
        for entry in self.manifest:
            kind = entry['type']
            if selected != 'all' and not (kind.startswith('old') if selected == 'old' else kind == selected):
                continue
            if query not in entry['id'].lower():
                continue
            item = QListWidgetItem(f'{entry["id"]}    ·    {kind}    ·    {entry["releaseTime"][:10]}')
            item.setData(Qt.UserRole, entry['id'])
            self.download_list.addItem(item)

    def clear_loader_versions(self, *args):
        self._loader_versions_key=None
        if hasattr(self, 'loader_version'):
            self.loader_version.clear()
            self.loader_version.addItem('自动选择最新', '')

    def fetch_loaders(self):
        item = self.download_list.currentItem()
        if not item or self.loader.currentData() == 'vanilla':
            self.show_error('请先选择游戏版本和一个模组加载器')
            return
        key=(item.data(Qt.UserRole),self.loader.currentData())
        def loaded(versions):
            current=self.download_list.currentItem()
            if current is None or key!=(current.data(Qt.UserRole),self.loader.currentData()):return
            self.clear_loader_versions()
            for version in versions:
                self.loader_version.addItem(version, version)
            self._loader_versions_key=key
        self.run_task(dict(task='loaders', version=item.data(Qt.UserRole), loader=self.loader.currentData()), loaded, '查询兼容的加载器版本')

    def install_selected(self):
        item = self.download_list.currentItem()
        if not item:
            self.show_error('请先获取列表并选择一个版本')
            return
        loader_version = self.loader_version.currentData()
        if loader_version is None:
            loader_version = self.loader_version.currentText().strip()
        self.run_task(dict(task='install', root=str(self.cfg.root), version=item.data(Qt.UserRole), loader=self.loader.currentData(), loader_version=loader_version, java=self.cfg.data['java']), self.installed, f"Minecraft {item.data(Qt.UserRole)} 下载")

    def installed(self, result):
        self.cfg.data['selected'] = result['version']
        self.cfg.save()
        self.refresh_local()
        self.log('安装完成：' + result['version'])
        self.navigate(0)

    def repair(self):
        try:
            version = self.current_version(True)
            self.run_task(dict(task='install', root=str(self.cfg.root), version=version, loader='vanilla'), self.installed, '校验并补全文件')
        except ValueError as exc:
            self.show_error(exc)

    def version_options(self):
        try:
            version = self.current_version(True)
        except ValueError as exc:
            self.show_error(exc)
            return
        if not self.guard_idle():
            return
        dialog = FluentFormDialog(self, '独立设置 · ' + version, 570)
        dialog.yesButton.setText('保存')
        layout = dialog.viewLayout
        form = QFormLayout()
        opts = self.cfg.options(version)
        memory = QSpinBox()
        memory.setRange(512, 65536)
        memory.setSuffix(' MB')
        memory.setValue(opts['memory'])
        java, jvm = QLineEdit(opts['java']), QLineEdit(opts['jvm'])
        isolation = QCheckBox('隔离存档、模组与配置')
        isolation.setChecked(opts['isolated'])
        custom_dir = QLineEdit(opts.get('game_dir', ''))
        custom_dir.setPlaceholderText('留空则遵循隔离设置；整合包可用独立目录')
        for text, widget in [('最大内存', memory), ('Java 路径', java), ('JVM 参数', jvm), ('游戏目录覆盖', custom_dir), ('', isolation)]:
            form.addRow(text, widget)
        layout.addLayout(form)
        def reset():
            self.cfg.data['overrides'].pop(version, None)
            self.cfg.save()
            dialog.reject()
            self.select_version(self.cfg.data['selected'])
        layout.addWidget(button('重置', reset))
        if dialog.exec():
            target = custom_dir.text().strip()
            if target and not Path(target).is_absolute():
                self.show_error('游戏目录覆盖必须是绝对路径')
                return
            self.cfg.data['overrides'][version] = dict(memory=memory.value(), java=java.text().strip(), jvm=jvm.text().strip(), isolated=isolation.isChecked(), game_dir=target)
            self.cfg.save()
            self.select_version(self.cfg.data['selected'])

    def trash_version(self):
        if not self.guard_idle():
            return
        try:
            version = self.current_version(True)
            if QMessageBox.question(self, '删除版本', f'永久删除 {version} 的版本目录及其中的文件？') != QMessageBox.Yes:
                return
            from .version_actions import delete_instance
            delete_instance(self.cfg.root, version)
            self.refresh_local()
        except (ValueError, OSError) as exc:
            self.show_error(exc)

    def import_pack(self):
        if not self.guard_idle():
            return
        path, _ = QFileDialog.getOpenFileName(self, '导入 Modrinth 整合包', '', 'Modrinth Pack (*.mrpack)')
        if not path:
            return
        # Each pack gets a separate library root so packs sharing a loader ID do not collide.
        target = self.cfg.root / 'instances' / (Path(path).stem + '-' + str(int(time.time())))
        def completed(result):
            self.root_edit.setText(str(target))
            self.cfg.data['root'] = str(target)
            self.cfg.data['overrides'].setdefault(result['version'], {})['game_dir'] = result['game_dir']
            self.installed(result)
        self.run_task(dict(task='mrpack', path=path, root=str(target), game_dir=str(target / 'game'), java=self.cfg.data['java']), completed, '正在导入整合包，完成后切换到整合包目录')

    def backup(self):
        if not self.guard_idle():
            return
        try:
            version = self.current_version(True)
            path, _ = QFileDialog.getSaveFileName(self, '保存备份', version + '-backup.zip', 'ZIP (*.zip)')
            if path:
                self.run_task(dict(task='backup', target=path, game_dir=str(self.game_dir(version))), lambda r: self.info(f'已备份 {r["files"]} 个文件\n{r["path"]}'), '备份游戏内容')
        except ValueError as exc:
            self.show_error(exc)

    def restore(self):
        if not self.guard_idle():
            return
        try:
            version = self.current_version(True)
            path, _ = QFileDialog.getOpenFileName(self, '选择本启动器备份', '', 'ZIP (*.zip)')
            if path and QMessageBox.question(self, '恢复备份', f'恢复到 {version}，同名文件会被覆盖。\n建议先备份当前内容。是否继续？') == QMessageBox.Yes:
                self.run_task(dict(task='restore', path=path, game_dir=str(self.game_dir(version))), lambda _: self.info('备份恢复完成'), '恢复备份')
        except ValueError as exc:
            self.show_error(exc)

    def search_resources(self, step=0):
        if isinstance(step, bool):
            step = 0
        page = max(0, self.resource_page + step) if step else 0
        filters = dict(kind=self.resource_kind.currentData(), game=self.resource_game.text().strip(), loader=self.resource_loader.currentText(), query=self.resource_query.text().strip())
        def loaded(result):
            self.resource_page = page
            self.resource_list.clear()
            for hit in result['hits']:
                item = QListWidgetItem(f'{hit["title"]}   ·   ↓ {hit["downloads"]:,}\n{hit["description"][:150]}')
                item.setData(Qt.UserRole, {**hit, '_filters': filters})
                self.resource_list.addItem(item)
            self.task_status.setText(f'第 {page+1} 页 · 共 {result["total_hits"]} 个结果')
        self.run_task(dict(task='search', offset=page*30, **filters), loaded, '正在搜索 Modrinth')

    def open_resource(self):
        item = self.resource_list.currentItem()
        if item:
            hit = item.data(Qt.UserRole)
            QDesktopServices.openUrl(QUrl(f'https://modrinth.com/{hit["project_type"]}/{hit["slug"]}'))

    def install_resource(self):
        item = self.resource_list.currentItem()
        if not item:
            return
        try:
            version = self.current_version()
            hit = item.data(Qt.UserRole)
            filters = hit['_filters']
            info = resolve_version(self.cfg.root, version)
            if not filters['game'] or filters['game'] != info['base_version']:
                raise ValueError('搜索结果的 Minecraft 版本与当前启动版本不一致，请重新筛选搜索')
            if filters['kind'] == 'mod':
                actual = next((x for x in ['fabric', 'quilt', 'neoforge', 'forge'] if x in version.lower()), '')
                if not actual or actual != filters['loader']:
                    raise ValueError('加载器不一致；请先安装并选择兼容的加载器版本')
            if QMessageBox.question(self, '安装资源', f'安装 {hit["title"]} 及其必需依赖到 {version}？') != QMessageBox.Yes:
                return
            self.run_task(dict(task='resource', project=hit['project_id'], game_dir=str(self.game_dir(version)), **{k: filters[k] for k in ['game', 'loader', 'kind']}), lambda r: self.info(f'已安装 {len(r["files"])} 个文件'), '下载资源与必需依赖')
        except ValueError as exc:
            self.show_error(exc)

    def refresh_mods(self):
        self.mod_list.clear()
        try:
            folder = self.game_dir(self.current_version()) / 'mods'
            self.mods_hint.setText(str(folder))
            if folder.exists():
                for file in sorted(folder.iterdir()):
                    if file.name.endswith(('.jar', '.jar.disabled')):
                        item = QListWidgetItem(('○ 已禁用  ' if file.name.endswith('.disabled') else '● 已启用  ') + file.name)
                        item.setData(Qt.UserRole, str(file))
                        self.mod_list.addItem(item)
        except ValueError:
            self.mods_hint.setText('先在首页选择启动版本')

    def add_mod(self):
        if not self.guard_idle():
            return
        try:
            folder = self.game_dir(self.current_version()) / 'mods'
            paths, _ = QFileDialog.getOpenFileNames(self, '添加模组', '', 'Java 模组 (*.jar)')
            folder.mkdir(parents=True, exist_ok=True)
            for path in paths:
                target = safe_child(folder, Path(path).name)
                if target.exists():
                    raise ValueError('已有同名文件：' + target.name)
                shutil.copy2(path, target)
            self.refresh_mods()
        except (OSError, ValueError) as exc:
            self.show_error(exc)

    def toggle_mod(self):
        if not self.guard_idle():
            return
        item = self.mod_list.currentItem()
        if item:
            file = Path(item.data(Qt.UserRole))
            target = file.with_suffix('') if file.name.endswith('.disabled') else file.with_name(file.name + '.disabled')
            if target.exists():
                self.show_error('目标文件已存在')
                return
            try:
                file.rename(target)
                self.refresh_mods()
            except OSError as exc:
                self.show_error(exc)

    def refresh_accounts(self):
        self.account_list.clear()
        active = self.cfg.data['active']
        for account in self.cfg.data['accounts']:
            text = ('● 当前  ' if account['id'] == active else '○  ') + account['name']
            text += '    ·    ' + ('Microsoft 正版' if account['kind'] == 'microsoft' else '离线账户')
            item = QListWidgetItem(text)
            item.setData(Qt.UserRole, account['id'])
            self.account_list.addItem(item)
        account = next((a for a in self.cfg.data['accounts'] if a['id'] == active), None)
        self.home_account.setText(('◎  ' + account['name']) if account else '请先添加账户')

    def add_offline(self):
        name, ok = QInputDialog.getText(self, '添加离线账户', '玩家名称（3–16 位英文字母、数字或下划线）')
        if ok:
            try:
                account = offline_account(name.strip())
                if not any(a['id'] == account['id'] for a in self.cfg.data['accounts']):
                    self.cfg.data['accounts'].append(account)
                self.cfg.data['active'] = account['id']
                self.cfg.save()
                self.refresh_accounts()
            except ValueError as exc:
                self.show_error(exc)

    def activate_account(self):
        item = self.account_list.currentItem()
        if item:
            self.cfg.data['active'] = item.data(Qt.UserRole)
            self.cfg.save()
            self.refresh_accounts()

    def remove_account(self):
        item = self.account_list.currentItem()
        if item:
            account_id = item.data(Qt.UserRole)
            self.cfg.data['accounts'] = [a for a in self.cfg.data['accounts'] if a['id'] != account_id]
            if self.cfg.data['active'] == account_id:
                self.cfg.data['active'] = self.cfg.data['accounts'][0]['id'] if self.cfg.data['accounts'] else ''
            self.cfg.save()
            self.refresh_accounts()

    def start_login(self):
        if not self.cfg.data['client_id']:
            self.show_error('先在启动设置中填写并保存自己的 Microsoft Client ID 与重定向 URI')
            return
        url, state, verifier = mc.microsoft_account.get_secure_login_data(self.cfg.data['client_id'], self.cfg.data['redirect'])
        self.login_data = dict(state=state, verifier=verifier, client_id=self.cfg.data['client_id'], redirect=self.cfg.data['redirect'])
        QDesktopServices.openUrl(QUrl(url))
        self.info('完成浏览器授权后，复制最终跳转地址，再点击「② 粘贴回调并完成登录」。\n若 localhost 页面无法访问，仍可复制地址栏的完整地址。')

    def finish_login(self):
        if not self.login_data:
            self.show_error('请先点击「① 打开微软授权」')
            return
        url, ok = QInputDialog.getText(self, '完成微软授权', '粘贴最终跳转地址（包含 code 和 state）：')
        if ok and url:
            self.run_task(dict(task='login', url=url.strip(), **self.login_data), self.login_complete, '正在完成微软与 Xbox 授权')

    def store_microsoft(self, profile):
        account = dict(id=profile['id'], name=profile['name'], kind='microsoft', refresh=protect(profile['refresh_token']),
                       client_id=(self.login_data or self.cfg.data)['client_id'],
                       redirect=(self.login_data or self.cfg.data)['redirect'])
        self.secrets.extend([profile['refresh_token'], profile['access_token']])
        self.cfg.data['accounts'] = [a for a in self.cfg.data['accounts'] if a['id'] != account['id']]
        self.cfg.data['accounts'].append(account)
        self.cfg.data['active'] = account['id']
        self.cfg.save()
        self.refresh_accounts()

    def login_complete(self, profile):
        self.store_microsoft(profile)
        self.login_data = None
        self.info('登录成功：' + profile['name'])

    def launch(self):
        if not self.guard_idle():
            return
        try:
            version = self.current_version()
            account = next((a for a in self.cfg.data['accounts'] if a['id'] == self.cfg.data['active']), None)
            if not account:
                self.navigate(5)
                raise ValueError('请先添加或选择一个账户')
            options = self.cfg.options(version)
            payload = {k: options[k] for k in ['java', 'jvm', 'memory', 'width', 'height', 'client_id', 'redirect']}
            payload.update(task='launch', version=version, root=str(self.cfg.root), game_dir=str(self.game_dir(version)), account=account)
            if account['kind'] == 'microsoft':
                payload['client_id'] = account.get('client_id', payload['client_id'])
                payload['redirect'] = account.get('redirect', payload['redirect'])
                payload['refresh_token'] = protect(account['refresh'], decrypt=True)
                self.secrets.append(payload['refresh_token'])
            self.run_task(payload, self.start_game, '检查 Java 并准备启动')
        except (ValueError, OSError, RuntimeError) as exc:
            self.show_error(exc)

    def start_game(self, result):
        proc = QProcess(self)
        self.game = proc
        self.secrets.append(result['token'])
        proc.setWorkingDirectory(result['cwd'])
        proc.setProcessChannelMode(QProcess.MergedChannels)
        import codecs
        decoder = codecs.getincrementaldecoder('utf-8')(errors='replace')
        proc.readyReadStandardOutput.connect(lambda: self.log(decoder.decode(bytes(proc.readAllStandardOutput()))))
        def finished(code, status):
            self.log('游戏已退出，退出码：' + str(code))
            self.task_status.setText('游戏已退出' if code == 0 else '游戏异常退出 · 可在日志页查看诊断')
            self.game = None
            self.stop_game_button.setEnabled(False)
            self.launch_button.setEnabled(self.worker is None)
            proc.deleteLater()
        proc.finished.connect(finished)
        def error(kind):
            if kind == QProcess.FailedToStart:
                self.log('启动失败：' + proc.errorString())
                self.game = None
                self.stop_game_button.setEnabled(False)
                self.launch_button.setEnabled(True)
                self.show_error(proc.errorString())
        proc.errorOccurred.connect(error)
        self.stop_game_button.setEnabled(True)
        self.launch_button.setEnabled(False)
        self.task_status.setText('游戏运行中 · 日志持续记录')
        self.log('启动游戏；运行目录：' + result['cwd'])
        proc.start(result['command'][0], result['command'][1:])

    def stop_game(self):
        if self.game and QMessageBox.question(self, '停止游戏', '强制停止可能丢失尚未保存的进度。是否继续？') == QMessageBox.Yes:
            self.game.kill()

    def pick_root(self):
        path = QFileDialog.getExistingDirectory(self, '选择 .minecraft 游戏目录', self.root_edit.text())
        if path:
            self.root_edit.setText(path)

    def pick_java(self):
        path, _ = QFileDialog.getOpenFileName(self, '选择 Java 可执行文件', '', 'Java (java.exe javaw.exe);;所有文件 (*)')
        if path:
            self.java_edit.setText(path)

    def scan_java(self):
        def loaded(results):
            if not results:
                self.info('未扫描到 Java；可留空以在启动时下载适配运行时。')
                return
            choices = [f'Java {r["major"]}  ·  {r["path"]}' for r in results]
            item, ok = QInputDialog.getItem(self, '检测到 Java', '选择 Java', choices, 0, False)
            if ok:
                self.java_edit.setText(results[choices.index(item)]['path'])
        self.run_task({'task': 'java'}, loaded, '扫描本机 Java')

    def save_settings(self):
        if not self.guard_idle():
            return
        path = self.root_edit.text().strip()
        if not path or not Path(path).is_absolute():
            self.show_error('游戏目录必须是绝对路径')
            return
        self.cfg.data.update(root=path, java=self.java_edit.text().strip(), jvm=self.jvm_edit.text().strip(), memory=self.memory.value(), width=self.width_edit.value(), height=self.height_edit.value(), isolated=self.isolated.isChecked(), client_id=self.client_id.text().strip(), redirect=self.redirect.text().strip())
        self.cfg.save()
        self.refresh_local()
        self.info('设置已保存')

    def load_game_log(self):
        try:
            folder = self.game_dir(self.current_version())
            path, _ = QFileDialog.getOpenFileName(self, '选择游戏日志或崩溃报告', str(folder), '日志 (*.log *.txt);;所有文件 (*)')
            if path:
                with Path(path).open('rb') as f:
                    f.seek(max(0, Path(path).stat().st_size - 2 * 1024**2))
                    self.log(f.read().decode('utf-8', errors='replace'))
        except (ValueError, OSError) as exc:
            self.show_error(exc)

    def analyze_logs(self):
        self.info(diagnose(self.logs.toPlainText()))

    def export_logs(self):
        path, _ = QFileDialog.getSaveFileName(self, '导出日志', 'launcher-log.txt', 'Text (*.txt)')
        if path:
            Path(path).write_text(self.logs.toPlainText(), encoding='utf-8')

    def closeEvent(self, event):
        if self.worker:
            self.show_error('后台任务正在运行。请先点击底部「取消任务」，然后再关闭。')
            event.ignore()
            return
        if self.game:
            self.show_error('游戏正在运行，请先在游戏内保存并退出。')
            event.ignore()
            return
        event.accept()


def main():
    app = QApplication(sys.argv)
    app.setApplicationName('CraftDock')
    app.setOrganizationName('CraftDock')
    app.setFont(QFont('Microsoft YaHei UI', 10))
    from .extended import ExtendedLauncher
    window = ExtendedLauncher()
    window.show()
    sys.exit(app.exec())
