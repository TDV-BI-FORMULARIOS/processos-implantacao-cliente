"""Implantações — Processos cadastra o cliente, escolhe os responsáveis, monta a
ATA a partir do modelo e avança as etapas.

Três modos na mesma tela (st.session_state["imp_modo"]):
  lista ..... uma linha por cliente; clicar numa linha abre o detalhe
  nova ...... dados do cliente + responsáveis por setor; "Criar e montar ATA"
  detalhe ... etapas, Por setor, Itens (editáveis) e Dados do cliente

Só Planejamento - Processos e o admin geral entram aqui (acesso.e_processos).
"""

from datetime import datetime, timezone

import pandas as pd
import streamlit as st

import acesso
import banco
import dados
import regras
import tabela_ata
import visual
from comum import VAZIO, baixar_excel, fmt_data, guardar_msg, mostrar_erros, para_data, render_msg, texto
from estilo import bloco_usuario_lateral, linha_cartoes, titulo_secao

MSG = "imp_msg"
FILTRO_ATIVAS, FILTRO_TODAS = "Em andamento", "Todas"
NINGUEM = "— ninguém cadastrado (tela Usuários)"
TODOS = "Todos"
SITUACOES = ["Todas", regras.ATRASADO, "Em aberto", regras.CONCLUIDO, regras.NAO_SE_APLICA]


def ir(modo: str, implantacao_id=None) -> None:
    st.session_state["imp_modo"] = modo
    if implantacao_id is not None:
        st.session_state["imp_id"] = int(implantacao_id)


def agora() -> str:
    return datetime.now(timezone.utc).isoformat()


def tela(usuario: dict) -> None:
    bloco_usuario_lateral(usuario)
    if not acesso.e_processos():
        visual.cabecalho("Implantações", key="voltar_implantacoes")
        st.warning("Esta tela é de Planejamento - Processos e do admin.")
        return
    modo = st.session_state.setdefault("imp_modo", "lista")
    if modo == "nova":
        nova(usuario)
    elif modo == "detalhe" and st.session_state.get("imp_id"):
        detalhe(usuario, int(st.session_state["imp_id"]))
    else:
        lista()


def cabecalho_interno(titulo: str, sub: str, key: str) -> None:
    """Nova implantação e detalhe: o voltar leva para a lista."""
    visual.cabecalho(titulo, sub, key=key, voltar="Implantações", ao_voltar=ir, args=("lista",))
    render_msg(MSG)


# ---------------------------------------------------------------------
# Lista
# ---------------------------------------------------------------------

def _txt(serie: pd.Series) -> pd.Series:
    return serie.map(lambda v: (texto(v) or "").casefold())


COLUNAS_LISTA = [("Cliente", 2.0), ("CIF/FOB", 0.7), ("Início previsto", 2.0), ("Etapa", 2.6),
                 ("Concluído", 1.7), ("Atrasados", 0.9), ("Prazo da ATA", 1.1), ("Chamado", 0.9)]


def lista() -> None:
    visual.cabecalho("Implantações", "Uma linha por cliente. Clique na linha para abrir a implantação.",
                     key="voltar_implantacoes")
    render_msg(MSG)
    imps = dados.implantacoes()
    res = regras.resumo_implantacoes(imps, dados.itens(imps))

    c1, c2, _, c3 = st.columns([1.3, 1.7, 0.6, 1.1], vertical_alignment="bottom")
    with c1:
        filtro = st.selectbox("Etapa", [FILTRO_ATIVAS, FILTRO_TODAS] + regras.ETAPAS + [regras.CANCELADA],
                              key="imp_filtro")
    with c2:
        busca = texto(st.text_input("Buscar cliente", key="imp_busca", placeholder="nome, razão social ou CNPJ"))
    with c3:
        st.button(r"\+ Nova implantação", type="primary", on_click=ir, args=("nova",), width="stretch",
                  key="imp_nova_btn")
    if res.empty:
        st.info("Nenhuma implantação cadastrada ainda. Clique em + Nova implantação.")
        return

    ativas = res[~res["etapa"].isin(regras.ENCERRADAS)]
    sem_ata = int((~ativas["montada"]).sum())
    atrasados = int(ativas["atrasados"].sum())
    linha_cartoes([
        ("Em andamento", f"{len(ativas)}", "neutro", "fora Em operação e Cancelada"),
        ("ATA não montada", f"{sem_ata}", "laranja" if sem_ata else "verde", "falta montar a ATA"),
        ("Itens atrasados", f"{atrasados}", "vermelho" if atrasados else "verde", "nas implantações em andamento"),
        ("Início em 30 dias", f"{int(ativas['dias_para_inicio'].between(0, 30).sum())}", "neutro",
         "operações que começam logo"),
    ])

    if filtro == FILTRO_ATIVAS:
        res = ativas
    elif filtro != FILTRO_TODAS:
        res = res[res["etapa"] == filtro]
    if busca:
        alvo, digitos = busca.casefold(), regras.so_digitos(busca)
        achou = (_txt(res["cliente"]).str.contains(alvo, regex=False)
                 | _txt(res["razao_social"]).str.contains(alvo, regex=False))
        if digitos:
            achou |= res["cnpj"].map(regras.so_digitos).str.contains(digitos, regex=False)
        res = res[achou]
    if res.empty:
        st.info("Nenhuma implantação com esses filtros.")
        return

    # Uma linha de st.columns por implantação: o nome é um botão (o HTML puro não
    # avisa o Streamlit do clique) e o CSS estica o botão sobre a linha toda.
    pesos = [p for _, p in COLUNAS_LISTA]
    with st.container(key="imp_tabela", gap=None):
        with st.container(key="imp_tabela_cab"):
            for coluna, (rotulo, _) in zip(st.columns(pesos, gap="small"), COLUNAS_LISTA):
                coluna.markdown(f'<div class="ata-th">{rotulo}</div>', unsafe_allow_html=True)
        for r in res.to_dict("records"):
            with st.container(key=f"imp_linha_{int(r['id'])}"):
                celulas = st.columns(pesos, gap="small", vertical_alignment="center")
                celulas[0].button(r["cliente"], key=f"imp_abrir_{int(r['id'])}", type="tertiary",
                                  on_click=ir, args=("detalhe", r["id"]))
                for coluna, valor in zip(celulas[1:], celulas_lista(r)):
                    coluna.markdown(f'<div class="ata-td">{valor}</div>', unsafe_allow_html=True)
    st.markdown('<p class="ata-nota">"Em operação" e "Cancelada" ficam fora do filtro padrão. '
                "% e atrasados são calculados a partir dos itens.</p>", unsafe_allow_html=True)


def celulas_lista(r: dict) -> list:
    """As células da lista depois do nome do cliente, já em HTML."""
    na_etapa = "" if pd.isna(r["dias_na_etapa"]) else f"{int(r['dias_na_etapa'])} dia{'s' if r['dias_na_etapa'] != 1 else ''}"
    montada = bool(r["montada"])
    return [
        visual.esc(r["tipo_cliente"]) or visual.ro("—"),
        visual.data(r["data_inicio"], visual.dias_texto(r["dias_para_inicio"])),
        visual.pill_etapa(r["etapa"]) + (f' <span class="ata-ro">· {na_etapa}</span>' if na_etapa else ""),
        visual.barra(r["pct"]) if montada else visual.ro("ATA não montada"),
        visual.atrasados(r["atrasados"]) if montada else visual.ro("—"),
        visual.data(r["prazo_ata"]),
        visual.esc("" if regras.vazio(r["ticket_movidesk"]) else int(r["ticket_movidesk"])) or visual.ro("—"),
    ]


# ---------------------------------------------------------------------
# Campos (nova implantação e Dados do cliente)
# ---------------------------------------------------------------------

def campos_cliente(k: str, atual: dict) -> dict:
    c1, c2, c3 = st.columns([1.2, 2, 1.2])
    cliente = c1.text_input("Nome curto *", value=texto(atual.get("cliente")) or "", key=f"{k}_cliente",
                            help="Como o cliente é chamado no dia a dia. Vai em todas as telas e no "
                                 "CLIENTE dos itens.")
    razao = c2.text_input("Razão social", value=texto(atual.get("razao_social")) or "", key=f"{k}_razao")
    cnpj_atual = regras.fmt_cnpj(atual.get("cnpj")) if not regras.vazio(atual.get("cnpj")) else ""
    cnpj = c3.text_input("CNPJ", value=cnpj_atual, key=f"{k}_cnpj", placeholder="só números")

    c1, c2, c3, c4 = st.columns(4)
    tipos = ["CIF", "FOB"]
    with c1:
        tipo = st.radio("Tipo de cliente *", tipos, horizontal=True, key=f"{k}_tipo",
                        index=tipos.index(atual["tipo_cliente"]) if atual.get("tipo_cliente") in tipos else None)
    inicio = c2.date_input("Início previsto da operação", value=para_data(atual.get("data_inicio")),
                           format="DD/MM/YYYY", key=f"{k}_inicio")
    prazo = c3.date_input("Prazo da ATA *", value=para_data(atual.get("prazo_ata")), format="DD/MM/YYYY",
                          key=f"{k}_prazo", help="Item sem data de término vence neste dia (RN-08).")
    ticket_atual = "" if regras.vazio(atual.get("ticket_movidesk")) else str(int(atual["ticket_movidesk"]))
    ticket = c4.text_input("Chamado no Movidesk", value=ticket_atual, key=f"{k}_ticket")

    c1, c2 = st.columns([1, 2])
    contato = c1.text_input("Contato no cliente", value=texto(atual.get("contato_cliente")) or "",
                            key=f"{k}_contato",
                            help="Quem responde os itens do Cliente. Vai como responsável desses itens.")
    obs = c2.text_input("Observação", value=texto(atual.get("observacao")) or "", key=f"{k}_obs")
    return {
        "cliente": texto(cliente), "razao_social": texto(razao), "cnpj_txt": cnpj, "tipo_cliente": tipo,
        "data_inicio": inicio, "prazo_ata": prazo, "ticket_txt": ticket,
        "contato_cliente": texto(contato), "observacao": texto(obs),
    }


def validar_cliente(campos: dict, imps: pd.DataFrame, id_atual: int | None = None) -> tuple:
    """(registro pronto para gravar, erros)."""
    erros = []
    if not campos["cliente"]:
        erros.append("Informe o nome curto do cliente.")
    else:
        outros = imps[imps["id"] != id_atual] if id_atual else imps
        if campos["cliente"].casefold() in set(_txt(outros["cliente"])):
            erros.append(f"Já existe uma implantação com o nome {campos['cliente']}.")
    cnpj = regras.so_digitos(campos["cnpj_txt"])
    if cnpj and not regras.cnpj_valido(cnpj):
        erros.append(f"O CNPJ {texto(campos['cnpj_txt'])} não é válido: precisa de 14 números, com os dois "
                     "últimos (dígitos verificadores) batendo com os 12 primeiros.")
    if not campos["tipo_cliente"]:
        erros.append("Escolha CIF ou FOB.")
    if not campos["prazo_ata"]:
        erros.append("Informe o prazo da ATA.")
    ticket = regras.so_digitos(campos["ticket_txt"])
    if texto(campos["ticket_txt"]) and ticket != texto(campos["ticket_txt"]):
        erros.append("O chamado do Movidesk é só número.")
    registro = {c: v for c, v in campos.items() if not c.endswith("_txt")}
    registro.update(cnpj=cnpj or None, ticket_movidesk=int(ticket) if ticket else None)
    return registro, erros


def campos_responsaveis(k: str, contagem: dict, atuais: dict) -> dict:
    """Um campo por setor interno, com as pessoas do setor. Com uma pessoa só, ela já vem marcada."""
    escolhidos = {}
    colunas = st.columns(3)
    for i, setor in enumerate(regras.SETORES):
        pessoas = acesso.pessoas_da_area(setor)
        n = contagem.get(setor, 0)
        rotulo = f"{setor} · {n} {'item' if n == 1 else 'itens'}"
        atual = texto(atuais.get(setor))
        with colunas[i % 3]:
            if not pessoas:
                st.selectbox(rotulo, [atual or NINGUEM], key=f"{k}_resp_{i}", disabled=True)
                escolhidos[setor] = atual
                continue
            opcoes = [VAZIO] + pessoas + ([atual] if atual and atual not in pessoas else [])
            indice = opcoes.index(atual) if atual in opcoes else (1 if len(pessoas) == 1 else 0)
            escolha = st.selectbox(rotulo, opcoes, index=indice, key=f"{k}_resp_{i}")
            escolhidos[setor] = None if escolha == VAZIO else escolha
    return escolhidos


# ---------------------------------------------------------------------
# Nova implantação
# ---------------------------------------------------------------------

def montar_ata(imp: dict, responsaveis: dict, usuario: dict) -> tuple:
    """Insere os itens do modelo que a implantação ainda não tem. (ok, mensagem)."""
    try:
        modelo = regras.carregar_modelo(texto(imp.get("modelo_versao")) or regras.MODELO_VERSAO)
    except Exception as erro:
        return False, f"A ATA não foi montada: {erro}"
    todos = dados.itens()
    ja = todos.loc[todos["implantacao_id"] == int(imp["id"]), "item"]
    linhas = regras.itens_para_montar(imp, modelo, responsaveis, ja)
    if not linhas:
        return True, "A ATA já tinha todos os itens do modelo."
    ok, resposta = banco.inserir(banco.ITEM, [dados.para_banco(l) for l in linhas])
    if not ok:
        return False, f"A ATA não foi montada ({resposta}). Tente de novo pelo botão Montar ATA."
    contagem = pd.Series([l["setor"] for l in linhas]).value_counts()
    partes = " · ".join(f"{regras.SIGLAS[s]} {contagem[s]}" for s in regras.SETORES_ATA if s in contagem)
    texto_msg = f"{len(linhas)} itens montados: {partes}."
    if imp.get("etapa") == regras.ABERTURA:
        banco.atualizar(banco.IMPLANTACAO, imp["id"], {
            "etapa": regras.PREENCHIMENTO, "etapa_desde": regras.hoje().date(),
            "atualizado_em": agora(), "atualizado_por": usuario["email"]})
        texto_msg += f" A etapa passou para {regras.PREENCHIMENTO}."
    return True, texto_msg


def nova(usuario: dict) -> None:
    try:
        modelo = regras.carregar_modelo()
    except Exception as erro:
        cabecalho_interno("Nova implantação", "", key="imp_nova_voltar")
        st.error(f"Não foi possível ler o modelo da ATA: {erro}")
        return
    cabecalho_interno("Nova implantação",
                      f"Grava a implantação e monta a ATA com os {len(modelo)} itens do modelo "
                      f"{visual.esc(regras.MODELO_VERSAO)}, já com o responsável de cada setor.",
                      key="imp_nova_voltar")
    v = st.session_state.setdefault("imp_nova_v", 0)
    k = f"imp_nova_{v}"
    titulo_secao("Cliente")
    campos = campos_cliente(k, {})
    titulo_secao("Responsáveis por setor",
                 "As opções são as pessoas de cada setor cadastradas na tela Usuários. O escolhido vira o "
                 "responsável dos itens do setor; dá para trocar depois. Os itens do Cliente ficam com o "
                 "contato no cliente.")
    responsaveis = campos_responsaveis(k, regras.itens_por_setor(modelo), {})

    with st.container(horizontal=True, gap="small"):
        montar = st.button("Criar e montar ATA", type="primary", key=f"{k}_montar")
        so_salvar = st.button("Salvar sem montar", key=f"{k}_salvar")
    if not (montar or so_salvar):
        return
    registro, erros = validar_cliente(campos, dados.implantacoes())
    if erros:
        mostrar_erros(erros)
        return
    registro.update(etapa=regras.ABERTURA, etapa_desde=regras.hoje().date(),
                    modelo_versao=regras.MODELO_VERSAO, criado_por=usuario["email"])
    ok, resposta, criada = banco.inserir_um(banco.IMPLANTACAO, registro)
    if not ok:
        st.error(resposta)
        return
    tipo, texto_msg = "success", f"Implantação {registro['cliente']} criada."
    if montar:
        responsaveis[regras.CLIENTE] = registro["contato_cliente"]
        ok, texto_montar = montar_ata(criada, responsaveis, usuario)
        texto_msg += " " + texto_montar
        tipo = "success" if ok else "warning"
    guardar_msg(MSG, tipo, texto_msg)
    st.session_state["imp_nova_v"] += 1
    ir("detalhe", criada["id"])
    st.rerun()


# ---------------------------------------------------------------------
# Detalhe
# ---------------------------------------------------------------------

def mudar_etapa(imp: dict, etapa: str, usuario: dict, extra: str = "") -> None:
    ok, resposta = banco.atualizar(banco.IMPLANTACAO, imp["id"], {
        "etapa": etapa, "etapa_desde": regras.hoje().date(),
        "atualizado_em": agora(), "atualizado_por": usuario["email"]})
    if ok:
        guardar_msg(MSG, "success", f"{imp['cliente']}: etapa {etapa}.{extra}")
    else:
        guardar_msg(MSG, "error", resposta)
    st.rerun()


def botoes_etapa(imp: dict, resumo: pd.Series, usuario: dict) -> None:
    rid = imp["id"]
    if imp["etapa"] == regras.CANCELADA:
        st.info("Implantação cancelada: fora das listas de andamento. Os itens continuam guardados.")
        volta = regras.PREENCHIMENTO if resumo["montada"] else regras.ABERTURA
        if st.button(f"↩️ Reabrir em {volta}", key=f"imp_reabrir_{rid}"):
            mudar_etapa(imp, volta, usuario)
        return
    proxima, anterior = regras.proxima_etapa(imp["etapa"]), regras.etapa_anterior(imp["etapa"])
    with st.container(horizontal=True, horizontal_alignment="right", gap="small"):
        with st.popover("Cancelar implantação"):
            st.write("A implantação sai das listas de andamento. Os itens ficam guardados e dá para reabrir.")
            if st.button("Confirmar cancelamento", key=f"imp_cancelar_{rid}"):
                mudar_etapa(imp, regras.CANCELADA, usuario)
        if anterior and st.button(f"← Voltar para {anterior}", key=f"imp_voltar_{rid}"):
            mudar_etapa(imp, anterior, usuario)
        if proxima and st.button(f"Avançar para {proxima} →", type="primary", key=f"imp_avancar_{rid}"):
            extra = ""
            if proxima == regras.EM_OPERACAO and resumo["abertos"]:
                extra = f" Ainda havia {int(resumo['abertos'])} item(ns) em aberto na ATA."
            mudar_etapa(imp, proxima, usuario, extra)


def bloco_montar(imp: dict, itens: pd.DataFrame, usuario: dict) -> None:
    """ATA ainda não montada (ou montada pela metade): escolhe os responsáveis e monta."""
    try:
        modelo = regras.carregar_modelo(texto(imp.get("modelo_versao")) or regras.MODELO_VERSAO)
    except Exception as erro:
        st.error(f"Não foi possível ler o modelo da ATA: {erro}")
        return
    faltam = len(modelo) - len(itens)
    if itens.empty:
        st.warning(f"A ATA ainda não foi montada. Escolha os responsáveis e monte os {len(modelo)} itens.")
    else:
        st.warning(f"Faltam {faltam} itens do modelo nesta ATA.")
    k = f"imp_montar_{imp['id']}"
    responsaveis = campos_responsaveis(k, regras.itens_por_setor(modelo), regras.responsaveis_atuais(itens))
    if st.button("Montar ATA" if itens.empty else f"Montar os {faltam} itens que faltam",
                 type="primary", key=f"{k}_btn"):
        responsaveis[regras.CLIENTE] = texto(imp.get("contato_cliente"))
        ok, texto_msg = montar_ata(imp, responsaveis, usuario)
        guardar_msg(MSG, "success" if ok else "error", texto_msg)
        st.rerun()


def linha_do_cliente(imp: dict, resumo: pd.Series) -> str:
    """Razão social · CNPJ · CIF · início · chamado · prazo · contato (HTML escapado)."""
    e = visual.esc
    inicio = ""
    if not regras.vazio(imp["data_inicio"]):
        inicio = f"início previsto {e(fmt_data(imp['data_inicio']))} ({e(visual.dias_texto(resumo['dias_para_inicio']))})"
    partes = [
        e(texto(imp["razao_social"])),
        f"CNPJ {e(regras.fmt_cnpj(imp['cnpj']))}" if not regras.vazio(imp["cnpj"]) else None,
        f"<b>{e(imp['tipo_cliente'])}</b>" if not regras.vazio(imp["tipo_cliente"]) else None,
        inicio or None,
        f"chamado {int(imp['ticket_movidesk'])}" if not regras.vazio(imp["ticket_movidesk"]) else None,
        f"prazo da ATA {e(fmt_data(imp['prazo_ata']))}" if not regras.vazio(imp["prazo_ata"]) else None,
        f"contato: {e(texto(imp['contato_cliente']))}" if texto(imp["contato_cliente"]) else None,
    ]
    return " · ".join(p for p in partes if p)


def detalhe(usuario: dict, rid: int) -> None:
    imps = dados.implantacoes()
    linha = imps[imps["id"] == rid]
    if linha.empty:
        cabecalho_interno("Implantação", "", key="imp_det_voltar")
        st.warning("Implantação não encontrada.")
        return
    imp = linha.iloc[0].to_dict()
    todos = dados.itens(imps)
    itens = todos[todos["implantacao_id"] == rid]
    resumo = regras.resumo_implantacoes(linha, itens).iloc[0]

    cabecalho_interno(imp["cliente"], linha_do_cliente(imp, resumo), key="imp_det_voltar")
    visual.etapas(imp["etapa"], imp["etapa_desde"], resumo["dias_na_etapa"])
    botoes_etapa(imp, resumo, usuario)

    modelo_n = len(regras.carregar_modelo(texto(imp.get("modelo_versao")) or regras.MODELO_VERSAO))
    if len(itens) < modelo_n and imp["etapa"] != regras.CANCELADA:
        bloco_montar(imp, itens, usuario)
    if itens.empty:
        titulo_secao("Dados do cliente")
        aba_dados(imp, imps, itens, usuario)
        return

    linha_cartoes([
        ("Itens", f"{int(resumo['itens'])}", "neutro",
         f"{int(resumo['nao_se_aplica'])} não se aplica" if resumo["nao_se_aplica"] else "todos valem"),
        ("Concluídos", f"{int(resumo['concluidos'])}", "verde" if resumo["abertos"] == 0 else "neutro",
         f"{resumo['pct']:.0f}% da ATA" if not pd.isna(resumo["pct"]) else ""),
        ("Atrasados", f"{int(resumo['atrasados'])}", "vermelho" if resumo["atrasados"] else "verde",
         "prazo vencido, em aberto"),
        ("Em aberto", f"{int(resumo['abertos'])}", "laranja" if resumo["abertos"] else "verde",
         "não iniciados ou em andamento"),
    ])
    # Seletor com key (e não st.tabs): depois de Salvar, a tela volta na mesma aba.
    # O container com key dá a classe que o CSS usa para desenhar como abas.
    rotulos = {**ABAS, "itens": f"Itens ({len(itens)})"}
    with st.container(key=f"ata_abas_{rid}"):
        aba = st.radio("Ver", list(ABAS), format_func=rotulos.get, key=f"imp_aba_{rid}", horizontal=True,
                       label_visibility="collapsed")
    if aba == "itens":
        aba_itens(imp, itens, usuario)
    elif aba == "dados":
        aba_dados(imp, imps, itens, usuario)
    else:
        aba_setores(imp, itens, usuario)


ABAS = {"setores": "Por setor", "itens": "Itens", "dados": "Dados do cliente"}


def tabela_setores(r: pd.DataFrame, responsaveis: dict) -> None:
    """Uma linha por setor: responsável, contagens, % e se terminou."""
    linhas = []
    for s in r.to_dict("records"):
        so_na = not s["itens"] and s["nao_se_aplica"]
        linhas.append([
            visual.esc(s["setor"]),
            visual.esc(responsaveis.get(s["setor"])) or visual.ro("—"),
            str(int(s["itens"])), str(int(s["concluidos"])), visual.atrasados(s["atrasados"]),
            str(int(s["nao_se_aplica"])) if s["nao_se_aplica"] else visual.ro("—"),
            visual.ro("não se aplica") if so_na else visual.barra(s["pct"]),
            visual.pill("✓ concluído", "ok") if s["terminou"] else visual.ro("—"),
        ])
    visual.tabela(
        [("Setor", ""), ("Responsável", ""), ("Itens", "n"), ("Concluídos", "n"), ("Atrasados", "n"),
         ("Não se aplica", "n"), ("Concluído", ""), ("Terminou?", "")], linhas,
        nota='Itens = sem os "Não se aplica". Terminou? = todas as linhas do setor Concluído ou Não se aplica.')


def aba_setores(imp: dict, itens: pd.DataFrame, usuario: dict) -> None:
    r = regras.ordenar_setores(regras.resumo(itens, ["setor"]))
    responsaveis = regras.responsaveis_atuais(itens)
    tabela_setores(r, responsaveis)

    titulo_secao("Trocar o responsável de um setor", "Troca em todas as linhas do setor nesta implantação.")
    rid = imp["id"]
    c1, c2, c3 = st.columns([1.4, 1.6, 1], vertical_alignment="bottom")
    setor = c1.selectbox("Setor", r["setor"].tolist(), key=f"imp_troca_setor_{rid}")
    atual = responsaveis.get(setor)
    if setor == regras.CLIENTE:
        novo = texto(c2.text_input("Contato no cliente", value=atual or "", key=f"imp_troca_txt_{rid}"))
    else:
        pessoas = acesso.pessoas_da_area(setor)
        if not pessoas:
            c2.selectbox("Responsável", [NINGUEM], disabled=True, key=f"imp_troca_vazio_{rid}_{setor}")
            return
        opcoes = [VAZIO] + pessoas
        escolha = c2.selectbox("Responsável", opcoes, index=opcoes.index(atual) if atual in opcoes else 0,
                               key=f"imp_troca_pessoa_{rid}_{setor}")
        novo = None if escolha == VAZIO else escolha
    if c3.button("Trocar", key=f"imp_troca_btn_{rid}", width="stretch"):
        ok, resposta = banco.atualizar_filtro(
            banco.ITEM, dados.para_banco({"implantacao_id": rid, "setor": setor}),
            dados.para_banco({"responsavel": novo}))
        if ok and setor == regras.CLIENTE:
            banco.atualizar(banco.IMPLANTACAO, rid, {"contato_cliente": novo, "atualizado_em": agora(),
                                                     "atualizado_por": usuario["email"]})
        guardar_msg(MSG, "success" if ok else "error",
                    f"{setor}: responsável agora é {novo or 'ninguém'} ({resposta})." if ok else resposta)
        st.rerun()


def aba_itens(imp: dict, itens: pd.DataFrame, usuario: dict) -> None:
    rid = imp["id"]
    presentes = [s for s in regras.SETORES_ATA if s in set(itens["setor"])]
    c1, c2, _ = st.columns([1.4, 1.2, 2])
    setor = c1.selectbox("Setor", [TODOS] + presentes, key=f"imp_itens_setor_{rid}")
    situacao = c2.selectbox("Situação", SITUACOES, key=f"imp_itens_sit_{rid}")
    filtrados = itens if setor == TODOS else itens[itens["setor"] == setor]
    if situacao == "Em aberto":
        filtrados = filtrados[filtrados["status"].isin(regras.ABERTOS)]
    elif situacao != "Todas":
        filtrados = filtrados[filtrados["situacao"] == situacao]
    tabela_ata.editor(filtrados, f"imp_itens_{rid}_{SETORES_CHAVE.get(setor, setor)}_{SITUACOES.index(situacao)}",
                      usuario, MSG, setor_unico=None if setor == TODOS else setor, mostrar_setor=setor == TODOS)
    nome = regras.so_digitos(str(rid)) + "_" + "".join(c if c.isalnum() else "_" for c in imp["cliente"])
    baixar_excel(tabela_ata.para_excel(itens.assign(cliente=imp["cliente"])), tabela_ata.ROTULOS_EXCEL,
                 f"ATA_{nome}", key=f"imp_excel_{rid}", aba="ATA")


SETORES_CHAVE = {s: str(i) for i, s in enumerate([TODOS] + regras.SETORES_ATA)}


def aba_dados(imp: dict, imps: pd.DataFrame, itens: pd.DataFrame, usuario: dict) -> None:
    rid = imp["id"]
    v = st.session_state.setdefault(f"imp_dados_v_{rid}", 0)
    campos = campos_cliente(f"imp_dados_{rid}_{v}", imp)
    if not st.button("Salvar dados do cliente", type="primary", key=f"imp_dados_salvar_{rid}_{v}"):
        return
    registro, erros = validar_cliente(campos, imps, rid)
    if erros:
        mostrar_erros(erros)
        return
    registro.update(atualizado_em=agora(), atualizado_por=usuario["email"])
    ok, resposta = banco.atualizar(banco.IMPLANTACAO, rid, registro)
    if not ok:
        st.error(resposta)
        return
    avisos = []
    if not itens.empty and registro["cliente"] != imp["cliente"]:
        banco.atualizar_filtro(banco.ITEM, dados.para_banco({"implantacao_id": rid}),
                               dados.para_banco({"cliente": registro["cliente"]}))
        avisos.append("o nome foi trocado também nos itens")
    if not itens.empty and registro["contato_cliente"] != texto(imp["contato_cliente"]):
        banco.atualizar_filtro(banco.ITEM, dados.para_banco({"implantacao_id": rid, "setor": regras.CLIENTE}),
                               dados.para_banco({"responsavel": registro["contato_cliente"]}))
        avisos.append("o contato virou o responsável dos itens do Cliente")
    guardar_msg(MSG, "success", "Dados do cliente gravados" + (f" ({'; '.join(avisos)})." if avisos else "."))
    st.session_state[f"imp_dados_v_{rid}"] += 1
    st.rerun()
