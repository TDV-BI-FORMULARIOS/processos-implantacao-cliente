-- 03_conferir.sql
-- Só leitura: pode rodar antes e depois do 01 e do 02, quantas vezes quiser.
-- Cada bloco é uma consulta; rodar um de cada vez para ver o resultado.

-- -------------------------------------------------------------------------
-- 1. RLS ligado em cada tabela? (o print mostra a trein_usuario com RLS ligado)
-- -------------------------------------------------------------------------
select c.relname as tabela, c.relrowsecurity as rls_ligado
  from pg_class c
  join pg_namespace n on n.oid = c.relnamespace
 where n.nspname = 'public'
   and c.relname in ('trein_usuario', 'ata_implantacao_cliente', 'implantacao_cliente')
 order by 1;

-- -------------------------------------------------------------------------
-- 2. Políticas de cada tabela. A implantacao_cliente precisa ficar igual à
--    trein_usuario (ver o fim do 01):
--      - trein_usuario com política ............ copiar a política
--      - RLS ligado e nenhuma política ......... o app usa a chave de serviço;
--                                                 só ligar o RLS na tabela nova
-- -------------------------------------------------------------------------
select tablename, policyname, cmd, roles, qual, with_check
  from pg_policies
 where schemaname = 'public'
   and tablename in ('trein_usuario', 'ata_implantacao_cliente', 'implantacao_cliente')
 order by 1, 2;

-- -------------------------------------------------------------------------
-- 3. Setores da ATA × áreas da trein_usuario.
--      ok .................... setor com gente cadastrada
--      setor sem ninguém ..... cadastrar as pessoas (tela Usuários do painel)
--      só no Treinamentos .... área que não é setor da ATA: fica de fora do painel.
--                              Se for grafia diferente de um setor (ex.: 'TI',
--                              'Comercial - Vendas'), corrigir a area da pessoa.
--    "Cliente" não entra: os itens do Cliente são preenchidos por Processos.
-- -------------------------------------------------------------------------
with setor(nome, ordem) as (values
        ('Planejamento - Processos', 1), ('Comercial', 2), ('Pricing', 3),
        ('Faturamento', 4), ('Jurídico - Cadastro', 5), ('Planejamento - Custos', 6),
        ('Operacional - CRC', 7), ('Operacional - GGO', 8), ('Operacional - SLA', 9),
        ('RH', 10), ('Segurança do Trabalho', 11), ('T.I', 12)),
     area as (
        select btrim(area) as nome,
               count(*) as pessoas,
               count(*) filter (where controle = 'Admin') as admins
          from public.trein_usuario
         group by 1)
select coalesce(s.nome, a.nome) as setor_ou_area,
       case when s.nome is null then 'só no Treinamentos'
            when a.nome is null then 'setor sem ninguém'
            else 'ok' end as situacao,
       coalesce(a.pessoas, 0) as pessoas,
       coalesce(a.admins, 0)  as admins
  from setor s
  full join area a on a.nome = s.nome
 order by s.ordem nulls last, 1;

-- -------------------------------------------------------------------------
-- 4. O que já está na ata_implantacao_cliente
-- -------------------------------------------------------------------------
select count(*) as linhas, count(distinct "CLIENTE") as clientes,
       min(created_at) as primeira, max(created_at) as ultima
  from public.ata_implantacao_cliente;

-- SETOR fora da lista oficial (ex.: COM, FAT, OP da ATA antiga) não aparece no painel.
select "SETOR", count(*) as linhas
  from public.ata_implantacao_cliente
 where coalesce(btrim("SETOR"), '') not in (
        'Planejamento - Processos', 'Comercial', 'Pricing', 'Faturamento',
        'Jurídico - Cadastro', 'Planejamento - Custos', 'Operacional - CRC',
        'Operacional - GGO', 'Operacional - SLA', 'RH', 'Segurança do Trabalho',
        'T.I', 'Cliente')
 group by 1
 order by 1;

select "STATUS", count(*) as linhas
  from public.ata_implantacao_cliente
 group by 1
 order by 1;

-- -------------------------------------------------------------------------
-- 5. A implantacao_cliente já existe? Em que formato?
--      tem a coluna etapa ......... é a deste desenho (o 01 já rodou): seguir para o 02
--      tem status / created_at .... é a do CONTEXTO: o 01 para de propósito
--      nenhuma linha ............... a tabela não existe: rodar o 01
-- -------------------------------------------------------------------------
select ordinal_position as ordem, column_name as coluna, data_type as tipo,
       is_nullable as aceita_nulo, column_default as padrao
  from information_schema.columns
 where table_schema = 'public'
   and table_name   = 'implantacao_cliente'
 order by ordinal_position;

-- Quantas linhas ela tem (dá erro se a tabela não existir: tudo bem, é só rodar o 01).
select count(*) as implantacoes from public.implantacao_cliente;

-- -------------------------------------------------------------------------
-- 6. O 01 e o 02 ficaram aplicados? Uma linha só; o esperado está no nome
--    de cada coluna. Os blocos 1 a 4 dão o mesmo resultado antes e depois
--    (as tabelas estão vazias e o RLS já estava ligado): é este que muda.
-- -------------------------------------------------------------------------
select
    (select count(*) from information_schema.columns
      where table_schema = 'public' and table_name = 'implantacao_cliente'
        and column_name in ('etapa', 'etapa_desde', 'prazo_ata', 'contato_cliente'))
                                                         as impl_colunas_novas_esperado_4,
    (select relrowsecurity from pg_class
      where oid = to_regclass('public.implantacao_cliente')) as impl_rls_esperado_true,
    (select count(*) from information_schema.columns
      where table_schema = 'public' and table_name = 'ata_implantacao_cliente'
        and column_name = 'implantacao_id')              as ata_implantacao_id_esperado_1,
    (select count(*) from pg_indexes
      where schemaname = 'public' and indexname = 'ata_implantacao_item_uk')
                                                         as ata_indice_item_esperado_1,
    (select count(*) from pg_constraint
      where conname = 'ata_implantacao_status_ck')       as ata_regra_status_esperado_1;
