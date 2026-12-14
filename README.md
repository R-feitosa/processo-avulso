# Processo Avulso → Vios

Leva o **ganho de Processo Avulso** do CRM para o **Vios Jurídico**: acha ou cadastra o cliente e abre uma **tarefa de
AVISO para a Tayse Pontes** dentro da ficha do cliente — sem processo, sem digitação.

> **Desde 14/12/2026 o envio é IMEDIATO**, no molde do RF OPS: ao dar o ganho, o CRM chama a Edge Function
> `vios-ficha-avulso` (repo `crm-rfeitosa`, `supabase/functions/vios-ficha-avulso`, migração **030**), que faz tudo
> isto na hora. **Este robô virou a rede de segurança**: pega o que ficou pendente, deu erro ou teve o envio
> interrompido. Os dois escrevem a **mesma** tarefa (descrição e campos iguais, conferidos por teste dos dois lados) e
> **nunca mandam a mesma ficha ao mesmo tempo**: quem vai enviar reserva a ficha no CRM primeiro.

## O processo, de ponta a ponta

```mermaid
flowchart LR
  A[Comercial dá GANHO<br/>no CRM] --> B{Processo Avulso<br/>no funil da Eco?}
  B -- não --> Z[Ganho segue<br/>como sempre]
  B -- sim --> C[Ficha do Vios no modal:<br/>Valor · Nome · CNPJ/CPF · Prazo]
  C --> D[(crm.negocio_ficha_vios<br/>status: pendente)]
  D --> E1[Na hora: Edge Function<br/>vios-ficha-avulso]
  D -. sobrou pendente/erro .-> E2[Rede de segurança:<br/>robô no Mac mini]
  E1 --> R[Reserva a ficha<br/>status: enviando]
  E2 --> R
  R --> F{Cliente existe no Vios<br/>pelo CNPJ/CPF?}
  F -- não --> G[Cadastra o cliente<br/>com nome + documento]
  F -- sim --> H
  G --> H[Tarefa AVISO · Tayse Pontes<br/>data = prazo da ficha]
  H --> I[Confere no contador de<br/>tarefas do cliente]
  I --> J[Ficha no CRM: enviado<br/>+ relatório da rodada]
```

| Etapa | Quem | O que acontece |
|---|---|---|
| 1. Ganho | Comercial, no CRM | Ao marcar GANHO de **Processo Avulso** (simples, Cível ou Trabalhista) no **funil da Eco** (FUNIL B2B), o modal abre a aba **Ficha do Vios**: Valor, Nome, CNPJ **ou** CPF (com dígito verificador) e Prazo. Sem a ficha completa, o ganho não confirma. |
| 2. Ficha | CRM | A ficha é gravada no negócio (**pendente**) e o CRM chama o envio **na hora**. Se a gravação falhar, o ganho permanece e o negócio mostra o botão **Preencher ficha do Vios**. |
| 3. Envio | Edge Function (na hora) ou robô (rede de segurança) | Reserva a ficha (**enviando**), procura o cliente no Vios pelo **CNPJ/CPF da ficha**; se não achar, **cadastra**; abre a **tarefa**. Falhou? A ficha fica com **erro** e o motivo; o negócio oferece **Enviar ao Vios** de novo. |
| 4. Tarefa no Vios | Tayse Pontes | Tipo **AVISO**, data = **prazo da ficha**. Descrição uma informação por linha: processo, valor, CNPJ/CPF e o código da ficha (nome e prazo já aparecem nas colunas Cliente e Data Prevista). |
| 5. Conferência | Robô | Só conta como enviada se o **contador de tarefas do cliente subir 1** (o Vios responde "200 OK" até quando não grava). Marca a ficha como **enviada** no CRM e escreve o relatório. |

## O que acontece em cada caso

| Situação | O robô faz |
|---|---|
| Cliente já existe no Vios (mesmo CNPJ/CPF) | Usa o cadastro existente e só abre a tarefa |
| Cliente não existe | Cadastra com o nome e o documento da ficha (CPF = pessoa física, CNPJ = jurídica), escritório Sobral/CE |
| Ficha já enviada antes | Não reenvia (ledger) — só acerta o status no CRM |
| Negócio reaberto, perdido ou excluído no CRM | Pula, e registra no relatório |
| Ficha incompleta (documento, nome ou prazo) | Pula, e registra no relatório |
| Prazo já vencido na hora do envio | Envia com a data da ficha e avisa no relatório que a tarefa entra atrasada |
| O Vios recusa ou não confirma | Marca **erro** na ficha (com o motivo) e tenta de novo na próxima rodada, até **3 vezes**; depois lista no relatório para conferência manual |
| O Vios barra "tarefa com a mesma descrição" | Trata como **já criada**: a descrição leva o código da ficha, então esse bloqueio só ocorre se uma rodada anterior já gravou |

## Decisões (Roneely, 14/12/2026)

- Fluxo B2B = **funil da Eco**. Por enquanto, **só Processo Avulso**.
- Documento: **CNPJ ou CPF** — "vai ter casos e casos".
- Cliente procurado pelo **CNPJ/CPF da ficha**, como nos robôs do CRM; não achou, cadastra.
- Tarefa: **AVISO** (id 22), responsável **TAYSE PONTES** (id 3), data = **prazo da ficha**.

**Premissas a confirmar:** cliente novo no escritório **Sobral/CE**; tarefa **sem grupo**; rodada de rede de
segurança às **23:40** (opcional desde o envio imediato).

## Instalação no Mac mini

```bash
mkdir -p ~/rfeitosa && cd ~/rfeitosa
git clone https://github.com/R-feitosa/processo-avulso.git
cd processo-avulso
cp .env.example .env            # preencher (levar por pen drive/rede interna, nunca por chat)
bash scripts/agendar.sh preparar
```

## Uso

```bash
bash scripts/rodar.sh                       # DRY-RUN: lê, procura o cliente, mostra o que faria. Não grava nada.
bash scripts/rodar.sh --ficha <uuid>        # uma ficha só
bash scripts/rodar.sh --commit              # grava no Vios e no CRM
bash scripts/agendar.sh ativar|desativar|status
```

Cada rodada gera `output/relatorios/relatorio_AAAA-MM-DD_HHMM_<modo>.md` e `output/logs/`. A pasta `output/` não vai
para o git (tem nome e documento de cliente — LGPD).

## Ativação — checklist

1. [ ] Migração **029** aplicada no Atlas Integrado (cria `crm.negocio_ficha_vios`) — repo `crm-rfeitosa`,
   `sql/atlas_crm/029_ficha_vios_ganho_b2b.sql`.
2. [ ] Branch `feat/ganho-b2b-ficha-vios` do CRM publicada (o formulário que gera as fichas).
3. [ ] `bash scripts/rodar.sh` (DRY-RUN) no Mac mini e conferência do que seria enviado.
4. [ ] Um `--commit` com uma ficha real; conferir no Vios acentos, responsável, data e descrição.
5. [ ] Rodar `--commit` de novo e ver a mesma ficha aparecer como **já enviada** (o ledger barrou).
6. [ ] `bash scripts/agendar.sh ativar`.

## Travas de segurança

- **DRY-RUN por padrão.** Só grava com `--commit`.
- **Ledger** (`output/ledger_fichas.json`) gravado no instante seguinte a cada tarefa: o Vios não deduplica e o perfil
  do robô não pode apagar.
- **Uma rodada por vez** (`output/.rodando`).
- **Reserva no CRM antes de tocar no Vios** (migração 030): ficha já enviada ou sendo enviada pela tela é pulada; o
  desfecho só grava com o token da reserva. Reserva abandonada vence em 10 minutos.
- **Credenciais só no `.env`**, nunca em log, relatório ou commit. O robô usa a service_role apenas na tabela das fichas.
- Corpo dos formulários em **ISO-8859-1** (padrão do Vios): nomes acentuados saem corretos.

## Mapa técnico do Vios (14/12/2026)

| Ação | Requisição |
|---|---|
| Buscar cliente por CNPJ/CPF | `GET /api/juridico/clientescpfcnpj?term=<documento>&page_limit=10` |
| Cadastrar cliente | `POST /?pag=sys/clientes/clientes.php&act=insert&close=1` |
| Abrir tarefa no cliente | `POST /index.php?pag=sys/tarefas/tarefas.php&ext_id=<id>&ext_chave=clientes_id&clientes_id=<id>&act=insert` |
| Contador de tarefas do cliente | `GET /api/pessoa/<id>/tarefas` → `valorTotal` |

Campos da tarefa: `form[tarefas_id]=0`, `form[tipo_tarefa_id]=22`, `form[data_prevista]=dd/mm/aaaa`,
`form[hora_prevista]`, `form[hora_fim]`, `form[flag_conclusao]=0`, `usuarios[]=3`, `form[grupos_id]=0`,
`form[tarefas_nome]` (descrição), `form[ext_chave]=clientes_id`, `form[ext_id]=<id>`.
Mapeado numa simulação no cliente de teste ANA LETÍCIA DA SILVA LEITÃO (19575): contador 0 → 1.

## Estrutura

```
processo_avulso/
  config.py     decisões e ids do Vios (ajuste de negócio só aqui)
  formatos.py   regras puras: formatos, descrição, payloads, quando pular
  vios.py       sessão, busca, cadastro de cliente, tarefa e conferência
  atlas.py      fichas do CRM (ler pendentes, gravar desfecho)
  robo.py       a rodada, ledger e relatório
  __main__.py   linha de comando, trava, código de saída
scripts/        rodar.sh e agendar.sh (launchd)
tests/          26 testes, sem rede (pytest)
```
