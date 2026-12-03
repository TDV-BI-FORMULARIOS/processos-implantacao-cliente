-- 02_ata_implantacao_cliente.sql
-- Ajustes na tabela de itens que já existe. Rodar depois do 01.
-- Os nomes das colunas ficam como estão (em maiúsculas, com aspas): nada que
-- já leia a tabela quebra.
--
-- Conferência de 03/12/2026: a tabela está vazia (0 linhas). Não há linha antiga
-- para converter nem para ligar a uma implantação; se ainda estiver vazia na
-- hora de rodar, o passo 2 não altera nada e só cria a regra do STATUS.
--
-- Tudo entre begin e commit: se algo falhar, nada fica pela metade.

begin;

-- -------------------------------------------------------------------------
-- 1. Vínculo com a implantação (a única coluna nova).
--    CLIENTE e SETOR (texto) continuam: o app grava junto, e a tabela segue
--    legível em consulta direta e no Power BI.
--    O SETOR é gravado com o nome oficial, o mesmo da area na trein_usuario
--    (o app oferece a lista fixa, ninguém digita).
-- -------------------------------------------------------------------------
alter table public.ata_implantacao_cliente
    add column if not exists implantacao_id bigint
        references public.implantacao_cliente(id) on delete cascade;

-- A mesma implantação não fica com o mesmo item duas vezes (ex.: clique duplo
-- em "Criar e montar ATA"). Linhas antigas, sem implantacao_id, não entram na regra.
create unique index if not exists ata_implantacao_item_uk
    on public.ata_implantacao_cliente (implantacao_id, "ITEM");

-- -------------------------------------------------------------------------
-- 2. STATUS: só o que a pessoa escolhe.
--    "Atrasado" deixa de ser gravado: o app calcula (prazo vencido e não
--    concluído); gravado, ele fica errado no dia seguinte.
--    "Não se aplica" é novo: tira do cálculo o item que não vale para o
--    cliente (ex.: SLA quando o contrato não tem SLA).
--    Só troca as grafias conhecidas; um valor diferente destes faz o
--    passo seguinte falhar, e aí nada é gravado.
-- -------------------------------------------------------------------------
update public.ata_implantacao_cliente
   set "STATUS" = case
         when "STATUS" is null or btrim("STATUS") = ''                       then 'Não iniciado'
         when lower(btrim("STATUS")) in ('nao iniciado', 'não iniciado')     then 'Não iniciado'
         when lower(btrim("STATUS")) in ('em andamento', 'atrasado')         then 'Em Andamento'
         when lower(btrim("STATUS")) in ('concluido', 'concluído')           then 'Concluído'
         when lower(btrim("STATUS")) in ('nao se aplica', 'não se aplica')   then 'Não se aplica'
         else "STATUS"
       end
 where "STATUS" is null
    or "STATUS" not in ('Não iniciado', 'Em Andamento', 'Concluído', 'Não se aplica');

alter table public.ata_implantacao_cliente
    alter column "STATUS" set default 'Não iniciado',
    alter column "STATUS" set not null;

-- Se parar aqui: ainda há STATUS fora da lista. Rodar a segunda consulta do
-- topo e decidir o que cada valor vira.
alter table public.ata_implantacao_cliente
    drop constraint if exists ata_implantacao_status_ck;
alter table public.ata_implantacao_cliente
    add constraint ata_implantacao_status_ck
    check ("STATUS" in ('Não iniciado', 'Em Andamento', 'Concluído', 'Não se aplica'));

commit;
