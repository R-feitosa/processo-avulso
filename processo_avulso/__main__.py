# -*- coding: utf-8 -*-
"""
Uso (da raiz do repositorio):
  python -m processo_avulso                  # DRY-RUN: mostra o que faria, nao grava nada
  python -m processo_avulso --ficha <uuid>   # uma ficha so
  python -m processo_avulso --commit         # grava no Vios e no CRM

Saida: 0 = rodada sem erro · 1 = alguma ficha com erro · 2 = outra rodada em andamento
"""
import argparse
import datetime as dt
import os
import sys

from . import config as C
from .atlas import Atlas
from .robo import carregar_ledger, processar, relatorio
from .vios import Vios

TRAVA_VALIDA_HORAS = 2


def _utf8():
    for st in (sys.stdout, sys.stderr):
        try:
            st.reconfigure(encoding="utf-8")
        except Exception:
            pass


def _travar():
    """Impede duas rodadas simultaneas (agendamento + rodada manual). Uma trava
    mais velha que TRAVA_VALIDA_HORAS e de rodada que morreu: e ignorada."""
    C.PASTA_SAIDA.mkdir(parents=True, exist_ok=True)
    if C.ARQ_TRAVA.exists():
        idade = dt.datetime.now().timestamp() - C.ARQ_TRAVA.stat().st_mtime
        if idade < TRAVA_VALIDA_HORAS * 3600:
            return False
    C.ARQ_TRAVA.write_text(f"{os.getpid()} {dt.datetime.now().isoformat()}", encoding="utf-8")
    return True


def main(argv=None):
    _utf8()
    ap = argparse.ArgumentParser(prog="processo_avulso",
                                 description="Ficha do Vios (Processo Avulso do funil da Eco) -> cliente + tarefa no Vios")
    ap.add_argument("--commit", action="store_true", help="grava de verdade (sem isto: DRY-RUN)")
    ap.add_argument("--ficha", help="uuid de uma ficha so")
    args = ap.parse_args(argv)

    cfg = C.carregar_env()
    C.exigir(cfg)
    if not _travar():
        print("Outra rodada em andamento (output/.rodando). Nada feito.")
        return 2
    try:
        modo = "COMMIT" if args.commit else "DRY-RUN"
        atlas = Atlas(cfg["VIOS_SUPABASE_URL"], cfg["VIOS_SUPABASE_SERVICE_ROLE_KEY"])
        fichas = atlas.fichas_pendentes(args.ficha)
        print(f"== Processo Avulso -> Vios · {modo} · {len(fichas)} ficha(s)")
        resultados = []
        if fichas:
            vios = Vios(cfg["VIOS_EMAIL"], cfg["VIOS_PASSWORD"])
            vios.garantir_sessao()
            resultados = processar(fichas, vios, atlas, args.commit, carregar_ledger())
        texto = relatorio(resultados, modo, atlas.fichas_esgotadas())
        arq = C.PASTA_SAIDA / "relatorios" / f"relatorio_{dt.datetime.now():%Y-%m-%d_%H%M}_{modo.lower()}.md"
        arq.parent.mkdir(parents=True, exist_ok=True)
        arq.write_text(texto, encoding="utf-8")
        print(f"\nRelatorio: {arq.relative_to(C.RAIZ)}")
        return 1 if any(r["ok"] is False for r in resultados) else 0
    finally:
        C.ARQ_TRAVA.unlink(missing_ok=True)


if __name__ == "__main__":
    sys.exit(main())
