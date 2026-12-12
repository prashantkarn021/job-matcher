#!/bin/sh
# docker run IMAGE            -> start the website (collects jobs first if there is no database yet)
# docker run IMAGE collect    -> collect jobs (you can add --full or --if-needed)
# docker run IMAGE <command>  -> run any other command
set -e

case "$1" in
  web)
    if [ ! -f "$JOBMATCHER_DB" ]; then
      echo "No job database found. Collecting jobs first (this takes a few minutes)..."
      python -m collector.cli
    fi
    exec python -m web.app
    ;;
  collect)
    shift
    exec python -m collector.cli "$@"
    ;;
  *)
    exec "$@"
    ;;
esac
