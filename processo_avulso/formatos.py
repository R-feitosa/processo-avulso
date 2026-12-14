# -*- coding: utf-8 -*-
"""
Regras puras: formatos do Vios e os payloads dos formularios. Sem rede, sem
estado — e por isso o que os testes cobrem primeiro.

Os payloads sao LISTAS DE PARES, nao dict: o Vios usa campo repetido
(`usuarios[]`) e dict perderia os duplicados. Todo campo do adminForm e
decidido aqui, um a um: o que nao vai no POST o PHP grava com o default dele,
sem avisar.
"""
import datetime as dt
import re
import unicodedata

from . import config as C


def so_digitos(v):
    return re.sub(r"\D", "", str(v or ""))


def dobrar(s):
    """Sem acento e em minusculas, para comparar texto."""
    return "".join(c for c in unicodedata.normalize("NFD", str(s or ""))
                   if unicodedata.category(c) != "Mn").lower().strip()


def doc_formatado(doc):
    d = so_digitos(doc)
    if len(d) == 14:
        return f"{d[:2]}.{d[2:5]}.{d[5:8]}/{d[8:12]}-{d[12:]}"
    if len(d) == 11:
        return f"{d[:3]}.{d[3:6]}.{d[6:9]}-{d[9:]}"
    return d


def tipo_documento(doc):
    """('cpf'|'cnpj', None) ou (None, motivo)."""
    n = len(so_digitos(doc))
    if n == 11:
        return "cpf", None
    if n == 14:
        return "cnpj", None
    return None, f"documento com {n} digito(s)"


def valor_br(v):
    """1234.5 -> '1.234,50'."""
    return f"{float(v or 0):,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


def data_br(iso):
    """'2026-12-15' -> '15/12/2026'. O campo de data do Vios NAO aceita hora."""
    return dt.date.fromisoformat(str(iso)[:10]).strftime("%d/%m/%Y")


QUEBRA = "\r\n"     # o mesmo que um textarea do navegador envia


def descricao_tarefa(ficha):
    """Texto da tarefa — formato "Balanceado" (Roneely, 14/12/2026).

    Uma informacao por linha, sem repetir o que o Vios ja mostra nas colunas
    Cliente e Data Prevista. A ultima linha leva o id curto da ficha de
    proposito: o Vios bloqueia duas tarefas ABERTAS com a mesma descricao no
    mesmo cliente, e dois avulsos do mesmo cliente com o mesmo valor nao podem
    colidir. IGUAL a Edge Function vios-ficha-avulso do CRM (teste de paridade).
    """
    tipo, _ = tipo_documento(ficha.get("documento"))
    return QUEBRA.join([
        f"{ficha.get('produto_nome') or 'Processo Avulso'}",
        f"Valor: R$ {valor_br(ficha.get('valor'))}",
        f"{(tipo or 'documento').upper()}: {doc_formatado(ficha.get('documento'))}",
        f"CRM {str(ficha['id'])[:8]}",
    ])


def payload_cliente(ficha):
    """Cadastro de cliente novo: nome e documento da ficha."""
    tipo, motivo = tipo_documento(ficha.get("documento"))
    if not tipo:
        raise ValueError(motivo)
    return list(C.CLIENTE_CAMPOS_FIXOS) + [
        ("form[clientes_tipos_id]", C.CLIENTE_TIPO_PJ if tipo == "cnpj" else C.CLIENTE_TIPO_PF),
        ("form[cpfcnpj]", so_digitos(ficha["documento"])),
        ("form[clientes_nome]", str(ficha["nome"]).strip()),
        ("form[data_nasc]", ""),                  # nao existe na ficha
        ("uf", C.CLIENTE_UF),
        ("form[escritorios_id]", C.CLIENTE_ESCRITORIO_ID),
        ("Gravar", "Gravar"),
    ]


def url_tarefa(cliente_id):
    """`pag` vai SO na URL: no corpo, o PHP roteia para outra tela e ignora o insert."""
    return (f"{C.BASE_VIOS}/index.php?pag=sys/tarefas/tarefas.php&ext_id={cliente_id}"
            f"&ext_chave=clientes_id&clientes_id={cliente_id}&act=insert")


def payload_tarefa(cliente_id, ficha):
    """Todos os campos do formulario de tarefa do cliente (mapeado em 14/12/2026)."""
    return [
        ("form[tarefas_id]", "0"),
        ("form[tipo_tarefa_id]", C.TAREFA_TIPO_ID),
        ("form[data_prevista]", data_br(ficha["prazo"])),
        ("form[hora_prevista]", ""),
        ("form[hora_fim]", ""),
        ("form[flag_conclusao]", "0"),
        ("usuarios[]", C.TAREFA_RESPONSAVEL_ID),
        ("form[grupos_id]", C.TAREFA_GRUPO_ID),
        ("form[tarefas_nome]", descricao_tarefa(ficha)),
        ("form[ext_chave]", "clientes_id"),
        ("form[ext_id]", str(cliente_id)),
        ("Gravar", "Gravar"),
    ]


def motivo_para_pular(ficha):
    """Ficha que nao deve ir ao Vios, com o motivo; None = pode ir."""
    neg = ficha.get("negocios") or {}
    if neg.get("excluido_em"):
        return "negocio excluido no CRM"
    if neg.get("status") and neg["status"] != "ganho":
        return f"negocio esta '{neg['status']}' no CRM (reaberto?)"
    if not str(ficha.get("nome") or "").strip():
        return "ficha sem nome"
    _, motivo = tipo_documento(ficha.get("documento"))
    if motivo:
        return motivo
    if not ficha.get("prazo"):
        return "ficha sem prazo"
    return None


def prazo_vencido(ficha, hoje=None):
    """O prazo ja passou na hora do envio? (a tarefa entra 'atrasada' no Vios)."""
    hoje = hoje or dt.date.today()
    return dt.date.fromisoformat(str(ficha["prazo"])[:10]) < hoje
