#!/usr/bin/env bash
# Stop Unity's Roslyn compiler servers (VBCSCompiler) older than 150 s (31 Oct 08:30: swap full; a server is idle once its launch has compiled, ~60 s in). Each Unity launch leaves one alive for about
# ten minutes after it exits, and with a launch every minute or two they held about 1.7 GB on 30 Oct while swap was full.
# Unity runs one at a time under the worker lock and compiles at the start of a launch, so a server this old is idle.
for p in $(pgrep -f 'VBCSCompiler.dll'); do
  e=$(ps -o etimes= -p "$p" 2>/dev/null | tr -d ' ')
  [[ -n "$e" && "$e" -gt 150 ]] && kill "$p" 2>/dev/null && echo "$(date '+%F %T') stopped $p (age ${e}s)"
done
exit 0
