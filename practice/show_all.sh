#!/bin/bash
rm -rf practice/all_levels && mkdir -p practice/all_levels
for ch in $(python3 workbench.py challenges | python3 -c "import sys, json; print(' '.join(c['challenge'] for c in json.load(sys.stdin)['catalog']))"); do
  python3 workbench.py example --challenge "$ch" --seed 11 --output "practice/all_levels/${ch}_lvl.json" && \
  python3 workbench.py solve --level "practice/all_levels/${ch}_lvl.json" --output "practice/all_levels/${ch}_run.json" && \
  python3 workbench.py replay --run "practice/all_levels/${ch}_run.json"
done
