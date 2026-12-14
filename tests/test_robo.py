# -*- coding: utf-8 -*-
"""A rodada com Vios e CRM falsos: nada sai da maquina."""
import datetime as dt

from processo_avulso.robo import processar, relatorio
from processo_avulso.vios import ErroVios, Vios

HOJE = dt.date(2026, 12, 14)


def ficha(i="aaaaaaaa-0000", doc="11222333000181", **extra):
    base = {"id": i, "negocio_id": "neg-" + i, "produto_nome": "Processo Avulso", "valor": 900,
            "nome": "ACME LTDA", "documento": doc, "prazo": "2026-12-20", "tentativas": 0,
            "negocios": {"status": "ganho", "excluido_em": None}}
    base.update(extra)
    return base


class ViosFalso:
    def __init__(self, existentes=None, tarefa_ok=True, explode=None):
        self.existentes = dict(existentes or {})      # documento -> id
        self.tarefa_ok = tarefa_ok
        self.explode = explode
        self.cadastrados, self.tarefas = [], []

    def achar_cliente(self, doc):
        if self.explode:
            raise self.explode
        cid = self.existentes.get(doc)
        return (cid, f"CLIENTE {doc}") if cid else (None, None)

    def cadastrar_cliente(self, f):
        cid = str(900 + len(self.cadastrados))
        self.cadastrados.append(f["documento"])
        self.existentes[f["documento"]] = cid
        return cid, "NOVO"

    def criar_tarefa(self, cid, f):
        self.tarefas.append((cid, f["id"]))
        return (True, "tarefa criada") if self.tarefa_ok else (False, "Vios recusou a tarefa: x")


class AtlasFalso:
    """CRM falso: reserva (como a migracao 030) e guarda os desfechos."""
    def __init__(self, recusa=None):
        self.desfechos, self.reservas, self.tokens = [], [], []
        self.recusa = recusa or {}        # ficha_id -> resposta de reserva recusada

    def reservar(self, ficha_id):
        self.reservas.append(ficha_id)
        if ficha_id in self.recusa:
            return self.recusa[ficha_id]
        return {"ok": True, "token": "tok-" + ficha_id}

    def registrar(self, f, token, ok, cliente_id=None, cliente_novo=None, mensagem=""):
        assert token == "tok-" + f["id"], "desfecho sem o token da reserva"
        self.tokens.append(token)
        self.desfechos.append((f["id"], ok, cliente_id, None if ok else mensagem))
        return True


def rodar(fichas, vios, commit=True, ledger=None, atlas=None):
    atlas, salvos = atlas or AtlasFalso(), []
    ledger = {} if ledger is None else ledger
    res = processar(fichas, vios, atlas, commit, ledger, salvar=lambda l: salvos.append(dict(l)),
                    hoje=HOJE, log=lambda *_: None)
    return res, atlas, ledger, salvos


def test_dry_run_nao_grava_nada():
    v = ViosFalso()
    res, atlas, ledger, salvos = rodar([ficha()], v, commit=False)
    assert v.cadastrados == [] and v.tarefas == [] and atlas.desfechos == [] and salvos == []
    assert atlas.reservas == [], "dry-run nao reserva (nao muda nada no CRM)"
    assert res[0]["msg"] == "dry-run: cadastraria o cliente"


def test_cliente_existente_recebe_a_tarefa_sem_cadastro_novo():
    v = ViosFalso(existentes={"11222333000181": "19575"})
    res, atlas, ledger, _ = rodar([ficha()], v)
    assert v.cadastrados == [] and v.tarefas == [("19575", "aaaaaaaa-0000")]
    assert atlas.desfechos == [("aaaaaaaa-0000", True, "19575", None)]
    assert ledger["aaaaaaaa-0000"]["cliente_id"] == "19575"


def test_cliente_novo_e_cadastrado_pelo_documento_da_ficha():
    v = ViosFalso()
    res, atlas, ledger, salvos = rodar([ficha(doc="52998224725")], v)
    assert v.cadastrados == ["52998224725"] and v.tarefas == [("900", "aaaaaaaa-0000")]
    assert res[0]["ok"] is True and len(salvos) == 1


def test_ledger_barra_o_reenvio():
    v = ViosFalso(existentes={"11222333000181": "19575"})
    ledger = {"aaaaaaaa-0000": {"cliente_id": "19575"}}
    res, atlas, _, salvos = rodar([ficha()], v, ledger=ledger)
    assert v.tarefas == [] and salvos == []
    assert res[0]["msg"] == "ja enviada antes (ledger)"
    assert atlas.desfechos == [("aaaaaaaa-0000", True, "19575", None)]


def test_negocio_reaberto_e_pulado_sem_tocar_no_vios():
    v = ViosFalso()
    res, atlas, _, _ = rodar([ficha(negocios={"status": "aberto"})], v)
    assert v.tarefas == [] and atlas.desfechos == []
    assert res[0]["ok"] is None and res[0]["msg"].startswith("pulada")


def test_erro_vira_desfecho_de_erro_e_a_rodada_continua():
    v = ViosFalso(existentes={"11222333000181": "19575", "52998224725": "20000"}, tarefa_ok=False)
    res, atlas, ledger, salvos = rodar([ficha(), ficha(i="bbbbbbbb-0000", doc="52998224725")], v)
    assert [r["ok"] for r in res] == [False, False]
    assert ledger == {} and salvos == []
    assert atlas.desfechos[0][1] is False and "recusou" in atlas.desfechos[0][3]


def test_excecao_de_rede_nao_herda_cliente_da_ficha_anterior():
    v = ViosFalso(existentes={"11222333000181": "19575"})
    res, _, _, _ = rodar([ficha()], v)
    v.explode = ErroVios("timeout")
    res2, atlas, _, _ = rodar([ficha(i="bbbbbbbb-0000")], v)
    assert res2[0]["ok"] is False and res2[0]["cliente"] is None


def test_prazo_vencido_e_avisado():
    v = ViosFalso(existentes={"11222333000181": "19575"})
    res, _, _, _ = rodar([ficha(prazo="2026-12-10")], v)
    assert res[0]["ok"] is True and "prazo ja vencido" in res[0]["msg"]


def test_relatorio_resume_a_rodada():
    v = ViosFalso(existentes={"11222333000181": "19575"})
    res, _, _, _ = rodar([ficha(), ficha(i="cccccccc-0000", negocios={"status": "perdido"})], v)
    txt = relatorio(res, "COMMIT", esgotadas=[{"id": "dddddddd-1", "nome": "X", "erro_envio": "e"}],
                    agora=dt.datetime(2026, 12, 14, 23, 55))
    assert "**2** ficha(s) · **1** ok · **0** com erro · **1** pulada(s)" in txt
    assert "pararam de ser tentadas" in txt


def test_erro_do_vios_e_bloqueio_de_duplicata():
    assert Vios.erro_na_resposta("x viosAlert('CPF invalido', 'error')") == "CPF invalido"
    assert Vios.erro_na_resposta("<html>ok</html>") is None


def test_ficha_sendo_enviada_pela_tela_e_pulada_sem_tocar_no_vios():
    """Migracao 030: o CRM ja manda na hora; o robo nunca manda a mesma ficha junto."""
    atlas = AtlasFalso(recusa={"aaaaaaaa-0000": {"ok": False, "motivo": "em_envio",
                                                 "mensagem": "Esta ficha ja esta sendo enviada ao Vios"}})
    v = ViosFalso(existentes={"11222333000181": "19575"})
    res, atlas, ledger, salvos = rodar([ficha()], v, atlas=atlas)
    assert v.tarefas == [] and v.cadastrados == [] and atlas.desfechos == [] and salvos == []
    assert res[0]["ok"] is None and "sendo enviada" in res[0]["msg"]


def test_desfecho_sempre_com_o_token_da_reserva():
    v = ViosFalso(existentes={"11222333000181": "19575"})
    _, atlas, _, _ = rodar([ficha(), ficha(i="bbbbbbbb-0000", doc="52998224725")], v)
    assert atlas.reservas == ["aaaaaaaa-0000", "bbbbbbbb-0000"]
    assert atlas.tokens == ["tok-aaaaaaaa-0000", "tok-bbbbbbbb-0000"]


def test_negocio_reaberto_nem_reserva():
    v = ViosFalso()
    _, atlas, _, _ = rodar([ficha(negocios={"status": "aberto"})], v)
    assert atlas.reservas == []
