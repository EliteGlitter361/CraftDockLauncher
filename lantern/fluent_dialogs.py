"""Fluent confirmation and form dialogs used by launcher pages."""
from pathlib import Path
import re

from PySide6.QtCore import QDir, QModelIndex
from PySide6.QtWidgets import QAbstractItemView, QFileSystemModel, QHBoxLayout
from PySide6.QtWidgets import QMessageBox as QtMessageBox
from .qt_image_backend import install_qt_image_backend

install_qt_image_backend()
from qfluentwidgets import BodyLabel, ComboBox, LineEdit, SubtitleLabel, MessageBox, MessageBoxBase, PushButton, TextEdit, TreeView


class FluentMessageBox:
    Yes = QtMessageBox.Yes
    No = QtMessageBox.No

    @staticmethod
    def question(parent, title, text, buttons=Yes | No, defaultButton=No):
        dialog = MessageBox(title, text, parent.window())
        dialog.yesButton.setText('确定')
        dialog.cancelButton.setText('取消')
        if defaultButton == QtMessageBox.No:
            dialog.cancelButton.setFocus()
        return QtMessageBox.Yes if dialog.exec() else QtMessageBox.No

    @staticmethod
    def information(parent, title, text):
        dialog = MessageBox(title, text, parent.window())
        dialog.yesButton.setText('确定')
        dialog.cancelButton.hide()
        return dialog.exec()

    warning = information


class FluentInputDialog:
    @staticmethod
    def _execute(parent, title, label, editor, read):
        dialog = MessageBoxBase(parent.window())
        dialog.viewLayout.addWidget(BodyLabel(title, dialog.widget))
        prompt = BodyLabel(label, dialog.widget)
        prompt.setWordWrap(True)
        dialog.viewLayout.addWidget(prompt)
        dialog.viewLayout.addWidget(editor)
        dialog.widget.setMinimumWidth(420)
        dialog.yesButton.setText('确定')
        dialog.cancelButton.setText('取消')
        editor.setFocus()
        accepted = bool(dialog.exec())
        return (read() if accepted else '', accepted)

    @classmethod
    def getText(cls, parent, title, label, *, text=''):
        field = LineEdit()
        field.setText(text)
        field.selectAll()
        return cls._execute(parent, title, label, field, field.text)

    @classmethod
    def getMultiLineText(cls, parent, title, label, text=''):
        field = TextEdit()
        field.setPlainText(text)
        return cls._execute(parent, title, label, field, field.toPlainText)

    @classmethod
    def getItem(cls, parent, title, label, items, current=0, editable=False):
        field = ComboBox()
        field.addItems(items)
        field.setCurrentIndex(current)
        return cls._execute(parent, title, label, field, field.currentText)


class FluentFormDialog(MessageBoxBase):
    def __init__(self, parent, title, width=460):
        super().__init__(parent.window())
        self.widget.setMinimumWidth(width)
        self.viewLayout.addWidget(SubtitleLabel(title, self.widget))
        self.yesButton.setText('确定')
        self.cancelButton.setText('取消')

    def use_close_button(self):
        self.yesButton.setText('关闭')
        self.cancelButton.hide()

class FluentFileDialog(FluentFormDialog):
    """File and folder picker with Fluent controls and a Qt filesystem model."""

    def __init__(self, parent, title, start, filters, mode):
        super().__init__(parent, title, 640)
        self.mode = mode
        self.paths = []
        self.location = LineEdit(self.widget)
        self.location.setAccessibleName('当前文件夹路径')
        self.location.returnPressed.connect(self.open_location)
        toolbar = QHBoxLayout()
        toolbar.addWidget(self.location, 1)
        up = PushButton('上一级', self.widget)
        up.clicked.connect(lambda: self.open_directory(self.directory.parent))
        toolbar.addWidget(up)
        if mode in {'folder', 'save'}:
            create = PushButton('新建文件夹', self.widget)
            create.clicked.connect(self.create_folder)
            toolbar.addWidget(create)
        self.viewLayout.addLayout(toolbar)

        self.model = QFileSystemModel(self)
        entries = QDir.AllDirs | QDir.NoDotAndDotDot | QDir.Drives
        self.model.setFilter(entries if mode == 'folder' else entries | QDir.Files)
        self.model.setNameFilterDisables(False)
        self.files = TreeView(self.widget)
        self.files.setModel(self.model)
        self.files.setRootIsDecorated(False)
        self.files.setItemsExpandable(False)
        self.files.setMinimumHeight(250)
        for column in (1, 2, 3):
            self.files.hideColumn(column)
        self.files.setSelectionMode(
            QAbstractItemView.ExtendedSelection if mode == 'multiple' else QAbstractItemView.SingleSelection
        )
        self.files.clicked.connect(self.select_entry)
        self.files.doubleClicked.connect(self.open_entry)
        self.viewLayout.addWidget(self.files)

        self.filename = LineEdit(self.widget)
        self.filename.setPlaceholderText('文件名')
        self.filename.setAccessibleName('文件名')
        self.filename.setVisible(mode in {'open', 'save'})
        self.viewLayout.addWidget(self.filename)
        self.filters = ComboBox(self.widget)
        self.filters.addItems(filters.split(';;') if filters else ['所有文件 (*)'])
        self.filters.currentIndexChanged.connect(self.apply_filter)
        self.filters.setVisible(mode != 'folder')
        self.viewLayout.addWidget(self.filters)
        self.apply_filter()
        self.error = BodyLabel('', self.widget)
        self.error.setWordWrap(True)
        self.viewLayout.addWidget(self.error)
        self.yesButton.setText({'folder': '选择此文件夹', 'save': '保存'}.get(mode, '打开'))

        initial = Path(start).expanduser() if start else Path.cwd()
        if mode == 'save' and not initial.is_dir():
            self.filename.setText(initial.name)
            initial = initial.parent
        elif initial.is_file():
            self.filename.setText(initial.name)
            initial = initial.parent
        self.open_directory(initial if initial.is_dir() else Path.home())

    def apply_filter(self, *_):
        match = re.search(r'\(([^()]*)\)\s*$', self.filters.currentText())
        self.model.setNameFilters(match[1].split() if match else ['*'])

    def open_directory(self, path):
        self.directory = path.resolve()
        self.location.setText(str(self.directory))
        index = self.model.setRootPath(str(self.directory))
        self.files.setRootIndex(index)
        self.files.clearSelection()
        self.files.setCurrentIndex(QModelIndex())
        self.error.clear()

    def open_location(self):
        path = Path(self.location.text().strip()).expanduser()
        if path.is_dir():
            self.open_directory(path)
        else:
            self.error.setText('文件夹不存在。')

    def create_folder(self):
        name, accepted = FluentInputDialog.getText(self, '新建文件夹', '文件夹名称')
        if not accepted:
            return
        try:
            name = name.strip()
            if not name or name in {'.', '..'} or any(ch in name for ch in '/\\:'):
                raise ValueError('请输入单个文件夹名称。')
            new_folder = self.directory / name
            new_folder.mkdir()
            self.open_directory(new_folder)
        except (OSError, ValueError) as exc:
            self.error.setText(str(exc))

    def select_entry(self, index):
        if self.mode in {'open', 'save'} and not self.model.isDir(index):
            self.filename.setText(self.model.fileName(index))

    def open_entry(self, index):
        path = Path(self.model.filePath(index))
        if path.is_dir():
            self.open_directory(path)
        elif self.mode != 'folder':
            self.select_entry(index)
            self.yesButton.click()

    def validate(self):
        if self.mode == 'folder':
            current = self.files.currentIndex()
            path = Path(self.model.filePath(current)) if current.isValid() else Path(self.location.text())
            if path.is_dir():
                self.paths = [str(path.resolve())]
                return True
        elif self.mode == 'multiple':
            paths = [Path(self.model.filePath(index)) for index in self.files.selectedIndexes() if index.column() == 0]
            self.paths = [str(path) for path in paths if path.is_file()]
            if self.paths:
                return True
        elif self.filename.text().strip():
            path = self.directory / self.filename.text().strip()
            if self.mode == 'save':
                patterns = self.model.nameFilters()
                if not path.suffix and patterns and patterns[0].startswith('*.') and '*' not in patterns[0][2:]:
                    path = path.with_suffix(patterns[0][1:])
                if path.parent.is_dir() and not path.is_dir():
                    if path.exists() and FluentMessageBox.question(self, '覆盖文件', f'覆盖 {path.name}？') != FluentMessageBox.Yes:
                        return False
                    self.paths = [str(path.resolve())]
                    return True
            elif path.is_file():
                self.paths = [str(path.resolve())]
                return True
        self.error.setText('请选择有效的文件或文件夹。')
        return False

    @classmethod
    def _choose(cls, parent, title, start, filters, mode):
        dialog = cls(parent, title, start, filters, mode)
        accepted = dialog.exec()
        return (dialog.paths, dialog.filters.currentText()) if accepted else ([], '')

    @classmethod
    def getExistingDirectory(cls, parent, title, start=''):
        paths, _ = cls._choose(parent, title, start, '', 'folder')
        return paths[0] if paths else ''

    @classmethod
    def getOpenFileNames(cls, parent, title, start='', filters=''):
        return cls._choose(parent, title, start, filters, 'multiple')

    @classmethod
    def getOpenFileName(cls, parent, title, start='', filters=''):
        paths, selected = cls._choose(parent, title, start, filters, 'open')
        return (paths[0] if paths else '', selected)

    @classmethod
    def getSaveFileName(cls, parent, title, start='', filters=''):
        paths, selected = cls._choose(parent, title, start, filters, 'save')
        return (paths[0] if paths else '', selected)
