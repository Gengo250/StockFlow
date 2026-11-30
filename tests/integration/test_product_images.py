"""Foto opcional persiste na transação do produto, com autorização real."""
from uuid import uuid4
import pytest
from psycopg.types.json import Jsonb
import psycopg


def test_photo_create_replace_remove_and_reject_other_company(db_tx, create_company):
    data = dict(code=uuid4().hex[:12], name='Produto com foto', unit='UN',
                sale_price='10', cost='5', stock='0', category=None,
                minimum_stock=None, maximum_stock=None, image_data='aW1hZ2VtMQ==')
    product = db_tx.execute('SELECT fn_save_product(%s,NULL,%s)',
                           (create_company, Jsonb(data))).fetchone()[0]
    for value in ('aW1hZ2VtMQ==', 'aW1hZ2VtMg==', ''):
        data['image_data'] = value
        db_tx.execute('SELECT fn_save_product(%s,%s,%s)', (create_company, product, Jsonb(data)))
        assert db_tx.execute('SELECT image_data FROM products WHERE id=%s', (product,)).fetchone()[0] == value
    with pytest.raises(psycopg.errors.InsufficientPrivilege), db_tx.transaction():
        db_tx.execute('SELECT fn_save_product(%s,%s,%s)', (uuid4(), product, Jsonb(data)))


def test_seller_cannot_update_photo(db_tx, create_company, create_product):
    product = create_product(stock=0, minimum=None)
    db_tx.execute('RESET ROLE')
    auth, user = uuid4(), uuid4()
    db_tx.execute("INSERT INTO auth.users(id,email) VALUES (%s,'seller-photo@local.invalid')", (auth,))
    db_tx.execute("INSERT INTO user_accounts(id,name,pass_hash,auth_user_id) VALUES (%s,'seller-photo@local.invalid','$auth$local-disabled-credential',%s)", (user, auth))
    db_tx.execute("INSERT INTO company_users(company_id,user_account_id,role) VALUES (%s,%s,'SELLER')", (create_company, user))
    db_tx.execute("SELECT set_config('request.jwt.claim.sub',%s,true)", (str(auth),))
    db_tx.execute('SET LOCAL ROLE authenticated')
    data = dict(code='BLOCKED', image_data='aW1hZ2Vt')
    with pytest.raises(psycopg.errors.InsufficientPrivilege), db_tx.transaction():
        db_tx.execute('SELECT fn_save_product(%s,%s,%s)', (create_company, product, Jsonb(data)))
