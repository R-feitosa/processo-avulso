# -*- coding: utf-8 -*-
"""
Fichas do CRM no Atlas Integrado (Supabase), tabela crm.negocio_ficha_vios.

A tabela e criada pela migracao 029 do CRM (repo Rfeitosagroup/crm-rfeitosa,
sql/atlas_crm/029_ficha_vios_ganho_b2b.sql). Desde a 030 (14/12/2026) o CRM
envia a ficha NA HORA do ganho (Edge Function vios-ficha-avulso); este robo
virou a rede de seguranca para o que ficou pendente ou deu erro.

Para os dois nunca mandarem a mesma ficha ao mesmo tempo, o robo RESERVA a
ficha antes de tocar no Vios (crm_ficha_vios_reservar_robo) e so grava o
desfecho com o token da reserva (crm_ficha_vios_registrar_envio). As duas
funcoes so aceitam service_role. A chave vive apenas no .env do Mac mini —
nunca no repositorio nem em log.
"""
import datetime as dt

import requests

from . import config as C

CAMPOS = ("id,negocio_id,produto_codigo,produto_nome,valor,nome,tipo_documento,documento,"
          "prazo,status_envio,tentativas,negocios(status,excluido_em,titulo)")
TIMEOUT = 30
RESERVA_VENCE_EM = dt.timedelta(minutes=10)   # igual a migracao 030


class Atlas:
    def __init__(self, url, chave):
        self.base = url.rstrip("/") + "/rest/v1/negocio_ficha_vios"
        self.rpc = url.rstrip("/") + "/rest/v1/rpc/"
        self._chave = chave

    def _cab(self, escrita=False):
        h = {"apikey": self._chave, "Authorization": f"Bearer {self._chave}", "Accept": "application/json"}
        h["Content-Profile" if escrita else "Accept-Profile"] = "crm"
        if escrita:
            h.update({"Content-Type": "application/json", "Prefer": "return=minimal"})
        return h

    def fichas_pendentes(self, ficha_id=None, agora=None):
        """Pendentes, com erro (menos de MAX_TENTATIVAS) ou com reserva abandonada, da mais antiga para a mais nova."""
        if ficha_id:
            params = [("select", CAMPOS), ("id", f"eq.{ficha_id}")]
        else:
            vencida = ((agora or dt.datetime.now(dt.timezone.utc)) - RESERVA_VENCE_EM).isoformat()
            params = [("select", CAMPOS),
                      ("or", f"(status_envio.in.(pendente,erro),and(status_envio.eq.enviando,reservado_em.lt.{vencida}))"),
                      ("tentativas", f"lt.{C.MAX_TENTATIVAS}"), ("order", "criado_em.asc")]
        r = requests.get(self.base, headers=self._cab(), params=params, timeout=TIMEOUT)
        if r.status_code >= 400:
            raise SystemExit(f"Atlas respondeu {r.status_code}: {r.text[:300]}")
        return r.json()

    def fichas_esgotadas(self):
        """Fichas que pararam de ser tentadas (erro em MAX_TENTATIVAS rodadas)."""
        params = [("select", "id,nome,erro_envio,tentativas"), ("status_envio", "eq.erro"),
                  ("tentativas", f"gte.{C.MAX_TENTATIVAS}")]
        r = requests.get(self.base, headers=self._cab(), params=params, timeout=TIMEOUT)
        return r.json() if r.status_code < 400 else []

    def _chamar(self, funcao, args):
        h = {"apikey": self._chave, "Authorization": f"Bearer {self._chave}",
             "Content-Type": "application/json", "Accept": "application/json"}
        r = requests.post(self.rpc + funcao, headers=h, json=args, timeout=TIMEOUT)
        if r.status_code >= 400:
            raise RuntimeError(f"{funcao} respondeu {r.status_code}: {r.text[:300]}")
        return r.json()

    def reservar(self, ficha_id):
        """{'ok': True, 'token', 'ficha'} ou {'ok': False, 'motivo', 'mensagem'} (ja enviada, em envio...)."""
        return self._chamar("crm_ficha_vios_reservar_robo", {"p_ficha_id": str(ficha_id), "p_nome": "Robo Mac mini"})

    def registrar(self, ficha, token, ok, cliente_id=None, cliente_novo=None, mensagem=""):
        """Grava o desfecho com o token da reserva (vira evento na linha do tempo do negocio)."""
        self._chamar("crm_ficha_vios_registrar_envio", {
            "p_ficha_id": str(ficha["id"]), "p_token": token, "p_ok": bool(ok),
            "p_vios_cliente_id": str(cliente_id) if cliente_id else None,
            "p_cliente_novo": cliente_novo, "p_mensagem": (mensagem or "")[:500]})
        return True
