"""Cadastro institucional versionado, contra PostgreSQL real (US27).

A suíte de unidade prova a regra na aplicação; esta prova que o BANCO a
sustenta sozinho — o carimbo, a imutabilidade da versão e a recusa de quem
não é ADMIN acontecem em SQL, não só em Python.
"""
from uuid import uuid4

import psycopg
import pytest

CNPJ = "11222333000181"
OUTRO_CNPJ = "04252011000110"


def _entrar_como(db_tx, company, role, email):
    """Troca a identidade da conexão por um usuário com o papel pedido."""
    auth, user = uuid4(), uuid4()
    db_tx.execute("RESET ROLE")
    db_tx.execute("INSERT INTO auth.users(id,email) VALUES (%s,%s)", (auth, email))
    db_tx.execute(
        "INSERT INTO user_accounts(id,name,pass_hash,auth_user_id)"
        " VALUES (%s,%s,'$auth$local-disabled-credential',%s)",
        (user, email, auth),
    )
    db_tx.execute(
        "INSERT INTO company_users(company_id,user_account_id,role) VALUES (%s,%s,%s)",
        (company, user, role),
    )
    db_tx.execute("SELECT set_config('request.jwt.claim.sub',%s,true)", (str(auth),))
    db_tx.execute("SET LOCAL ROLE authenticated")
    return user


def _gravar(db_tx, company, nome, documento=CNPJ, endereco="", telefone="", logo=None):
    return db_tx.execute(
        "SELECT fn_update_company_profile(%s,%s,%s,%s,%s,%s)",
        (company, nome, documento, endereco, telefone, logo),
    ).fetchone()[0]


@pytest.fixture
def caixa_aberto(db_tx, create_company):
    """Pré-condição de qualquer venda desde a US23."""
    db_tx.execute("SELECT public.fn_start_my_register(%s, 0)", (create_company,))


def _venda(db_tx, company):
    """Venda mínima, inserida direto para isolar o gatilho do carimbo.

    O caminho completo (`fn_register_sale_with_discounts`) exige produto,
    cliente e itens; o que está sob teste aqui é o gatilho de `sales`, e ele
    é o mesmo nos três caminhos de gravação de venda deste schema — foi por
    isso que o carimbo virou gatilho em vez de linha dentro de uma função.
    """
    db_tx.execute("RESET ROLE")
    sale = db_tx.execute(
        "INSERT INTO sales(company_id,client_name,total,created_by)"
        " VALUES (%s,'Cliente',10,public.fn_current_user_id()) RETURNING id",
        (company,),
    ).fetchone()[0]
    return sale


# ------------------------------------------------------------- gravação

def test_admin_grava_o_cadastro_e_cria_uma_versao(db_tx, create_company):
    resultado = _gravar(
        db_tx, create_company, "Empresa A LTDA", CNPJ, "Rua A, 1", "(11) 4002-8922"
    )
    assert resultado["name"] == "Empresa A LTDA"
    assert resultado["document"] == CNPJ

    db_tx.execute("RESET ROLE")
    linha = db_tx.execute(
        "SELECT name,cnpj,address,phone FROM company WHERE id=%s", (create_company,)
    ).fetchone()
    assert linha == ("Empresa A LTDA", CNPJ, "Rua A, 1", "(11) 4002-8922")
    assert db_tx.execute(
        "SELECT count(*) FROM company_profile_versions WHERE company_id=%s",
        (create_company,),
    ).fetchone()[0] >= 1


def test_documento_com_mascara_e_normalizado_no_banco(db_tx, create_company):
    resultado = _gravar(db_tx, create_company, "Empresa", "11.222.333/0001-81")
    assert resultado["document"] == CNPJ


@pytest.mark.parametrize("documento", ["11222333000182", "123", "00000000000"])
def test_documento_invalido_e_recusado_pelo_banco(db_tx, create_company, documento):
    with pytest.raises(psycopg.errors.CheckViolation), db_tx.transaction():
        _gravar(db_tx, create_company, "Empresa", documento)


def test_nome_vazio_e_recusado_pelo_banco(db_tx, create_company):
    with pytest.raises(psycopg.errors.CheckViolation), db_tx.transaction():
        _gravar(db_tx, create_company, "   ")


def test_telefone_invalido_e_recusado_pelo_banco(db_tx, create_company):
    with pytest.raises(psycopg.errors.CheckViolation), db_tx.transaction():
        _gravar(db_tx, create_company, "Empresa", CNPJ, "", "12")


# ------------------------------------------------------------ permissão

@pytest.mark.parametrize("papel", ["SELLER", "STOCK"])
def test_apenas_admin_altera_o_cadastro(db_tx, create_company, papel):
    _entrar_como(db_tx, create_company, papel, f"{papel.lower()}@local.invalid")
    with pytest.raises(psycopg.errors.InsufficientPrivilege), db_tx.transaction():
        _gravar(db_tx, create_company, "Empresa Invasora")


def test_admin_de_uma_empresa_nao_altera_outra(db_tx, create_company):
    db_tx.execute("RESET ROLE")
    outra = db_tx.execute(
        "INSERT INTO company(id,name) VALUES (%s,'Outra empresa') RETURNING id",
        (uuid4(),),
    ).fetchone()[0]
    _entrar_como(db_tx, create_company, "ADMIN", "admin2@local.invalid")
    with pytest.raises(psycopg.errors.InsufficientPrivilege), db_tx.transaction():
        _gravar(db_tx, outra, "Sequestro")


def test_uma_empresa_nao_le_as_versoes_da_outra(db_tx, create_company):
    _gravar(db_tx, create_company, "Empresa A LTDA")
    db_tx.execute("RESET ROLE")
    outra = db_tx.execute(
        "INSERT INTO company(id,name) VALUES (%s,'Outra') RETURNING id", (uuid4(),)
    ).fetchone()[0]
    _entrar_como(db_tx, outra, "ADMIN", "admin-outra@local.invalid")
    visiveis = db_tx.execute(
        "SELECT count(*) FROM company_profile_versions WHERE company_id=%s",
        (create_company,),
    ).fetchone()[0]
    assert visiveis == 0


# --------------------------------------------------------- imutabilidade

def test_versao_gravada_nao_aceita_update(db_tx, create_company):
    _gravar(db_tx, create_company, "Empresa A LTDA")
    db_tx.execute("RESET ROLE")
    with pytest.raises(psycopg.errors.CheckViolation), db_tx.transaction():
        db_tx.execute(
            "UPDATE company_profile_versions SET name='Reescrita' WHERE company_id=%s",
            (create_company,),
        )


def test_versao_gravada_nao_aceita_delete(db_tx, create_company):
    _gravar(db_tx, create_company, "Empresa A LTDA")
    db_tx.execute("RESET ROLE")
    with pytest.raises(psycopg.errors.CheckViolation), db_tx.transaction():
        db_tx.execute(
            "DELETE FROM company_profile_versions WHERE company_id=%s",
            (create_company,),
        )


def test_aplicacao_nao_tem_privilegio_de_escrita_na_tabela_de_versoes(
    db_tx, create_company
):
    """Histórico que o aplicativo pode escrever não é histórico.

    A única porta é `fn_update_company_profile`, que é SECURITY DEFINER.
    """
    for comando in ("INSERT", "UPDATE", "DELETE"):
        concedido = db_tx.execute(
            "SELECT has_table_privilege('authenticated',"
            "'public.company_profile_versions',%s)",
            (comando,),
        ).fetchone()[0]
        assert not concedido, comando


# ------------------------------------------- preservação histórica no banco

def test_venda_nasce_carimbada_com_a_versao_vigente(db_tx, create_company, caixa_aberto):
    primeira = _gravar(db_tx, create_company, "Empresa A LTDA", CNPJ, "Rua A, 1")
    sale = _venda(db_tx, create_company)
    carimbo = db_tx.execute(
        "SELECT company_profile_version_id FROM sales WHERE id=%s", (sale,)
    ).fetchone()[0]
    assert str(carimbo) == primeira["version_id"]


def test_editar_o_cadastro_nao_muda_o_emitente_da_venda_ja_gravada(
    db_tx, create_company, caixa_aberto
):
    _gravar(db_tx, create_company, "Empresa A LTDA", CNPJ, "Rua A, 1", "(11) 4002-8922")
    sale = _venda(db_tx, create_company)

    _entrar_como(db_tx, create_company, "ADMIN", "admin-edita@local.invalid")
    _gravar(db_tx, create_company, "Empresa B S/A", OUTRO_CNPJ, "Rua B, 2")

    emitente = db_tx.execute(
        "SELECT fn_get_sale_company_profile(%s)", (sale,)
    ).fetchone()[0]
    assert emitente["name"] == "Empresa A LTDA"
    assert emitente["document"] == CNPJ
    assert emitente["address"] == "Rua A, 1"


def test_venda_nova_depois_da_edicao_sai_com_o_cadastro_novo(db_tx, create_company, caixa_aberto):
    _gravar(db_tx, create_company, "Empresa A LTDA", CNPJ)
    antiga = _venda(db_tx, create_company)
    _entrar_como(db_tx, create_company, "ADMIN", "admin-nova@local.invalid")
    _gravar(db_tx, create_company, "Empresa B S/A", OUTRO_CNPJ)
    # Caixa é POR OPERADOR (US23): o aberto pela fixture pertence ao primeiro
    # usuário, e quem acabou de entrar precisa do seu.
    db_tx.execute("SELECT public.fn_start_my_register(%s, 0)", (create_company,))
    nova = _venda(db_tx, create_company)

    db_tx.execute("RESET ROLE")
    _entrar_como(db_tx, create_company, "ADMIN", "admin-le@local.invalid")
    assert db_tx.execute(
        "SELECT fn_get_sale_company_profile(%s)", (antiga,)
    ).fetchone()[0]["name"] == "Empresa A LTDA"
    assert db_tx.execute(
        "SELECT fn_get_sale_company_profile(%s)", (nova,)
    ).fetchone()[0]["name"] == "Empresa B S/A"


def test_primeira_edicao_de_empresa_legada_preserva_o_cadastro_anterior(
    db_tx, create_company, caixa_aberto
):
    """Empresa criada antes da US27 não tem versão nenhuma.

    A venda feita antes da primeira edição tem que continuar apontando para
    o cadastro de então — por isso a função versiona o estado ANTIGO antes de
    sobrescrever `company`.
    """
    db_tx.execute("RESET ROLE")
    db_tx.execute(
        "UPDATE company SET name='Razão Original ME', cnpj=%s WHERE id=%s",
        (CNPJ, create_company),
    )
    sale = _venda(db_tx, create_company)

    _entrar_como(db_tx, create_company, "ADMIN", "admin-legado@local.invalid")
    _gravar(db_tx, create_company, "Razão Nova LTDA", OUTRO_CNPJ)

    emitente = db_tx.execute(
        "SELECT fn_get_sale_company_profile(%s)", (sale,)
    ).fetchone()[0]
    assert emitente["name"] == "Razão Original ME"


def test_venda_sem_carimbo_devolve_nulo_em_vez_de_inventar(db_tx, create_company, caixa_aberto):
    _gravar(db_tx, create_company, "Empresa A LTDA")
    sale = _venda(db_tx, create_company)
    db_tx.execute("RESET ROLE")
    db_tx.execute(
        "UPDATE sales SET company_profile_version_id=NULL WHERE id=%s", (sale,)
    )
    _entrar_como(db_tx, create_company, "ADMIN", "admin-nulo@local.invalid")
    assert db_tx.execute(
        "SELECT fn_get_sale_company_profile(%s)", (sale,)
    ).fetchone()[0] is None


def test_emitente_de_venda_de_outra_empresa_nao_vaza(db_tx, create_company, caixa_aberto):
    _gravar(db_tx, create_company, "Empresa A LTDA")
    sale = _venda(db_tx, create_company)
    db_tx.execute("RESET ROLE")
    outra = db_tx.execute(
        "INSERT INTO company(id,name) VALUES (%s,'Outra') RETURNING id", (uuid4(),)
    ).fetchone()[0]
    _entrar_como(db_tx, outra, "ADMIN", "admin-vaza@local.invalid")
    assert db_tx.execute(
        "SELECT fn_get_sale_company_profile(%s)", (sale,)
    ).fetchone()[0] is None


def test_versao_apontada_por_venda_nao_pode_ser_apagada(db_tx, create_company, caixa_aberto):
    _gravar(db_tx, create_company, "Empresa A LTDA")
    _venda(db_tx, create_company)
    db_tx.execute("RESET ROLE")
    # O gatilho de imutabilidade recusa primeiro; a FK RESTRICT é a segunda
    # linha de defesa, para quem chegue por um caminho que desabilite o
    # gatilho. As duas precisam existir.
    restrita = db_tx.execute(
        "SELECT confdeltype FROM pg_constraint"
        " WHERE conname='fk_sales_company_profile_version'"
    ).fetchone()
    assert restrita is not None and restrita[0] == "r"


def test_logomarca_vazia_vira_nulo_e_nao_string_em_branco(db_tx, create_company):
    resultado = _gravar(db_tx, create_company, "Empresa", CNPJ, "", "", "   ")
    assert resultado["logo"] is None
    db_tx.execute("RESET ROLE")
    assert db_tx.execute(
        "SELECT logo FROM company WHERE id=%s", (create_company,)
    ).fetchone()[0] is None
