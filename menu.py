"""Tela inicial (menu) e roteador — mesmo padrão do Treinamentos / Metas TDV.

A arte de fundo já traz o logo, a área creme à esquerda (onde o texto fica
legível) e o caminhão à direita: o conteúdo fica encostado à esquerda e os
cards não passam da metade da tela.

Cada card é montado em duas partes: o topo (ícone, título e descrição) é
HTML, e o rodapé é um st.button de verdade, colado por baixo pelo CSS.

Cards por perfil:
  todos ........................ MINHA ATA, ACOMPANHAMENTO
  Processos e admin geral ...... + IMPLANTAÇÕES (primeiro)
  Admin de setor e admin geral . + USUÁRIOS
"""

import html

import streamlit as st

import acesso
import pagina_acompanhamento
import pagina_implantacoes
import pagina_minha_ata
import pagina_usuarios
import regras
from estilo import (
    CSS_MENU, CSS_MENU_DESTAQUE, URL_FUNDO_MENU, URL_LOGO_COLORIDO, html_selo_canto, ir_para,
)

# Nome no canto superior direito da arte: (parte em laranja, parte escura).
NOME_NO_CANTO = ("IMPLANTAÇÃO", "TDV")

_SVG = ('<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5"'
        ' stroke-linecap="round" stroke-linejoin="round">{}</svg>')
SVG_PRANCHETA = _SVG.format(
    '<rect x="5" y="4" width="14" height="17" rx="2"/><path d="M9 4h6v3H9z"/>'
    '<path d="M8.5 12l2 2 4-4"/><path d="M8.5 17h7"/>')
SVG_LAPIS = _SVG.format(
    '<path d="M4 20h4L19 9l-4-4L4 16z"/><path d="M13.5 6.5l4 4"/>')
SVG_GRAFICO = _SVG.format('<path d="M4 20h16"/><path d="M7 16v-4"/><path d="M12 16V8"/><path d="M17 16v-6"/>')
SVG_PESSOAS = _SVG.format(
    '<circle cx="9" cy="8" r="3.2"/><path d="M3 19.5c0-3.3 2.7-5.5 6-5.5s6 2.2 6 5.5"/>'
    '<path d="M15.5 5.2a3 3 0 0 1 0 5.6"/><path d="M17.5 14.3c2 .6 3.5 2.5 3.5 5.2"/>')
SVG_ESCUDO = _SVG.format('<path d="M12 3l7 3v6c0 4.2-2.9 7.6-7 9-4.1-1.4-7-4.8-7-9V6z"/>'
                         '<path d="M9 12l2.2 2.2L15.5 10"/>')
SVG_CALENDARIO = _SVG.format('<rect x="4" y="5" width="16" height="15" rx="2"/><path d="M4 10h16"/>'
                             '<path d="M9 3v4"/><path d="M15 3v4"/>')

CARD_IMPLANTACOES = ("implantacoes", "IMPLANTAÇÕES", SVG_PRANCHETA,
                     "Cadastre o cliente, monte a ATA a partir do modelo, escolha os responsáveis e avance as etapas.")
CARDS_TODOS = [
    ("minha_ata", "MINHA ATA", SVG_LAPIS,
     "As linhas do seu setor em cada implantação: responsável, datas, status e observação."),
    ("acompanhamento", "ACOMPANHAMENTO", SVG_GRAFICO,
     "Cliente × setor, itens atrasados e o andamento de cada implantação."),
]
CARD_USUARIOS = ("usuarios", "USUÁRIOS", SVG_PESSOAS,
                 "Quem preenche a ATA no seu setor: cadastre, edite e retire pessoas da equipe.")

ROTAS = {
    "implantacoes": pagina_implantacoes.tela,
    "minha_ata": pagina_minha_ata.tela,
    "acompanhamento": pagina_acompanhamento.tela,
    "usuarios": pagina_usuarios.tela,
}


def cards() -> list:
    return (([CARD_IMPLANTACOES] if acesso.e_processos() else []) + CARDS_TODOS
            + ([CARD_USUARIOS] if acesso.e_admin() else []))


def html_cabecalho(usuario: dict) -> str:
    return (
        '<div class="dv-menu">'
        '<p class="dv-eyebrow">Painel da</p>'
        '<h1 class="dv-titulo">ATA de Implantação</h1>'
        f'<p class="dv-bemvindo">Bem-vindo(a), {html.escape(usuario["nome"])} — '
        f'<b>{html.escape(usuario["email"])}</b></p>'
        '<div class="dv-pilulas">'
        f'<span class="dv-pilula">{SVG_ESCUDO} Acesso: {html.escape(acesso.descricao())}</span>'
        f'<span class="dv-pilula">{SVG_CALENDARIO} Hoje, {regras.hoje():%d/%m/%Y}</span>'
        "</div></div>"
    )


def html_card_topo(titulo: str, icone: str, descricao: str) -> str:
    return (
        '<div class="dv-cardtopo"><div class="dv-card-topo">'
        f'<div class="dv-card-bolha">{icone}</div>'
        f"<div><h3>{titulo}</h3><p>{descricao}</p></div>"
        "</div></div>"
    )


def tela_menu(usuario: dict) -> None:
    estilo = CSS_MENU.replace("URL_DO_FUNDO", URL_FUNDO_MENU).replace("URL_DO_LOGO", URL_LOGO_COLORIDO)
    st.markdown(estilo, unsafe_allow_html=True)
    st.markdown(CSS_MENU_DESTAQUE, unsafe_allow_html=True)
    st.markdown(html_selo_canto(*NOME_NO_CANTO), unsafe_allow_html=True)
    st.markdown(html_cabecalho(usuario), unsafe_allow_html=True)

    # a terceira coluna é só respiro: mantém os cards na área creme
    col_a, col_b, _respiro = st.columns([1, 1, 1.9], gap="small")
    for i, (tela, titulo, icone, descricao) in enumerate(cards()):
        with col_a if i % 2 == 0 else col_b:
            st.markdown(html_card_topo(titulo, icone, descricao), unsafe_allow_html=True)
            st.button("Acessar  →", key=f"card_{tela}", on_click=ir_para, args=(tela,), width="stretch")


def rodar(usuario: dict) -> None:
    """Abre a tela guardada na sessão; tela desconhecida (ou sem permissão) cai no menu."""
    st.session_state.setdefault("tela", "menu")
    permitidas = {c[0] for c in cards()}
    if st.session_state["tela"] not in permitidas:
        st.session_state["tela"] = "menu"
    tela = ROTAS.get(st.session_state["tela"])
    if tela is None:
        tela_menu(usuario)
    else:
        tela(usuario)
