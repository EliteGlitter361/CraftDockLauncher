"""Independent Qt image backend for QFluentWidgets 1.11.3's optional blur.

Only the optional image_utils import is replaced. FluentWindow and every widget
remain the installed PySide6-Fluent-Widgets implementation. No scientific/image
Python packages are loaded. Three box passes approximate a Gaussian blur.
"""
from __future__ import annotations
import math
import sys
from importlib.machinery import ModuleSpec
from types import ModuleType
from PySide6.QtCore import Qt
from PySide6.QtGui import QImage, QPixmap


def _box_pass(data, width, height, radius, vertical=False):
    result = bytearray(len(data))
    length, lines = (height, width) if vertical else (width, height)
    step = width * 4 if vertical else 4
    divisor = 2 * radius + 1
    for line in range(lines):
        start = line * 4 if vertical else line * width * 4
        totals = [0, 0, 0, 0]
        for offset in range(-radius, radius + 1):
            index = start + min(length - 1, max(0, offset)) * step
            for channel in range(4):
                totals[channel] += data[index + channel]
        for position in range(length):
            index = start + position * step
            remove = start + max(0, position - radius) * step
            add = start + min(length - 1, position + radius + 1) * step
            for channel in range(4):
                result[index + channel] = (totals[channel] + divisor // 2) // divisor
                totals[channel] += data[add + channel] - data[remove + channel]
    return result


def gaussianBlur(image, blurRadius=18, brightFactor=1, blurPicSize=None):
    """Qt-compatible blur; dimensions/alpha retained, brightness applies to RGB."""
    if isinstance(image, QPixmap):
        image = image.toImage()
    elif isinstance(image, QImage):
        image = image.copy()
    else:
        image = QImage(str(image))
    if image.isNull():
        return QPixmap()
    radius, brightness = float(blurRadius), float(brightFactor)
    if not math.isfinite(radius) or not math.isfinite(brightness) or radius < 0 or brightness < 0:
        raise ValueError('Blur radius and brightness must be finite and nonnegative.')
    if blurPicSize is not None:
        w, h = int(blurPicSize[0]), int(blurPicSize[1])
        if w <= 0 or h <= 0:
            raise ValueError('Blur size must be positive.')
        if image.width() > w or image.height() > h:
            image = image.scaled(w, h, Qt.KeepAspectRatio, Qt.SmoothTransformation)
    output_size = image.size()
    # Bound CPU work for screen-sized acrylic images, then restore output size.
    if radius > 0 and max(image.width(), image.height()) > 384:
        previous_width = image.width()
        image = image.scaled(384, 384, Qt.KeepAspectRatio, Qt.SmoothTransformation)
        radius *= image.width() / previous_width
    image = image.convertToFormat(QImage.Format_RGBA8888_Premultiplied)
    width, height = image.width(), image.height()
    data = bytearray(image.constBits())
    if radius > 0:
        box_radius = min(128, max(1, round(radius)))
        for _ in range(3):
            data = _box_pass(data, width, height, box_radius)
            data = _box_pass(data, width, height, box_radius, vertical=True)
    if brightness != 1:
        for offset in range(0, len(data), 4):
            alpha = data[offset + 3]
            for channel in range(3):
                data[offset + channel] = round(min(alpha, data[offset + channel] * brightness))
    result = QImage(data, width, height, width * 4, QImage.Format_RGBA8888_Premultiplied).copy()
    if result.size() != output_size:
        result = result.scaled(output_size, Qt.IgnoreAspectRatio, Qt.SmoothTransformation)
    return QPixmap.fromImage(result)


def install_qt_image_backend():
    """Register the narrow optional-module adapter before importing Fluent UI."""
    name = 'qfluentwidgets.common.image_utils'
    existing = sys.modules.get(name)
    if existing is not None and getattr(existing, '_blockvoyager_qt_backend', False):
        return
    adapter = ModuleType(name, 'CraftDock independent Qt-only blur adapter.')
    adapter.__file__ = __file__
    adapter.__spec__ = ModuleSpec(name, loader=None)
    adapter.gaussianBlur = gaussianBlur
    adapter._blockvoyager_qt_backend = True
    sys.modules[name] = adapter
    acrylic = sys.modules.get('qfluentwidgets.components.widgets.acrylic_label')
    if acrylic is not None:
        acrylic.gaussianBlur = gaussianBlur
        acrylic.isAcrylicAvailable = True
