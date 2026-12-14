# -*- coding: utf-8 -*-
"""
Conversa com o Vios Juridico (app PHP legado, sessao por cookie, sem API de escrita).

As armadilhas que este modulo resolve (todas ja custaram dado errado em producao
nos robos do CRM):
  1. Corpo do POST em ISO-8859-1. Em UTF-8, "COMERCIO" com acento vira lixo
     para sempre no banco do Vios.
  2. `pag` so na URL, nunca no corpo.
  3. Data so dd/mm/aaaa (formatos.data_br).
  4. HTTP e sempre 200: sucesso se prova pelo corpo ou por uma releitura.
  5. Regra do escritorio: duas tarefas abertas com a mesma descricao no mesmo
     cliente sao bloqueadas.
"""
import json
import re
import sys
from urllib.parse import urlencode

import requests

from . import config as C
from . import formatos as F

URL_LOGIN = f"{C.BASE_VIOS}/login.php"
URL_SONDA = f"{C.BASE_VIOS}/?pag=sys/clientes/clientes.php"     # pagina interna: logado ou nao?
URL_BUSCA_DOC = f"{C.BASE_VIOS}/api/juridico/clientescpfcnpj"
URL_CLIENTE_NOVO = f"{C.BASE_VIOS}/?pag=sys/clientes/clientes.php&act=insert&close=1"
DESLOGADO_ATE = 200            # deslogado, a pagina interna volta ~77 bytes
TIMEOUT = 60
AGENTE = "Mozilla/5.0 (compatible; RFeitosa-ProcessoAvulso/1.0)"


class ErroVios(Exception):
    pass


class Vios:
    def __init__(self, usuario, senha, sessao=None):
        self._usuario = usuario
        self._senha = senha
        self.s = sessao or requests.Session()
        self.s.headers.update({"User-Agent": AGENTE})
        self._carregar_cookie()

    # ── sessao ──────────────────────────────────────────────────────────────
    def _carregar_cookie(self):
        try:
            dados = json.loads(C.ARQ_SESSAO.read_text(encoding="utf-8"))
            for nome, valor in dados.get("cookies", {}).items():
                self.s.cookies.set(nome, valor, domain="roneely.vios.com.br")
        except Exception:
            pass

    def _salvar_cookie(self):
        C.ARQ_SESSAO.write_text(json.dumps({"cookies": self.s.cookies.get_dict()}), encoding="utf-8")

    def logado(self):
        r = self.s.get(URL_SONDA, timeout=TIMEOUT, allow_redirects=True)
        return (r.status_code == 200 and len(r.text) > DESLOGADO_ATE
                and 'name="form[senha]"' not in r.text)

    def garantir_sessao(self):
        """Reaproveita o cookie salvo; se caiu, faz login de novo (nao ha refresh)."""
        if self.logado():
            return
        self.s.get(URL_LOGIN, timeout=TIMEOUT)
        self.s.post(URL_LOGIN, timeout=TIMEOUT, allow_redirects=True,
                    data={"form[usuario]": self._usuario, "form[senha]": self._senha, "Entrar": "Entrar"})
        if not self.logado():
            raise SystemExit("[vios] login recusado — confira VIOS_EMAIL / VIOS_PASSWORD no .env")
        self._salvar_cookie()
        print("[vios] login ok", file=sys.stderr)

    # ── POST de formulario ──────────────────────────────────────────────────
    def postar(self, url, pares):
        corpo = urlencode(pares, encoding="iso-8859-1", errors="xmlcharrefreplace")
        r = self.s.post(url, data=corpo, timeout=TIMEOUT, allow_redirects=True,
                        headers={"Content-Type": "application/x-www-form-urlencoded; charset=ISO-8859-1"})
        r.encoding = "ISO-8859-1"
        return r

    @staticmethod
    def erro_na_resposta(texto):
        """Mensagem do viosAlert de erro (validacao do servidor), ou None."""
        m = re.search(r"viosAlert\('([^']*)'", texto or "")
        return m.group(1).strip() if m else None

    # ── cliente ─────────────────────────────────────────────────────────────
    def achar_cliente(self, documento):
        """(id, rotulo) do cliente com este CPF/CNPJ, ou (None, None)."""
        d = F.so_digitos(documento)
        if len(d) not in (11, 14):
            return None, None
        r = self.s.get(URL_BUSCA_DOC, params={"term": d, "page_limit": 10}, timeout=TIMEOUT)
        dados = json.loads(r.text) if r.text.strip() else []
        for it in dados:
            rotulo = str(it.get("descricao", ""))
            if F.so_digitos(rotulo)[-len(d):] == d and str(it.get("id")) not in ("0", "None"):
                return str(it.get("id")), rotulo
        return None, None

    def cadastrar_cliente(self, ficha):
        """Cadastra e devolve (id, rotulo), relendo pela busca por documento: so a
        releitura prova que gravou."""
        r = self.postar(URL_CLIENTE_NOVO, F.payload_cliente(ficha))
        erro = self.erro_na_resposta(r.text)
        if erro:
            raise ErroVios(f"Vios recusou o cliente: {erro}")
        cid, rotulo = self.achar_cliente(ficha["documento"])
        if not cid:
            raise ErroVios("cliente enviado, mas nao localizado pelo documento")
        return cid, rotulo

    # ── tarefa ──────────────────────────────────────────────────────────────
    def total_tarefas(self, cliente_id):
        """Contador do card Tarefas do cliente. None se a leitura falhar."""
        try:
            r = self.s.get(f"{C.BASE_VIOS}/api/pessoa/{cliente_id}/tarefas", timeout=TIMEOUT)
            return int(r.json().get("valorTotal"))
        except Exception:
            return None

    def criar_tarefa(self, cliente_id, ficha):
        """(ok, mensagem). Sucesso = o contador do cliente subiu exatamente 1."""
        antes = self.total_tarefas(cliente_id)
        r = self.postar(F.url_tarefa(cliente_id), F.payload_tarefa(cliente_id, ficha))
        erro = self.erro_na_resposta(r.text)
        if erro and re.search(r"mesma descri|configura", F.dobrar(erro)):
            # A descricao leva o id da ficha: esse bloqueio so acontece se uma
            # rodada anterior gravou a tarefa e caiu antes de registrar no ledger.
            return True, f"tarefa ja existia no cliente {cliente_id} (o Vios barrou a duplicata)"
        if erro:
            return False, f"Vios recusou a tarefa: {erro}"
        depois = self.total_tarefas(cliente_id)
        if antes is not None and depois == antes + 1:
            return True, f"tarefa criada (cliente {cliente_id}: {antes} -> {depois})"
        return False, f"sem confirmacao no contador do cliente (antes={antes}, depois={depois})"
