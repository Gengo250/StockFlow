"""Cadastro institucional da empresa emitente (US27/SCRUM-275).

O perfil é VERSIONADO, e isso é o coração da história: editar o cadastro não
reescreve documento já emitido. Cada gravação nasce uma versão imutável, e o
documento guarda a versão vigente no instante da emissão. Reemitir relê essa
versão; emitir de novo usa a atual.

A mesma separação que `sale_items` já faz com nome e preço do produto, agora
do lado do emitente — a diferença é que o emitente não cabe por cópia em cada
venda: o logotipo sozinho passa de 300 KB, e duplicá-lo por venda inflaria a
tabela de vendas sem necessidade. Por isso versão referenciada, não coluna
copiada.
"""

from dataclasses import dataclass

from stockflow.domain.sale_receipt import ReceiptCompany
from stockflow.domain.validators.br_document import (
    is_valid_br_document,
    normalize_br_document,
)
from stockflow.domain.validators.client import PHONE_PATTERN

NOME_OBRIGATORIO = "Informe o nome da empresa."
NOME_LONGO = "O nome da empresa deve ter no máximo 120 caracteres."
DOCUMENTO_OBRIGATORIO = "Informe o CPF/CNPJ da empresa."
DOCUMENTO_INVALIDO = (
    "CPF/CNPJ da empresa é inválido. Confira os dígitos verificadores."
)
ENDERECO_LONGO = "O endereço deve ter no máximo 200 caracteres."
TELEFONE_INVALIDO = (
    "Telefone da empresa é inválido. Use DDD mais o número, com 10 ou 11 "
    "dígitos."
)
LOGO_GRANDE = "A logomarca é grande demais. Escolha uma imagem menor."

NOME_MAXIMO = 120
ENDERECO_MAXIMO = 200
#: Mesmo teto da foto de produto (US28). O logotipo percorre o mesmo caminho
#: — JPEG normalizado em Base64 numa coluna de texto — e um segundo limite
#: deixaria passar aqui o que a outra tela recusa.
LOGO_MAXIMO = 350000


@dataclass(frozen=True)
class CompanyProfile:
    """Cadastro institucional em uma versão.

    `version_id` vazio significa "cadastro atual ainda sem versão gravada",
    que é como uma empresa anterior à US27 chega aqui. Não é erro: é o
    estado que a migração de dados legados descreve.
    """

    name: str
    document: str = ""
    address: str = ""
    phone: str = ""
    #: JPEG em Base64, como a foto de produto da US28.
    logo: str = ""
    company_id: str = ""
    version_id: str = ""

    def to_receipt_company(self, *, snapshot: bool = True) -> ReceiptCompany:
        return ReceiptCompany(
            name=self.name,
            document=self.document,
            address=self.address,
            phone=self.phone,
            logo=self.logo,
            snapshot=snapshot,
        )


def validar_perfil(profile: CompanyProfile) -> CompanyProfile:
    """Devolve o perfil normalizado ou levanta `ValueError` com a recusa.

    Normaliza antes de validar porque é a forma normalizada que vai ao
    banco: guardar o documento com pontuação faria duas empresas com o mesmo
    CNPJ escaparem da unicidade por causa de um ponto.
    """
    nome = (profile.name or "").strip()
    if not nome:
        raise ValueError(NOME_OBRIGATORIO)
    if len(nome) > NOME_MAXIMO:
        raise ValueError(NOME_LONGO)

    documento_cru = (profile.document or "").strip()
    if not documento_cru:
        raise ValueError(DOCUMENTO_OBRIGATORIO)
    documento = normalize_br_document(documento_cru)
    if not is_valid_br_document(documento):
        raise ValueError(DOCUMENTO_INVALIDO)

    endereco = " ".join((profile.address or "").split())
    if len(endereco) > ENDERECO_MAXIMO:
        raise ValueError(ENDERECO_LONGO)

    telefone_cru = (profile.phone or "").strip()
    telefone = normalize_br_document(telefone_cru)
    if telefone_cru and (
        not PHONE_PATTERN.fullmatch(telefone_cru) or len(telefone) not in (10, 11)
    ):
        raise ValueError(TELEFONE_INVALIDO)

    logo = (profile.logo or "").strip()
    if len(logo) > LOGO_MAXIMO:
        raise ValueError(LOGO_GRANDE)

    return CompanyProfile(
        name=nome,
        document=documento,
        address=endereco,
        phone=telefone_cru,
        logo=logo,
        company_id=profile.company_id,
        version_id=profile.version_id,
    )


def perfil_de_linha(linha, *, company_id: str = "") -> CompanyProfile:
    """Monta o perfil a partir de uma linha de `company` ou de versão.

    Aceita as duas origens porque elas carregam os mesmos campos com nomes
    diferentes: a tabela da empresa guarda o documento em `cnpj`, a versão em
    `document`. Converter nos dois lugares abriria espaço para divergirem.
    """
    linha = linha or {}
    return CompanyProfile(
        name=str(linha.get("name") or ""),
        document=str(linha.get("document") or linha.get("cnpj") or ""),
        address=str(linha.get("address") or ""),
        phone=str(linha.get("phone") or ""),
        logo=str(linha.get("logo") or ""),
        company_id=str(linha.get("company_id") or company_id or ""),
        # Só a chave explícita: numa linha de `company` o `id` é o da
        # EMPRESA, e aceitá-lo aqui faria o perfil atual se passar por
        # uma versão gravada que não existe.
        version_id=str(linha.get("version_id") or ""),
    )
