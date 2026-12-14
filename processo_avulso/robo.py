# -*- coding: utf-8 -*-
"""
A rodada: fichas pendentes do CRM -> cliente + tarefa no Vios.

Desde a migracao 030 o CRM manda a ficha NA HORA do ganho (Edge Function
vios-ficha-avulso). Esta rodada e a rede de seguranca: pega o que ficou
pendente, deu erro ou teve a reserva abandonada.

Para cada ficha (decisoes de 14/12/2026, ver config.py):
  1. Deve ser pulada?    -> negocio excluido/reaberto, ficha incompleta.
  2. (commit) RESERVA a ficha no CRM. Ja enviada ou sendo enviada pela tela
     agora -> pula: os dois remetentes nunca mandam a mesma ficha juntos.
  3. Ja esta no ledger?  -> nao reenvia (so acerta o status no CRM).
  4. Cliente pelo CPF/CNPJ da ficha; nao achou -> cadastra.
  5. Tarefa AVISO para TAYSE PONTES, data = prazo, confirmada pelo contador.
  6. Ledger gravado NA HORA e desfecho gravado com o token da reserva.

DRY-RUN por padrao: faz login e procura o cliente (so leitura), mostra o que
enviaria e nao grava nada — nem no Vios, nem no CRM.
"""
import datetime as dt
import json
import os

from . import config as C
from . import formatos as F
from .vios import ErroVios


def carregar_ledger(arq=None):
    arq = arq or C.ARQ_LEDGER
    return json.loads(arq.read_text(encoding="utf-8")) if arq.exists() else {}


def salvar_ledger(ledger, arq=None):
    arq = arq or C.ARQ_LEDGER
    arq.parent.mkdir(parents=True, exist_ok=True)
    tmp = arq.with_suffix(".tmp")
    tmp.write_text(json.dumps(ledger, indent=2, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, arq)        # troca atomica: o ledger nunca fica pela metade


def processar(fichas, vios, atlas, commit, ledger, salvar=salvar_ledger, hoje=None, log=print):
    """Processa as fichas e devolve a lista de resultados (dicts) para o relatorio."""
    resultados = []
    for f in fichas:
        fid = str(f["id"])
        r = {"ficha": fid[:8], "nome": f.get("nome", ""), "documento": F.doc_formatado(f.get("documento")),
             "prazo": F.data_br(f["prazo"]) if f.get("prazo") else "", "cliente": None, "ok": None, "msg": ""}
        resultados.append(r)
        log(f"\n-- ficha {r['ficha']} · {r['nome']} · {r['documento']} · prazo {r['prazo']}")

        pular = F.motivo_para_pular(f)
        if pular:
            r.update(ok=None, msg=f"pulada: {pular}")
            log(f"   {r['msg']}")
            continue

        token = None
        if commit:
            try:
                reserva = atlas.reservar(fid)
            except Exception as e:
                r.update(ok=False, msg=f"reserva no CRM falhou: {e}")
                log(f"   ERRO: {r['msg']}")
                continue
            if not reserva.get("ok"):
                r.update(ok=None, msg=f"pulada: {reserva.get('mensagem') or reserva.get('motivo')}")
                log(f"   {r['msg']}")
                continue
            token = reserva["token"]

        if fid in ledger:
            r.update(ok=True, cliente=ledger[fid].get("cliente_id"), msg="ja enviada antes (ledger)")
            if commit:
                atlas.registrar(f, token, True, r["cliente"], None, r["msg"])
            log(f"   {r['msg']} — cliente {r['cliente']}")
            continue

        aviso = " (atencao: prazo ja vencido, a tarefa entra atrasada)" if F.prazo_vencido(f, hoje) else ""
        cid = None              # nunca herdar o cliente da ficha anterior
        novo = None
        try:
            cid, rotulo = vios.achar_cliente(f["documento"])
            log(f"   cliente no Vios: {('#' + cid + ' ' + rotulo) if cid else 'nao existe — sera cadastrado'}")
            if not commit:
                r.update(cliente=cid, msg=("dry-run: usaria o cliente existente" if cid
                                           else "dry-run: cadastraria o cliente") + aviso)
                log(f"   (dry-run) tarefa: {F.descricao_tarefa(f)}{aviso}")
                continue
            novo = not cid
            if not cid:
                cid, rotulo = vios.cadastrar_cliente(f)
                log(f"   cliente cadastrado: #{cid}")
            ok, msg = vios.criar_tarefa(cid, f)
        except ErroVios as e:
            ok, msg = False, str(e)
        except Exception as e:  # rede, JSON, sessao — vira erro da ficha, a rodada continua
            ok, msg = False, f"falha inesperada: {type(e).__name__}: {e}"

        r.update(ok=ok, cliente=cid, msg=msg + (aviso if ok else ""))
        log(f"   {'OK' if ok else 'ERRO'}: {r['msg']}")
        if ok:
            ledger[fid] = {"cliente_id": r["cliente"], "negocio_id": str(f.get("negocio_id")),
                           "quando": dt.datetime.now().isoformat(timespec="seconds")}
            salvar(ledger)       # NA HORA: e a trava contra tarefa duplicada
        atlas.registrar(f, token, ok, r["cliente"], novo, f"{f.get('nome', '')}: {msg} (Robo Mac mini)")
    return resultados


def relatorio(resultados, modo, esgotadas=(), agora=None):
    agora = agora or dt.datetime.now()
    ok = sum(1 for r in resultados if r["ok"] is True)
    erro = sum(1 for r in resultados if r["ok"] is False)
    pulada = sum(1 for r in resultados if r["ok"] is None and r["msg"].startswith("pulada"))
    linhas = [f"# Processo Avulso → Vios — {agora:%d/%m/%Y %H:%M} — {modo}", "",
              f"**{len(resultados)}** ficha(s) · **{ok}** ok · **{erro}** com erro · **{pulada}** pulada(s)", "",
              "| Ficha | Cliente | Documento | Prazo | Cliente no Vios | Resultado |",
              "|---|---|---|---|---|---|"]
    linhas += [f"| {r['ficha']} | {r['nome']} | {r['documento']} | {r['prazo']} | {r['cliente'] or '—'} | {r['msg']} |"
               for r in resultados]
    if esgotadas:
        linhas += ["", f"## Fichas que pararam de ser tentadas ({C.MAX_TENTATIVAS} erros) — conferir à mão", ""]
        linhas += [f"- {str(e['id'])[:8]} · {e.get('nome')} · {e.get('erro_envio')}" for e in esgotadas]
    return "\n".join(linhas) + "\n"
