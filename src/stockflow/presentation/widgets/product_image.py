"""Leitura limitada da foto principal compartilhada pelas consultas."""
import base64
from functools import lru_cache

from PySide6.QtCore import QByteArray, QBuffer, QIODevice, Qt
from PySide6.QtGui import QImage, QImageReader, QPixmap
from PySide6.QtWidgets import QLabel


@lru_cache(maxsize=128)
def product_image(data: str) -> QImage:
    if not isinstance(data, str) or not data or len(data) > 350000:
        return QImage()
    try:
        raw = base64.b64decode(data, validate=True)
    except (ValueError, TypeError):
        return QImage()
    buffer = QBuffer()
    buffer.setData(QByteArray(raw))
    buffer.open(QIODevice.ReadOnly)
    reader = QImageReader(buffer)
    size = reader.size()
    if not size.isValid() or size.width() * size.height() > 40_000_000:
        return QImage()
    reader.setAutoTransform(True)
    image = reader.read()
    return image.scaled(512, 512, Qt.KeepAspectRatio, Qt.SmoothTransformation) if not image.isNull() else image


class ProductImageLabel(QLabel):
    def __init__(self, width=160, height=120, parent=None):
        super().__init__(parent)
        self.setFixedSize(width, height)
        self.setAlignment(Qt.AlignCenter)
        self.setStyleSheet('background: #F1F5F9; color: #64748B; border-radius: 8px;')
        self.set_image_data('')

    def set_image_data(self, data, name='produto'):
        self.clear()
        self.setAccessibleName(f'Foto de {name}' if data else f'{name}: sem foto')
        image = product_image(data or '')
        if image.isNull():
            self.setText('Sem foto')
        else:
            self.setPixmap(QPixmap.fromImage(image).scaled(self.size(), Qt.KeepAspectRatio, Qt.SmoothTransformation))
