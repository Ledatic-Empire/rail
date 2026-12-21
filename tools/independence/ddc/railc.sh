#!/bin/bash
# railc.sh MAIN.rail OUT [ROOT]: translate a Rail program to C (rail2c.py) and build it with clang.
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
src="$1"; out="$2"; root="${3:-.}"
python3 "$here/rail2c.py" "$src" "$out.c" --root "$root"
links=()
while IFS= read -r l; do [ -n "$l" ] && links+=("$l"); done < "$out.c.links"
clang -O2 -w -fno-strict-aliasing -I"$here" -o "$out" "$out.c" "$here/rt.c" ${links[@]+"${links[@]}"}
