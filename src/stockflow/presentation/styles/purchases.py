"""Compras usa os mesmos componentes visuais dos cadastros do projeto."""
from . import design_system as ds


PURCHASES_QSS = (
    ds.page_qss("purchasesPage")
    + ds.field_qss()
    + ds.TABLE_QSS
    + ds.surface_qss("QFrame#purchaseFormCard, QFrame#purchasesTableCard")
    + ds.button_qss("QPushButton#primaryButton", primary=True)
    + ds.button_qss("QPushButton#secondaryButton")
    + ds.button_qss("QPushButton#purchaseActionButton")
    + ds.qss("""
        QLabel#purchaseFieldLabel { color: $TEXT; font-size: 13px; font-weight: 500; }
        QLabel#purchaseSectionTitle { color: $TEXT; font-size: 16px; font-weight: 600; }
        QTableWidget#purchaseItemsTable { border: 1px solid $BORDER; border-radius: 8px; }
        QPushButton#purchaseActionButton { padding: 0 12px; }
    """)
)
