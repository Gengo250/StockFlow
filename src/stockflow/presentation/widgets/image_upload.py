"""Normalização da imagem escolhida em disco, compartilhada pelas telas.

Nasceu dentro de `ProductImageCard` (US28) e saiu de lá quando a US27 passou a
precisar do MESMO tratamento para a logomarca da empresa: ler com limite de
arquivo e de megapixels, reduzir, converter para JPEG e devolver Base64. Duas
cópias divergiriam no primeiro ajuste de limite — e o limite é justamente o
que defende a aplicação de uma imagem grande demais para a coluna.
"""

import base64
from pathlib import Path

from PySide6.QtCore import QBuffer, QIODevice, Qt
from PySide6.QtGui import QImage, QImageReader

ARQUIVO_MAXIMO = 10 * 1024 * 1024
MEGAPIXELS_MAXIMO = 40_000_000
LADO_MAXIMO = 512
QUALIDADE = 80
#: Teto do texto Base64 gravado na coluna, o mesmo que `product_image` aceita
#: ao ler de volta.
BASE64_MAXIMO = 350000

FILTRO_DE_ARQUIVOS = "Imagens (*.png *.jpg *.jpeg *.webp)"

ILEGIVEL = "Não foi possível ler esta imagem."
GRANDE = "Selecione uma imagem de até 10 MB."
MEGAPIXELS = "Imagem excede o limite de 40 megapixels."
FALHA_AO_CONVERTER = "Não foi possível preparar a imagem."
GRANDE_DEPOIS = "Imagem muito grande após a conversão."


def normalizar_imagem(path) -> str:
    """Caminho em disco -> JPEG em Base64. Levanta `ValueError` ao recusar.

    A recusa é sempre de domínio (`ValueError`) e com texto já pronto para a
    tela: o usuário escolheu um arquivo, e o que ele precisa saber é por que
    aquele arquivo não serve.
    """
    try:
        tamanho = Path(path).stat().st_size
    except OSError as erro:
        raise ValueError(ILEGIVEL) from erro
    if tamanho > ARQUIVO_MAXIMO:
        raise ValueError(GRANDE)

    reader = QImageReader(str(path))
    reader.setAutoTransform(True)
    size = reader.size()
    if size.width() * size.height() > MEGAPIXELS_MAXIMO:
        raise ValueError(MEGAPIXELS)
    imagem = reader.read()
    if imagem.isNull():
        raise ValueError(ILEGIVEL)
    return codificar_imagem(imagem)


def codificar_imagem(imagem: QImage) -> str:
    """Reduz e serializa em JPEG Base64, com o mesmo teto da coluna."""
    imagem = imagem.scaled(
        LADO_MAXIMO, LADO_MAXIMO, Qt.KeepAspectRatio, Qt.SmoothTransformation
    )
    buffer = QBuffer()
    buffer.open(QIODevice.WriteOnly)
    if not imagem.save(buffer, "JPEG", QUALIDADE):
        raise ValueError(FALHA_AO_CONVERTER)
    codificado = base64.b64encode(bytes(buffer.data())).decode("ascii")
    if len(codificado) > BASE64_MAXIMO:
        raise ValueError(GRANDE_DEPOIS)
    return codificado
