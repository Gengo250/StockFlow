"""Casos de uso de administração da empresa.

Reúne o teto de estoque (H31) e o cadastro institucional (US27/SCRUM-275).
Serviço único de propósito: os dois são governança da MESMA empresa e
passam pela MESMA alçada (`ensure_can_manage_companies`). Um segundo
serviço só para o cadastro abriria uma segunda porta para a mesma regra.
"""

from stockflow.application.ports.company_profile_repository import (
    CompanyProfileRepository,
)
from stockflow.application.ports.company_repository import CompanyRepository
from stockflow.domain.company_profile import CompanyProfile, validar_perfil
from stockflow.domain.permissions import ensure_can_manage_companies

SEM_CADASTRO = (
    "O cadastro da empresa não está disponível nesta configuração."
)


class CompanyService:
    """Serviço de aplicação para governança e configurações da empresa."""

    def __init__(
        self,
        repository: CompanyRepository | None = None,
        profiles: CompanyProfileRepository | None = None,
    ):
        self._repo = repository
        self._profiles = profiles

    def set_max_stock_limit(
        self, session, new_limit: int, company_id: str | None = None
    ) -> int:
        """Altera o teto global de estoque da empresa (H31).

        Apenas ADMIN pode chamar. O limite não pode ser negativo nem inferior
        ao estoque máximo já configurado para qualquer produto da empresa.

        Args:
            session: Sessão do usuário logado (exige role ADMIN).
            new_limit: Novo teto operacional (inteiro >= 0).
            company_id: Opcional. Se omitido, usa o da própria sessão.

        Returns:
            O limite efetivamente gravado.

        Raises:
            PermissionDeniedError: Se o usuário não for ADMIN.
            ValueError: Se o valor for negativo ou inválido.
        """
        # Segurança: Apenas administradores podem gerenciar configurações da empresa
        ensure_can_manage_companies(session, action="alterar teto de estoque da empresa")

        #Resolução da empresa alvo
        target_company = company_id or getattr(session, "company_id", None)
        if not target_company:
            raise ValueError("Identificador da empresa não informado ou ausente na sessão.")

        if new_limit is None or not isinstance(new_limit, int) or new_limit < 0:
            raise ValueError(
                f"O teto de estoque deve ser um número inteiro maior ou igual a zero (recebido: {new_limit})."
            )

        # 4. Delegação à persistência (RPC fn_set_company_max_stock_limit)
        self._repo.set_company_max_stock_limit(str(target_company), new_limit)
        return new_limit

    def get_max_stock_limit(self, session, company_id: str | None = None) -> int:
        """Consulta o teto global de estoque atual da empresa.
        """
        target_company = company_id or getattr(session, "company_id", None)
        if not target_company:
            raise ValueError("Identificador da empresa não informado ou ausente na sessão.")

        return self._repo.get_company_max_stock_limit(str(target_company))

    # ------------------------------------------- cadastro institucional (US27)

    def load_profile(self, session) -> CompanyProfile:
        """Cadastro atual da empresa da SESSÃO.

        Leitura também é escopada: quem administra uma empresa não lê o
        cadastro de outra. O identificador nunca vem da tela — o adaptador
        já nasce amarrado à empresa da sessão, e a RLS confere de novo.
        """
        ensure_can_manage_companies(
            session, action="consultar o cadastro da empresa"
        )
        return self._exigir_cadastro().load_profile()

    def save_profile(self, session, profile: CompanyProfile) -> CompanyProfile:
        """Valida, grava e devolve a VERSÃO criada.

        A validação acontece aqui, antes do repositório, para que demo e
        banco recusem o mesmo dado com a mesma mensagem. O banco valida de
        novo dentro da função `SECURITY DEFINER`: a aplicação é a primeira
        barreira, não a única.
        """
        ensure_can_manage_companies(
            session, action="alterar o cadastro da empresa"
        )
        validado = validar_perfil(profile)
        return self._exigir_cadastro().save_profile(validado)

    def _exigir_cadastro(self) -> CompanyProfileRepository:
        if self._profiles is None:
            raise ValueError(SEM_CADASTRO)
        return self._profiles
