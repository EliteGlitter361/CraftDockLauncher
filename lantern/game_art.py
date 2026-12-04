"""Small bundled game illustrations downloaded from Minecraft Wiki."""
from pathlib import Path
from PySide6.QtGui import QIcon
from PySide6.QtCore import QSize
from .qt_image_backend import install_qt_image_backend
install_qt_image_backend()
from qfluentwidgets import ImageLabel

ROOT=Path(__file__).resolve().parent/'data'/'wiki'

BRAND_DIR = ROOT.parent

def launcher_icon():
    return QIcon(str(BRAND_DIR / 'app.ico'))

def game_icon(name):return QIcon(str(ROOT/(name+'.png')))

def game_art(name,size=38):
    image=ImageLabel();image.setImage(str(ROOT/(name+'.png')));image.setScaledSize(QSize(size,size))
    image.setToolTip('Minecraft 游戏素材 · Mojang / Microsoft；来源 Minecraft Wiki（data/wiki/SOURCES.json）')
    return image
