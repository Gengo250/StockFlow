from dataclasses import replace

import pytest
from PySide6.QtGui import QImage

from stockflow.presentation.demo_products import DEMO_PRODUCTS
from stockflow.presentation.pages.products import ProductsPage
from stockflow.presentation.pages.product_details import ProductDetailsPage
from stockflow.presentation.pages.estoque import EstoquePage
from stockflow.presentation.widgets.product_form import ProductImageCard


@pytest.fixture
def photo(qapp, tmp_path):
    path = tmp_path / 'photo.png'
    image = QImage(80, 60, QImage.Format_RGB32)
    image.fill(0x336699)
    assert image.save(str(path))
    card = ProductImageCard()
    card.load_image(path)
    data = card.image_data
    card.close()
    return data


def test_photo_visible_in_catalog_details_stock_and_removed_after_reload(qapp, photo):
    original = next(iter(DEMO_PRODUCTS.values()))
    product = replace(original, image_data=photo)
    catalog = {product.code: product}
    pages = ProductsPage(catalog), ProductDetailsPage(), EstoquePage(catalog)
    products, details, stock = pages
    try:
        assert not products.cards[product.code].image_label.pixmap().isNull()
        details.load_product(product)
        assert not details.image_label.pixmap().isNull()
        assert not stock.table.item(0, 1).icon().isNull()
        catalog[product.code] = replace(product, image_data='')
        products.reload_products()
        stock.reload_products()
        details.load_product(catalog[product.code])
        assert products.cards[product.code].image_label.text() == 'Sem foto'
        assert details.image_label.text() == 'Sem foto'
        assert stock.table.item(0, 1).icon().isNull()
        details.load_product(product)
        details.load_product(None)
        assert details.image_label.pixmap().isNull()
    finally:
        for page in pages:
            page.close()


def test_unreadable_file_preserves_existing_photo(qapp, photo, tmp_path):
    card = ProductImageCard()
    card.set_image_data(photo)
    with pytest.raises(ValueError, match='ler'):
        card.load_image(tmp_path / 'missing.png')
    assert card.image_data == photo
    card.close()


def test_invalid_stored_image_displays_placeholder(qapp):
    product = replace(next(iter(DEMO_PRODUCTS.values())), image_data='invalid')
    page = ProductDetailsPage()
    page.load_product(product)
    assert page.image_label.text() == 'Sem foto'
    page.close()


def test_edit_photo_round_trip_and_removal_in_demo(qapp, photo, monkeypatch, tmp_path):
    from stockflow.presentation.windows.main_window import MainWindow
    from stockflow.presentation.demo_accounts import conta_admin
    monkeypatch.setenv('STOCKFLOW_BACKEND', 'demo')
    monkeypatch.setenv('XDG_CONFIG_HOME', str(tmp_path))
    window = MainWindow(conta_admin().session())
    try:
        code = 'PRD-009'
        for data in (photo, '', photo):
            window._show_edit_product(window.products[code])
            window.editar_produto_page.image_card.set_image_data(data)
            window._save_edited_product()
            assert window.last_save_error is None
            assert window.products[code].image_data == data
            window._show_edit_product(window.products[code])
            assert window.editar_produto_page.image_card.image_data == data
        window.editar_produto_page.name_input.setText('Nome atualizado')
        window._save_edited_product()
        assert window.products[code].image_data == photo
    finally:
        window.close()


def test_photo_controls_follow_product_write_permission(qapp):
    from stockflow.presentation.pages.novo_produto import NovoProdutoPage
    page = NovoProdutoPage(edit_mode=True)
    page.apply_permission(False)
    assert not page.image_card.choose_button.isEnabled()
    page.apply_permission(True)
    assert page.image_card.choose_button.isEnabled()
    page.close()
