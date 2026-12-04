"""Explicit, empty pack destinations; existing instances only resume via checkpoints."""
from pathlib import Path


def empty_pack_destination(path):
    target=Path(path).absolute()
    if target.is_symlink() or not target.is_dir():raise ValueError('请选择一个已创建的空文件夹')
    if any(target.iterdir()):raise ValueError('整合包安装目录必须是空文件夹，请新建或选择其他文件夹')
    return target.resolve()


def pick_pack_destination(parent, start):
    from .fluent_dialogs import FluentFileDialog
    return FluentFileDialog.getExistingDirectory(parent, '选择空文件夹安装整合包', str(start))


def pick_pack_archive(parent, start):
    from .fluent_dialogs import FluentFileDialog
    path, _ = FluentFileDialog.getOpenFileName(parent, '导入整合包', str(start), '整合包 (*.mrpack *.zip)')
    return path


def named_pack_destination(root, name):
    import re
    from .core import version_dir

    if (not name or len(name) > 100 or name.endswith((' ', '.'))
        or re.search(r'[<>:"/\\|?*\x00-\x1f]', name)
        or re.fullmatch(r'CON|PRN|AUX|NUL|COM[0-9¹²³]|LPT[0-9¹²³]', name.split('.')[0], re.I)):
        raise ValueError('请输入有效的版本文件夹名称')
    versions = Path(root).resolve() / 'versions'
    target = version_dir(root, name)
    if target != versions / name or target.exists():
        raise ValueError('该版本名称已存在，请换一个名称')
    return target
