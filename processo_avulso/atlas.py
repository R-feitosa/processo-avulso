# -*- coding: utf-8 -*-
"""
Fichas do CRM no Atlas Integrado (Supabase), tabela crm.negocio_ficha_vios.

A tabela e criada pela migracao 029 do CRM (repo Rfeitosagroup/crm-rfeitosa,
sql/atlas_crm/029_ficha_vios_ganho_b2b.sql). O robo usa a service_role, que tem
SELECT e UPDATE so nessa tabela: le as fichas pendentes e grava o desfecho.
A chave vive apenas no .env do Mac mini — nunca no repositorio nem em log.
"""
import datetime as dt

import requests

from . import config as C

CAMPOS = ("id,negocio_id,produto_codigo,produto_nome,valor,nome,tipo_documento,documento,"
          "prazo,status_envio,tentativas,negocios(status,excluido_em,titulo)")
TIMEOUT = 30


class Atlas:
    def __init__(self, url, chave):
        self.base = url.rstrip("/") + "/rest/v1/negocio_ficha_vios"
        self._chave = chave

    def _cab(self, escrita=False):
        h = {"apikey": self._chave, "Authorization": f"Bearer {self._chave}", "Accept": "application/json"}
        h["Content-Profile" if escrita else "Accept-Profile"] = "crm"
        if escrita:
            h.update({"Content-Type": "application/json", "Prefer": "return=minimal"})
        return h

    def fichas_pendentes(self, ficha_id=None):
        """Pendentes (ou com erro e menos de MAX_TENTATIVAS), da mais antiga para a mais nova."""
        if ficha_id:
            params = [("select", CAMPOS), ("id", f"eq.{ficha_id}")]
        else:
            params = [("select", CAMPOS), ("status_envio", "in.(pendente,erro)"),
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

    def gravar_desfecho(self, ficha, ok, cliente_id=None, erro=None):
        agora = dt.datetime.now(dt.timezone.utc).isoformat()
        corpo = {"tentativas": int(ficha.get("tentativas") or 0) + 1, "atualizado_em": agora}
        if ok:
            corpo.update(status_envio="enviado", vios_cliente_id=str(cliente_id), enviado_em=agora, erro_envio=None)
        else:
            corpo.update(status_envio="erro", erro_envio=(erro or "")[:500])
            if cliente_id:
                corpo["vios_cliente_id"] = str(cliente_id)
        r = requests.patch(self.base, headers=self._cab(escrita=True),
                           params={"id": f"eq.{ficha['id']}"}, json=corpo, timeout=TIMEOUT)
        return r.status_code < 400
