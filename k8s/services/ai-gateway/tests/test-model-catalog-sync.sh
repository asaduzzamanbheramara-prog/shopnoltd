#!/bin/sh
# Regression test for model-catalog-sync.sh: Auto must contain only free-tier models.
set -eu

ROOT=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
TMP=$(mktemp -d)
trap 'rm -rf "$TMP"' EXIT HUP INT TERM
mkdir -p "$TMP/bin" "$TMP/generated"

cat > "$TMP/bin/psql" <<'PSQL'
#!/bin/sh
cat <<'ROWS'
Google Gemini|google||gemini-2.5-flash|true
Google Gemini|google||gemini-2.5-pro|false
OpenRouter|custom|https://openrouter.ai/api/v1|meta-llama/llama-3.3-70b-instruct:free|true
OpenAI|openai|https://api.openai.com/v1|gpt-4.1|false
ROWS
PSQL
chmod +x "$TMP/bin/psql"

PATH="$TMP/bin:$PATH" AI_DATABASE_URL="postgresql+asyncpg://test:test@localhost/test" \
  GENERATED_DIR="$TMP/generated" sh "$ROOT/model-catalog-sync.sh"

CONFIG="$TMP/generated/config.yaml"
test -s "$CONFIG"

# Paid/default models remain individually addressable, but never enter Auto.
grep -Fq "model_name: 'Google Gemini:gemini-2.5-pro'" "$CONFIG"
grep -Fq "model_name: 'OpenAI:gpt-4.1'" "$CONFIG"

AUTO_BLOCK="$TMP/auto.yaml"
awk "/model_name: 'auto'/{inside=1} inside && /router_settings:/{inside=0} inside" "$CONFIG" > "$AUTO_BLOCK"

grep -Fq "model: 'gemini/gemini-2.5-flash'" "$AUTO_BLOCK"
grep -Fq "model: 'openai/meta-llama/llama-3.3-70b-instruct:free'" "$AUTO_BLOCK"
if grep -Eq "gemini-2.5-pro|gpt-4\.1" "$AUTO_BLOCK"; then
  echo "FAIL: a non-free model entered the LiteLLM Auto group" >&2
  exit 1
fi

echo "PASS: LiteLLM Auto group contains only explicitly free-tier models"
