#!/usr/bin/env bash
# Validates every diagram and the OpenAPI file.
# Requires Node.js 20+, Python 3 and a Chrome/Chromium for Mermaid rendering.
# Set PUPPETEER_CONFIG to a puppeteer JSON config to use a specific browser.
set -euo pipefail
cd "$(dirname "$0")/.."

echo "== Markdown blocks match diagrams/*.mmd"
python3 scripts/diagrams.py check

echo "== Cross-document consistency"
python3 scripts/consistency.py

echo "== Mermaid syntax"
mkdir -p .build
for source in diagrams/*.mmd; do
  [ -e "$source" ] || continue
  npx --yes -p @mermaid-js/mermaid-cli@11 mmdc \
    ${PUPPETEER_CONFIG:+-p "$PUPPETEER_CONFIG"} \
    -i "$source" -o ".build/$(basename "${source%.mmd}").svg" -q
  echo "ok $source"
done

if [ -f api/openapi.yaml ]; then
  echo "== OpenAPI"
  npx --yes @redocly/cli@2 lint api/openapi.yaml
fi
