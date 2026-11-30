-- Empresas, contas de usuário e o vínculo entre as duas.
-- Precisa vir antes de catalog: products referencia company.

CREATE TYPE public.user_role AS ENUM ('ADMIN', 'STOCK', 'SELLER');

CREATE TABLE public.company (
    id          uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    name        text NOT NULL CHECK (btrim(name) <> ''),
    cnpj        text UNIQUE,
    active      boolean NOT NULL DEFAULT true,
    created_on  timestamptz NOT NULL DEFAULT now(),
    max_stock_limit integer NOT NULL DEFAULT 10000 CHECK (max_stock_limit >= 0),
    -- Cadastro institucional (US27). `cnpj` já guardava o documento e segue
    -- guardando: coluna nova para a mesma informação criaria duas verdades.
    -- Sem CHECK de dígito verificador aqui de propósito — a tabela tem linhas
    -- anteriores à história, e apertar a coluna sem conferir o que já está
    -- gravado é decisão com dado, não edição de arquivo. Quem recusa
    -- documento inválido é `fn_update_company_profile`, que é o ÚNICO
    -- caminho de escrita, como no resto deste schema.
    address     text NOT NULL DEFAULT '',
    phone       text NOT NULL DEFAULT '',
    -- Logomarca em Base64, mesmo formato e mesmo teto da foto de produto
    -- (US28). Nulo é "sem logomarca"; '' seria uma imagem vazia.
    logo        text
);

-- Versões imutáveis do cadastro institucional (US27/SCRUM-287).
--
-- O comprovante não copia o emitente linha a linha: a logomarca sozinha passa
-- de 300 KB, e duplicá-la por venda inflaria `sales` sem necessidade. A venda
-- aponta para a VERSÃO vigente no instante em que foi gravada, e a versão
-- nunca muda. Editar o cadastro cria uma versão nova; documento antigo
-- continua apontando para a antiga.
CREATE TABLE public.company_profile_versions (
    id          uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    company_id  uuid NOT NULL REFERENCES public.company(id) ON DELETE CASCADE,
    name        text NOT NULL CHECK (btrim(name) <> ''),
    document    text NOT NULL DEFAULT '',
    address     text NOT NULL DEFAULT '',
    phone       text NOT NULL DEFAULT '',
    logo        text,
    created_on  timestamptz NOT NULL DEFAULT now(),
    -- Ordem de criação, e não `created_on`: a primeira edição de uma empresa
    -- legada grava DUAS versões na MESMA transação — a que preserva o
    -- cadastro antigo e a nova —, e `now()` devolve o mesmo instante para as
    -- duas. Sem um contador monotônico, "a versão vigente" virava sorteio
    -- entre dois uuids e a venda seguinte podia nascer carimbada com o
    -- cadastro ANTIGO.
    seq         bigint GENERATED ALWAYS AS IDENTITY,
    -- Autor da alteração, por fn_current_user_id(). Sem FK pelo mesmo motivo
    -- de sales.created_by: a autoria sobrevive à remoção da conta.
    created_by  uuid,
    -- Alvo da FK composta de `sales`, que garante que venda e versão
    -- pertencem à MESMA empresa.
    UNIQUE (company_id, id)
);
CREATE INDEX idx_company_profile_versions_company
    ON public.company_profile_versions (company_id, seq DESC);

CREATE TABLE public.user_accounts (
    id          uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    name        text NOT NULL UNIQUE
                CHECK (name = lower(btrim(name)) AND length(name) >= 3),
    pass_hash   text NOT NULL
                CHECK (left(pass_hash, 1) = '$' AND length(pass_hash) >= 20),
    -- Ponte opcional para `auth.users.id` do Supabase Auth. Nullable porque a
    -- adoção é por usuário: conta sem vínculo continua entrando pelo login
    -- próprio (`fn_get_login_credentials` + `pass_hash`). Sem FK para `auth`,
    -- que é schema gerido pelo Supabase e fora desta árvore declarativa.
    auth_user_id uuid,
    created_on  timestamptz NOT NULL DEFAULT now(),
    updated_on  timestamptz NOT NULL DEFAULT now()
);
CREATE UNIQUE INDEX uq_user_accounts_auth_user
    ON public.user_accounts (auth_user_id) WHERE auth_user_id IS NOT NULL;

CREATE TABLE public.company_users (
    id               uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    company_id       uuid NOT NULL REFERENCES public.company(id) ON DELETE CASCADE,
    user_account_id  uuid NOT NULL REFERENCES public.user_accounts(id) ON DELETE CASCADE,
    role             public.user_role NOT NULL DEFAULT 'STOCK',
    active           boolean NOT NULL DEFAULT true,
    -- Departamento é atributo do VÍNCULO, não da pessoa: o mesmo usuário pode
    -- ser "Estoque" numa empresa e "Compras" em outra. Nullable porque a tela
    -- de Usuários precisa mostrar quem ainda não foi classificado.
    department       text,
    display_name     text,
    created_on       timestamptz NOT NULL DEFAULT now(),
    updated_on       timestamptz NOT NULL DEFAULT now(),
    UNIQUE (company_id, user_account_id)
);
CREATE INDEX idx_company_users_user ON public.company_users (user_account_id);
