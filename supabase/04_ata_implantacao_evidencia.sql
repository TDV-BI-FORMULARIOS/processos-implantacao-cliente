-- 04_ata_implantacao_evidencia.sql
-- Evidência de cada troca de STATUS de um item da ATA. Rodar depois do 02.
--
-- Regra (pedido de 03/12/2026): toda vez que o STATUS de um item muda, quem
-- muda anexa pelo menos um arquivo (PDF ou foto). O arquivo fica no MinIO,
-- num bucket por cliente (implantacao-<id>-<cliente>) e, dentro dele, numa
-- pasta por setor (<SETOR>/ITEM_<n>/...). Aqui fica uma linha por troca, com o
-- bucket e o caminho dos arquivos. Nada é apagado: é o histórico do item.
--
-- Só cria coisa nova; não mexe nas tabelas que já existem.
-- Tudo entre begin e commit: se algo falhar, nada fica pela metade.
-- Pode rodar de novo; se a versão anterior (sem a coluna bucket) já tiver
-- rodado, o alter table abaixo acrescenta a coluna.

begin;

create table if not exists public.ata_implantacao_evidencia (
    id               bigint generated always as identity primary key,
    item_id          bigint not null
                     references public.ata_implantacao_cliente(id) on delete cascade,
    implantacao_id   bigint not null
                     references public.implantacao_cliente(id) on delete cascade,
    bucket           text not null,     -- bucket do cliente no MinIO
    status_anterior  text,
    status_novo      text not null,
    arquivos         text[] not null,   -- caminhos dentro do bucket (<SETOR>/ITEM_<n>/...)
    nomes_arquivos   text[],            -- nome do arquivo como a pessoa enviou
    enviado_em       timestamptz not null default now(),
    enviado_por      text not null,     -- e-mail de quem trocou o status
    enviado_por_nome text,
    constraint ata_evidencia_status_ck
        check (status_novo in ('Não iniciado', 'Em Andamento', 'Concluído', 'Não se aplica')),
    constraint ata_evidencia_arquivos_ck
        check (cardinality(arquivos) > 0)
);

-- para quem rodou a versão anterior deste script (tabela ainda vazia)
alter table public.ata_implantacao_evidencia add column if not exists bucket text;
alter table public.ata_implantacao_evidencia alter column bucket set not null;

create index if not exists ata_evidencia_item_ix
    on public.ata_implantacao_evidencia (item_id);
create index if not exists ata_evidencia_implantacao_ix
    on public.ata_implantacao_evidencia (implantacao_id);

-- Mesmo esquema das outras: RLS ligado e nenhuma política (o app usa a chave
-- de serviço e filtra por setor na aplicação).
alter table public.ata_implantacao_evidencia enable row level security;

commit;

-- -------------------------------------------------------------------------
-- Conferência (só leitura). Esperado: 11 colunas, rls true, 2 regras, 0 linhas.
-- -------------------------------------------------------------------------
select
    (select count(*) from information_schema.columns
      where table_schema = 'public' and table_name = 'ata_implantacao_evidencia') as colunas_esperado_11,
    (select relrowsecurity from pg_class
      where oid = 'public.ata_implantacao_evidencia'::regclass)                 as rls_esperado_true,
    (select count(*) from pg_constraint
      where conrelid = 'public.ata_implantacao_evidencia'::regclass
        and contype = 'c')                                                     as regras_esperado_2,
    (select count(*) from public.ata_implantacao_evidencia)                      as linhas_esperado_0;
