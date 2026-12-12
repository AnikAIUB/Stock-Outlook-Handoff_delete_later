#!/bin/bash
cd -- "$(dirname -- "$0")" || exit 1

if ! command -v python3 >/dev/null 2>&1 || ! python3 -c 'import sys; sys.exit(sys.version_info < (3, 10))' >/dev/null 2>&1; then
  echo "Python 3.10 or newer is required. Install it, then reopen this launcher." >&2
  if [[ -t 0 ]]; then read -r -n 1 -p "Press any key to close…"; fi
  exit 1
fi
python3 -B App/app.py "$@"
result=$?
if [[ $result -ne 0 && -t 0 ]]; then read -r -n 1 -p "Press any key to close…"; fi
exit "$result"
