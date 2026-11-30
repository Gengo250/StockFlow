-- Segurança do cadastro institucional da empresa (US27/SCRUM-286).
--
-- Leitura escopada pela associação à empresa; escrita só pela função
-- SECURITY DEFINER, que confere ADMIN. Nenhum GRANT de INSERT/UPDATE/DELETE
-- na tabela de versões: histórico que o aplicativo pode reescrever não é
-- histórico.

ALTER TABLE public.company_profile_versions ENABLE ROW LEVEL SECURITY;

REVOKE ALL ON public.company_profile_versions
    FROM PUBLIC, anon, authenticated, app_backend;
GRANT SELECT ON public.company_profile_versions TO authenticated, app_backend;

DROP POLICY IF EXISTS company_profile_versions_select
    ON public.company_profile_versions;
CREATE POLICY company_profile_versions_select
    ON public.company_profile_versions FOR SELECT TO authenticated, app_backend
    USING (public.fn_is_member(company_id));

-- Funções de gatilho não são chamáveis pela aplicação: elas rodam pelo
-- gatilho, com os privilégios do dono.
REVOKE ALL ON FUNCTION
    public.trg_prevent_company_profile_modification(),
    public.trg_stamp_sale_company_profile()
    FROM PUBLIC, anon, authenticated, app_backend;

-- `fn_current_company_profile_version` também fica fora do alcance da
-- aplicação: ela GRAVA (cria a primeira versão) e existe para o gatilho e
-- para a função de atualização, não para ser chamada pela tela.
REVOKE ALL ON FUNCTION
    public.fn_current_company_profile_version(uuid)
    FROM PUBLIC, anon, authenticated, app_backend;

REVOKE ALL ON FUNCTION
    public.fn_update_company_profile(uuid, text, text, text, text, text),
    public.fn_get_sale_company_profile(uuid)
    FROM PUBLIC, anon;
GRANT EXECUTE ON FUNCTION
    public.fn_update_company_profile(uuid, text, text, text, text, text),
    public.fn_get_sale_company_profile(uuid)
    TO authenticated, app_backend;
