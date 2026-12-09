#!/bin/bash
for demo in demo_artifacts demo_enemies demo_patrols demo_map; do
  python3 workbench.py replay --run practice/${demo}.json
done
