# -*- coding: utf-8 -*-
"""Confirmacao da tarefa com uma sessao HTTP falsa (nada sai da maquina)."""
from processo_avulso.vios import Vios

FICHA = {"id": "3f2a9c10-x", "produto_nome": "Processo Avulso", "valor": 900, "nome": "ACME",
         "documento": "11222333000181", "prazo": "2026-12-20"}


class Resp:
    def __init__(self, texto="", dados=None):
        self.text, self._dados, self.status_code, self.encoding = texto, dados, 200, None

    def json(self):
        return self._dados


class SessaoFalsa:
    """GET do contador devolve a sequencia `contadores`; POST devolve `resposta_post`."""
    def __init__(self, contadores, resposta_post="", busca=None):
        self.contadores, self.resposta_post, self.busca = list(contadores), resposta_post, busca or []
        self.headers, self.posts = {}, []
        self.cookies = type("C", (), {"set": lambda *a, **k: None, "get_dict": lambda *a: {}})()

    def get(self, url, **kw):
        if "/tarefas" in url:
            return Resp(dados={"valorTotal": self.contadores.pop(0)})
        return Resp(texto=__import__("json").dumps(self.busca))

    def post(self, url, data=None, **kw):
        self.posts.append((url, data))
        return Resp(texto=self.resposta_post)


def vios(sessao):
    return Vios("usuario", "senha", sessao=sessao)


def test_tarefa_confirmada_pelo_contador():
    s = SessaoFalsa([0, 1])
    ok, msg = vios(s).criar_tarefa("19575", FICHA)
    assert ok is True and "0 -> 1" in msg
    url, corpo = s.posts[0]
    assert "ext_chave=clientes_id" in url and "pag=" not in corpo
    assert "usuarios%5B%5D=3" in corpo and "form%5Btipo_tarefa_id%5D=22" in corpo


def test_sem_subir_o_contador_nao_e_sucesso():
    ok, msg = vios(SessaoFalsa([2, 2])).criar_tarefa("19575", FICHA)
    assert ok is False and "sem confirmacao" in msg


def test_bloqueio_de_duplicata_prova_que_ja_existia():
    alerta = "viosAlert('Já existe tarefa aberta com a mesma descrição. É uma configuração do seu escritório', 'error')"
    ok, msg = vios(SessaoFalsa([1], resposta_post=alerta)).criar_tarefa("19575", FICHA)
    assert ok is True and "ja existia" in msg


def test_outra_recusa_do_vios_e_erro():
    ok, msg = vios(SessaoFalsa([1], resposta_post="viosAlert('Data invalida', 'error')")).criar_tarefa("19575", FICHA)
    assert ok is False and "Data invalida" in msg


def test_busca_por_documento_exige_os_digitos_no_fim_do_rotulo():
    s = SessaoFalsa([], busca=[{"id": "7", "descricao": "OUTRA EMPRESA - 99222333000181"},
                               {"id": "19575", "descricao": "ACME - 11.222.333/0001-81"}])
    assert vios(s).achar_cliente("11.222.333/0001-81") == ("19575", "ACME - 11.222.333/0001-81")
    assert vios(SessaoFalsa([], busca=[])).achar_cliente("11222333000181") == (None, None)
