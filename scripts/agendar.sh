#!/bin/bash
# Agendamento no Mac mini (launchd), no mesmo padrão dos robôs do CRM.
#   bash scripts/agendar.sh preparar    # cria .venv, instala dependências, confere .env (não agenda)
#   bash scripts/agendar.sh ativar      # agenda a rodada diária com --commit
#   bash scripts/agendar.sh desativar   # remove o agendamento
#   bash scripts/agendar.sh status
#
# Horário: 23:40 todo dia — antes dos robôs do CRM (cível 23:50, previdenciário e
# trabalhista 23:59), para não disputarem o login do Vios. Para mudar, edite HORA/MINUTO.
# O projeto NÃO pode ficar em Documentos/Mesa/Transferências: o launchd não tem
# permissão nessas pastas e o robô falharia em silêncio. Use ~/rfeitosa/processo-avulso.
set -eu
cd "$(dirname "$0")/.."
RAIZ="$(pwd)"
ROTULO="br.com.rfeitosa.processo-avulso"
PLIST="$HOME/Library/LaunchAgents/$ROTULO.plist"
HORA=23
MINUTO=40

case "${1:-status}" in
  preparar)
    case "$RAIZ" in */Documents/*|*/Desktop/*|*/Downloads/*)
      echo "ERRO: mova o projeto para ~/rfeitosa/processo-avulso (o launchd não acessa $RAIZ)"; exit 1;; esac
    python3 -m venv .venv
    .venv/bin/pip install -q -r requirements.txt
    [ -f .env ] && echo ".env: OK" || echo ".env: FALTA — copie .env.example para .env e preencha"
    mkdir -p output
    echo "Pronto. Próximo passo: bash scripts/rodar.sh   (DRY-RUN, não grava nada)"
    ;;
  ativar)
    [ -f .env ] || { echo "ERRO: falta o .env"; exit 1; }
    [ -x .venv/bin/python ] || { echo "ERRO: rode antes: bash scripts/agendar.sh preparar"; exit 1; }
    mkdir -p "$HOME/Library/LaunchAgents"
    cat >"$PLIST" <<EOF
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
  <key>Label</key><string>$ROTULO</string>
  <key>ProgramArguments</key><array>
    <string>/bin/bash</string><string>$RAIZ/scripts/rodar.sh</string><string>--commit</string>
  </array>
  <key>StartCalendarInterval</key><dict>
    <key>Hour</key><integer>$HORA</integer><key>Minute</key><integer>$MINUTO</integer>
  </dict>
  <key>StandardOutPath</key><string>$RAIZ/output/launchd.log</string>
  <key>StandardErrorPath</key><string>$RAIZ/output/launchd.log</string>
</dict></plist>
EOF
    launchctl unload "$PLIST" 2>/dev/null || true
    launchctl load "$PLIST"
    echo "Agendado: todo dia às $HORA:$MINUTO, com --commit."
    ;;
  desativar)
    launchctl unload "$PLIST" 2>/dev/null || true
    rm -f "$PLIST"
    echo "Agendamento removido."
    ;;
  status)
    if launchctl list | grep -q "$ROTULO"; then echo "ATIVO ($PLIST)"; else echo "não agendado"; fi
    ;;
  *) echo "uso: bash scripts/agendar.sh preparar|ativar|desativar|status"; exit 1;;
esac
