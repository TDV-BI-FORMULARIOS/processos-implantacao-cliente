-- 01_implantacao_cliente.sql
-- A única tabela nova do painel: uma linha por implantação (o cabeçalho da ATA).
--
-- O resto vem do que já existe:
--   trein_usuario ............ setores (area) e pessoas (nome, e-mail); Admin cadastra a equipe
--   ata_implantacao_cliente .. os itens de cada cliente (o 02 acrescenta implantacao_id)
--   modelo/ata_modelo_2026_2027.csv .. os 125 itens do modelo; o app copia ao montar a ATA
--
-- Conferência de 03/12/2026 (03_conferir.sql): já existe uma implantacao_cliente,
-- VAZIA (0 linhas), com RLS ligado; nenhum repositório em Documentos\GitHub usa.
-- Pode rodar de novo: na segunda vez não muda nada.
--
-- Tudo entre begin e commit: se algo falhar, nada fica pela metade.

begin;

-- -------------------------------------------------------------------------
-- 1. Se já existir uma implantacao_cliente em outro formato (sem a coluna
--    etapa, ex.: a do CONTEXTO, com status e created_at):
--      - VAZIA ........ apaga e recria abaixo (não há dado a perder);
--      - COM LINHAS ... para tudo, para conferir os dados antes.
--    Sem isso, o "if not exists" abaixo pularia a criação calado e o app
--    quebraria depois. O drop é sem cascade: se algo depender da tabela
--    (view, foreign key), ele falha e nada é feito.
-- -------------------------------------------------------------------------
do $$
declare
    v_qtd bigint;
begin
    if to_regclass('public.implantacao_cliente') is not null
       and not exists (select 1 from information_schema.columns
                        where table_schema = 'public'
                          and table_name   = 'implantacao_cliente'
                          and column_name  = 'etapa') then
        execute 'select count(*) from public.implantacao_cliente' into v_qtd;
        if v_qtd > 0 then
            raise exception 'implantacao_cliente já existe em outro formato e tem % linha(s). Conferir os dados (bloco 5 do 03_conferir.sql) antes de seguir.', v_qtd;
        end if;
        drop table public.implantacao_cliente;
        raise notice 'implantacao_cliente antiga (vazia, outro formato) apagada; será recriada.';
    end if;
end
$$;

-- -------------------------------------------------------------------------
-- 2. A tabela
-- -------------------------------------------------------------------------
create table if not exists public.implantacao_cliente (
    id              bigint generated always as identity primary key,
    cliente         text not null,                -- mesmo texto que vai no CLIENTE dos itens
    razao_social    text,
    cnpj            text,                         -- só dígitos
    tipo_cliente    text check (tipo_cliente in ('CIF', 'FOB')),
    data_inicio     date,                         -- início previsto da operação
    prazo_ata       date,                         -- RN-08: item sem DATA TERMINO vence aqui
    -- Etapas do processo (apresentação "Implantação de Cliente"). A lista também
    -- está no app; mudar aqui e lá juntos.
    etapa           text not null default 'Abertura'
                    check (etapa in ('Abertura', 'Preenchimento da ATA', 'Kick-offs',
                                     'Documentação', 'Treinamento', 'Comunicado',
                                     'Em operação', 'Cancelada')),
    etapa_desde     date not null default ((now() at time zone 'America/Sao_Paulo')::date),
    modelo_versao   text not null default '2026-2027',  -- qual CSV montou a ATA
    ticket_movidesk bigint,
    contato_cliente text,                         -- quem responde os itens do Cliente
    observacao      text,
    criado_em       timestamptz not null default now(),
    criado_por      text,
    atualizado_em   timestamptz,                  -- o app preenche ao salvar
    atualizado_por  text,
    constraint implantacao_cliente_cliente_uk unique (cliente)
);

-- -------------------------------------------------------------------------
-- 3. Acesso: igual à trein_usuario e à ata_implantacao_cliente, que estão com
--    RLS ligado e nenhuma política (conferência de 03/12/2026). Os apps falam
--    com o Supabase pela chave de serviço, que passa por cima do RLS; ligado e
--    sem política, a tabela fica fechada para quem tentar ler por fora com a
--    chave pública. Explícito porque tabela criada por SQL pode nascer sem RLS.
-- -------------------------------------------------------------------------
alter table public.implantacao_cliente enable row level security;

commit;

-- Conferência (só leitura): deve listar a coluna etapa e mostrar rls_ligado = true.
select column_name from information_schema.columns
 where table_schema = 'public' and table_name = 'implantacao_cliente'
 order by ordinal_position;

select relrowsecurity as rls_ligado
  from pg_class where oid = 'public.implantacao_cliente'::regclass;
