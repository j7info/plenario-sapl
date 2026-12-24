#!/bin/sh
# Laboratório com Debian já preparado. A TI provisiona os dados de cada VM.
set -eu
case "${1:-}" in
  central)
    test "$(hostname)" = "$(cat "$HOME/.config/plenario/hostname")"
    test "$(id -u)" != 0
    exec sh "$HOME/central/infra/instalar"
    ;;
  terminal)
    test "$(hostname)" = "$(cat /etc/plenario/hostname)"
    test "$(id -u)" = 0
    exec sh /opt/plenario-terminal/infra/instalar
    ;;
  *)
    echo 'Uso no laboratório: sh instalar.sh central | terminal' >&2
    exit 2
    ;;
esac
