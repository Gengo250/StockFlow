"""Porta do cadastro da empresa emitente (US19, ampliada pela US27).

Porta NOVA e estreita em vez de um método a mais em `CompanyRepository`:
aquele contrato é satisfeito hoje pelo `SupabaseProductRepository`, e
acrescentar membro ao Protocol quebraria essa conformidade por fora do
escopo daquela história.

A US27 acrescentou leitura e gravação do cadastro institucional completo e,
principalmente, `profile_for_sale`: a reemissão de um documento antigo não
pode cair no cadastro de hoje.
"""

from typing import Protocol

from stockflow.domain.company_profile import CompanyProfile
from stockflow.domain.sale_receipt import ReceiptCompany


class CompanyProfileRepository(Protocol):
    def get_profile(self) -> ReceiptCompany:
        """Emitente ATUAL, para documento emitido agora.

        NÃO levanta quando o cadastro está indisponível: devolve uma empresa
        não identificada. O comprovante continua válido sem o cabeçalho, e
        perder o documento inteiro por causa de um bloco seria pior.
        """
        ...

    def profile_for_sale(self, sale_id) -> ReceiptCompany:
        """Emitente como ele estava quando a venda foi gravada.

        Cai no cadastro atual — marcado com `snapshot=False` — quando a
        venda é anterior ao versionamento. Inventar o cadastro da época
        seria pior que avisar que ele não foi registrado.
        """
        ...

    def load_profile(self) -> CompanyProfile:
        """Cadastro institucional completo, para a tela de administração."""
        ...

    def save_profile(self, profile: CompanyProfile) -> CompanyProfile:
        """Grava o cadastro e devolve a VERSÃO criada.

        Quem chama já passou pela checagem de papel no serviço; o adaptador
        remoto ainda assim grava por função `SECURITY DEFINER` que confere
        ADMIN de novo, porque guarda só na aplicação não defende o banco.
        """
        ...
