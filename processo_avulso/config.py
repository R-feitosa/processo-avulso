# -*- coding: utf-8 -*-
"""
Decisoes do escritorio e ids do Vios. Ajuste de NEGOCIO vai aqui, nunca na logica.

DECISOES (Roneely, 14/12/2026)
  - So Processo Avulso ganho no funil da Eco (FUNIL B2B). A ficha so existe
    nesses casos: a regra esta na tela do CRM e no banco, nao aqui.
  - Cliente: procurado pelo CPF/CNPJ DA FICHA, como nos robos do CRM. Nao
    achou: cadastra com o nome e o documento da ficha.
  - Tarefa: dentro do cliente, sem processo. Tipo AVISO, responsavel TAYSE
    PONTES, data = prazo da ficha.

IDS DO VIOS
  Lidos em 14/12/2026 no formulario de tarefa do cliente, na simulacao feita no
  cliente de teste ANA LETICIA DA SILVA LEITAO (19575). Os do cadastro de cliente
  sao os mesmos dos robos do CRM (repo Rfeitosagroup/crm-rfeitosa).
"""
import os
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
ARQ_ENV = RAIZ / ".env"
PASTA_SAIDA = RAIZ / "output"
ARQ_SESSAO = RAIZ / ".vios_session.json"          # cookie do Vios (gitignored)
ARQ_LEDGER = PASTA_SAIDA / "ledger_fichas.json"   # ficha do CRM -> cliente no Vios
ARQ_TRAVA = PASTA_SAIDA / ".rodando"              # impede duas rodadas ao mesmo tempo

BASE_VIOS = "https://roneely.vios.com.br"

# ── Tarefa (form[tipo_tarefa_id], usuarios[], form[grupos_id]) ──────────────
TAREFA_TIPO_ID = "22"            # AVISO
TAREFA_RESPONSAVEL_ID = "3"      # TAYSE PONTES
TAREFA_GRUPO_ID = "0"            # nenhum (premissa: nao foi definido grupo)

# ── Cliente novo (so quando o CPF/CNPJ da ficha nao existe no Vios) ────────
CLIENTE_TIPO_PF = "1"            # PESSOA FISICA  (form[clientes_tipos_id])
CLIENTE_TIPO_PJ = "2"            # PESSOA JURIDICA
CLIENTE_ESCRITORIO_ID = "1"      # Sobral — mesmo padrao dos robos do CRM sem cidade (premissa)
CLIENTE_UF = "CE"
CLIENTE_CAMPOS_FIXOS = (         # flags ocultas do form de cliente (vem 0 no insert)
    ("form[flag_falecido]", "0"),
    ("form[flag_aniversario]", "0"),
    ("form[reter_iss]", "0"),
)

# Fichas com erro param de ser tentadas depois disto (ficam no relatorio).
MAX_TENTATIVAS = 3

VARIAVEIS = ("VIOS_EMAIL", "VIOS_PASSWORD", "VIOS_SUPABASE_URL", "VIOS_SUPABASE_SERVICE_ROLE_KEY")


def carregar_env(arquivo=ARQ_ENV):
    """Le o .env (sem dependencia externa). Variavel do sistema tem prioridade."""
    cfg = {}
    if Path(arquivo).exists():
        for linha in Path(arquivo).read_text(encoding="utf-8").splitlines():
            linha = linha.strip()
            if not linha or linha.startswith("#") or "=" not in linha:
                continue
            k, v = linha.split("=", 1)
            cfg[k.strip()] = v.strip()
    for k in VARIAVEIS:
        if os.environ.get(k):
            cfg[k] = os.environ[k]
    return cfg


def exigir(cfg):
    """Falha alto e cedo. Nunca cai para outra credencial."""
    faltando = [k for k in VARIAVEIS if not cfg.get(k)]
    if faltando:
        raise SystemExit("Faltam variaveis no .env: " + ", ".join(faltando) +
                         "\nCopie .env.example para .env e preencha (o .env nunca vai para o git).")
