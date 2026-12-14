# -*- coding: utf-8 -*-
import datetime as dt
from urllib.parse import urlencode

import pytest

from processo_avulso import formatos as F

FICHA = {"id": "3f2a9c10-aaaa-bbbb-cccc-000000000000", "negocio_id": "n1",
         "produto_nome": "Processo Avulso Cível", "valor": 1500, "nome": "ACME COMÉRCIO LTDA",
         "documento": "11222333000181", "prazo": "2026-12-20", "tentativas": 0,
         "negocios": {"status": "ganho", "excluido_em": None}}


def test_formatos_basicos():
    assert F.doc_formatado("11222333000181") == "11.222.333/0001-81"
    assert F.doc_formatado("52998224725") == "529.982.247-25"
    assert F.valor_br(1234567.5) == "1.234.567,50"
    assert F.data_br("2026-01-05") == "05/01/2026"
    assert F.tipo_documento("52998224725") == ("cpf", None)
    assert F.tipo_documento("123") == (None, "documento com 3 digito(s)")


def test_descricao_leva_dados_da_ficha_e_id_curto():
    d = F.descricao_tarefa(FICHA)
    assert d == ("Processo Avulso Cível - ganho no CRM | Cliente: ACME COMÉRCIO LTDA | "
                 "CNPJ: 11.222.333/0001-81 | Valor: R$ 1.500,00 | Prazo: 20/12/2026 | Ficha do Vios 3f2a9c10")


def test_payload_tarefa_tem_todos_os_campos_decididos():
    p = dict(F.payload_tarefa("19575", FICHA))
    assert p["form[tipo_tarefa_id]"] == "22"          # AVISO
    assert p["usuarios[]"] == "3"                     # TAYSE PONTES
    assert p["form[data_prevista]"] == "20/12/2026"   # prazo da ficha, sem hora
    assert p["form[ext_chave]"] == "clientes_id" and p["form[ext_id]"] == "19575"
    assert p["form[flag_conclusao]"] == "0" and p["form[grupos_id]"] == "0"
    assert "pag" not in p                             # pag so na URL
    assert "pag=sys/tarefas/tarefas.php" in F.url_tarefa("19575")


def test_payload_cliente_pf_e_pj():
    pj = dict(F.payload_cliente(FICHA))
    assert pj["form[clientes_tipos_id]"] == "2" and pj["form[cpfcnpj]"] == "11222333000181"
    assert pj["form[escritorios_id]"] == "1" and pj["uf"] == "CE"
    pf = dict(F.payload_cliente({**FICHA, "documento": "529.982.247-25", "nome": "  Maria  "}))
    assert pf["form[clientes_tipos_id]"] == "1" and pf["form[cpfcnpj]"] == "52998224725"
    assert pf["form[clientes_nome]"] == "Maria"
    with pytest.raises(ValueError):
        F.payload_cliente({**FICHA, "documento": "123"})


def test_acentos_viajam_em_latin1():
    corpo = urlencode(F.payload_cliente(FICHA), encoding="iso-8859-1")
    assert "COM%C9RCIO" in corpo        # É em ISO-8859-1, nao o par UTF-8 %C3%89


@pytest.mark.parametrize("mudanca,motivo", [
    ({"negocios": {"status": "aberto"}}, "negocio esta 'aberto' no CRM (reaberto?)"),
    ({"negocios": {"status": "ganho", "excluido_em": "2026-12-14"}}, "negocio excluido no CRM"),
    ({"documento": "123"}, "documento com 3 digito(s)"),
    ({"nome": " "}, "ficha sem nome"),
    ({"prazo": None}, "ficha sem prazo"),
])
def test_motivo_para_pular(mudanca, motivo):
    assert F.motivo_para_pular({**FICHA, **mudanca}) == motivo
    assert F.motivo_para_pular(FICHA) is None


def test_prazo_vencido():
    assert F.prazo_vencido(FICHA, hoje=dt.date(2026, 12, 21)) is True
    assert F.prazo_vencido(FICHA, hoje=dt.date(2026, 12, 20)) is False


def test_descricao_e_corpo_iguais_aos_da_edge_function_do_crm():
    """Mesmo exemplo de supabase/functions/vios-ficha-avulso/regras_test.ts (repo do CRM).
    Os dois remetentes tem de escrever a MESMA tarefa: e a descricao que faz o Vios
    barrar a segunda se a mesma ficha for mandada duas vezes."""
    from urllib.parse import urlencode
    f = {"id": "85dace16-1f17-4936-82c3-d07f1c08c0a6", "produto_nome": "Processo Avulso Cível",
         "nome": "JOÃO DA SILVA", "documento": "11222333000181", "valor": 1234.5, "prazo": "2026-12-15"}
    assert F.descricao_tarefa(f) == ("Processo Avulso Cível - ganho no CRM | Cliente: JOÃO DA SILVA | "
                                     "CNPJ: 11.222.333/0001-81 | Valor: R$ 1.234,50 | Prazo: 15/12/2026 | "
                                     "Ficha do Vios 85dace16")
    corpo = urlencode(F.payload_tarefa("19575", f), encoding="iso-8859-1", errors="xmlcharrefreplace")
    assert "form%5Btarefas_nome%5D=Processo+Avulso+C%EDvel+-+ganho+no+CRM+%7C+Cliente%3A+JO%C3O+DA+SILVA" in corpo
