# Processo Avulso → Vios — guia para assistente IA

Leia o `README.md` antes de mexer: ele descreve o processo, as decisões do escritório e o mapa do Vios.

## Regras que não se negociam

- **O Vios é produção jurídica e o robô não pode apagar.** Toda mudança roda primeiro em DRY-RUN
  (`python -m processo_avulso`). `--commit` só depois de o usuário conferir o que seria enviado.
- **Nunca** coloque credenciais (`.env`) em código, log, relatório, commit ou chat.
- Decisão de negócio (tipo de tarefa, responsável, escritório, grupo) muda **só** em `processo_avulso/config.py`,
  com a data e quem decidiu no comentário.
- Formulário do Vios: corpo em ISO-8859-1, `pag` só na URL, data `dd/mm/aaaa` sem hora, payload como lista de
  pares, todo campo do formulário decidido um a um. Sucesso só com prova (contador ou releitura), nunca por HTTP 200.
- Ledger gravado imediatamente após cada tarefa. Nunca apague `output/ledger_fichas.json`.
- `output/` tem dado de cliente (LGPD): nunca versionar.

## Testes

```bash
pip install -r requirements.txt -r requirements-dev.txt
python -m pytest -q
```

Todo comportamento novo entra com teste em `tests/` (sem rede: use as sessões falsas de `tests/test_vios.py` e
`tests/test_robo.py`).
