"""ATA DE IMPLANTAÇÃO — painel para montar a ATA do cliente e acompanhar a implantação.

Mesmo padrão do Treinamentos: login Azure → menu com a arte de fundo → telas
de trabalho. Quem entra e o que preenche sai da trein_usuario (a mesma tabela
do Treinamentos), pela área = setor da ATA (acesso.py).

Arquivos:
  streamlit_app.py          login Azure e controle de acesso
  menu.py                   tela inicial (cards) e roteador
  estilo.py / comum.py      CSS, componentes e utilitários (cópias do Treinamentos)
  visual.py                 etapas em linha, matriz cliente × setor
  banco.py                  leitura/gravação no Supabase
  dados.py                  as tabelas no formato das telas (colunas MAIÚSCULAS -> minúsculas)
  regras.py                 prazo, atraso, percentuais, montagem e regras de edição (sem Streamlit)
  acesso.py                 setores, Processos, admins
  tabela_ata.py             a tabela editável dos itens
  pagina_implantacoes.py    Processos: cliente, montar ATA, etapas
  pagina_minha_ata.py       cada setor preenche as linhas dele
  pagina_acompanhamento.py  visão de todos (só leitura)
  pagina_usuarios.py        Admin do setor cadastra a equipe -> trein_usuario
  modelo/                   os itens do modelo da ATA, em CSV (um arquivo por versão)
  supabase/                 o SQL das tabelas (01 e 02 aplicados; 03 só confere)

Tabelas (aplicadas no Supabase em 03/12/2026):
  implantacao_cliente        uma linha por cliente (etapa, prazo da ATA, CIF/FOB...)
  ata_implantacao_cliente    os itens, ligados por implantacao_id
  trein_usuario              quem é de qual setor (Usuario/Admin)
"""

import time

import streamlit as st

# Configuração da página — DEVE ser a primeira chamada Streamlit
st.set_page_config(page_title="ATA de Implantação", page_icon="📋", layout="wide")

from requests_oauthlib import OAuth2Session  # noqa: E402

import acesso  # noqa: E402
import banco  # noqa: E402
import menu  # noqa: E402
from estilo import CSS_BASE_CLARA, CSS_INTERNO, CSS_LOGIN, URL_LOGO_BRANCO, sair  # noqa: E402

st.markdown(CSS_BASE_CLARA, unsafe_allow_html=True)

# Além do cadastro na trein_usuario (acesso.py), só e-mail da empresa.
DOMINIO = "@dellavolpe.com.br"


# ================================================
# AUTENTICAÇÃO AZURE AD (INLINE)
# ================================================
# Mesmo fluxo do Treinamentos. O estado do login fica SÓ em st.session_state
# (isolado por usuário): guardar em variável de módulo compartilha o login
# entre todas as sessões do processo.
GRAPH_ME = "https://graph.microsoft.com/v1.0/me"
SCOPE = ["openid", "email", "profile", "https://graph.microsoft.com/User.Read"]


def config_azure() -> dict:
    return {
        "client_id": st.secrets["AZURE_CLIENT_ID"],
        "client_secret": st.secrets["AZURE_CLIENT_SECRET"],
        "redirect_uri": st.secrets["AZURE_REDIRECT_URI"],
        "auth_url": st.secrets["AZURE_AUTH_URL"],
        "token_url": st.secrets["AZURE_TOKEN_URL"],
    }


def url_de_login(cfg: dict) -> str:
    azure = OAuth2Session(cfg["client_id"], scope=SCOPE, redirect_uri=cfg["redirect_uri"])
    url, _estado = azure.authorization_url(cfg["auth_url"], prompt="select_account")
    return url


def tela_login(cfg: dict) -> None:
    st.markdown(CSS_LOGIN, unsafe_allow_html=True)
    _, meio, _ = st.columns([1, 2, 1])
    with meio:
        st.image(URL_LOGO_BRANCO)
    _, centro, _ = st.columns([1, 1, 1])
    with centro:
        st.markdown(
            f'<div class="center-container"><a href="{url_de_login(cfg)}" '
            'class="custom-login-btn">🔐 Login com Microsoft</a></div>',
            unsafe_allow_html=True,
        )
    st.stop()


def autenticar() -> dict:
    """Devolve {'nome', 'email', 'cargo'} do usuário logado, ou para na tela de login."""
    cfg = config_azure()
    st.session_state.setdefault("token", None)

    # Token vencido: pede login de novo em vez de seguir com uma sessão morta.
    token = st.session_state["token"]
    if token and token.get("expires_at", float("inf")) < time.time():
        sair()
        st.session_state["token"] = None

    # Volta do Azure com ?code=...
    codigo = st.query_params.get("code")
    if codigo and st.session_state["token"] is None:
        azure = OAuth2Session(cfg["client_id"], redirect_uri=cfg["redirect_uri"], scope=SCOPE)
        try:
            st.session_state["token"] = azure.fetch_token(
                cfg["token_url"], client_secret=cfg["client_secret"], code=codigo
            )
        except Exception as erro:
            st.query_params.clear()
            if "Scope has changed" in str(erro):
                st.warning("Escopos alterados. É necessário iniciar um novo login.")
                st.link_button("🔐 Iniciar novo login", url_de_login(cfg))
            else:
                st.error(f"Erro ao obter token: {erro}")
            st.stop()
        st.query_params.clear()
        st.rerun()

    if st.session_state["token"] is None:
        tela_login(cfg)

    # Perfil do Graph: uma vez por sessão, não a cada clique.
    if "usuario" not in st.session_state:
        azure = OAuth2Session(cfg["client_id"], token=st.session_state["token"])
        resposta = azure.get(GRAPH_ME)
        if resposta.status_code != 200:
            st.error(f"Falha ao obter perfil do usuário ({resposta.status_code}): {resposta.text}")
            st.button("🔐 Entrar novamente", on_click=sair)
            st.stop()
        info = resposta.json()
        email = (info.get("mail") or info.get("userPrincipalName") or "").strip().lower()
        if not email:
            st.error("Não foi possível identificar seu e-mail no Azure AD.")
            st.stop()
        st.session_state["usuario"] = {
            "nome": info.get("displayName") or "Usuário",
            "email": email,
            "cargo": info.get("jobTitle") or "",
        }
    return st.session_state["usuario"]


usuario = autenticar()

url_sb, key_sb = banco.credenciais()
if not url_sb or not key_sb:
    st.markdown(CSS_INTERNO, unsafe_allow_html=True)
    st.error("SUPABASE_URL e/ou SUPABASE_KEY não encontrados em st.secrets — nada vai gravar.")
    st.stop()

# Setores do usuário: lidos uma vez por sessão (o "Sair" limpa)
if "perfil" not in st.session_state:
    st.session_state["perfil"] = acesso.carregar_perfil(usuario["email"])

if not usuario["email"].endswith(DOMINIO) or not acesso.tem_acesso():
    st.markdown(CSS_INTERNO, unsafe_allow_html=True)
    st.error("Seu usuário não tem acesso a este painel. Peça ao Admin do seu setor (ou a Planejamento - "
             "Processos) para cadastrar você.")
    st.caption(f"E-mail identificado: {usuario['email']}")
    st.button("Sair", on_click=sair)
    st.stop()

menu.rodar(usuario)
