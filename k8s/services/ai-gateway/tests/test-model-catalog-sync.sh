#!/bin/sh
# Regression test for model-catalog-sync.sh:
# Auto contains only eligible free models, excludes retired IDs, and never falls back to paid models.
set -eu

ROOT=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
TMP=$(mktemp -d)
trap 'rm -rf "$TMP"' EXIT HUP INT TERM
mkdir -p "$TMP/bin" "$TMP/generated"

cat > "$TMP/bin/psql" <<'PSQL'
#!/bin/sh
cat <<'ROWS'
Google Gemini|google||gemini-2.5-flash-lite|true
Google Gemini|google||gemini-3.5-flash-lite|true
Google Gemini|google||gemini-3.5-flash|true
Google Gemini|google||gemini-2.5-pro|false
OpenRouter|custom|https://openrouter.ai/api/v1|meta-llama/llama-3.3-70b-instruct:free|true
OpenAI|openai|https://api.openai.com/v1|gpt-4.1|false
Anthropic|anthropic||claude-haiku-5-5|false
ROWS
PSQL
chmod +x "$TMP/bin/psql"

PATH="$TMP/bin:$PATH" AI_DATABASE_URL="postgresql+asyncpg://test:test@localhost/test" \
  GENERATED_DIR="$TMP/generated" ANTHROPIC_KEY_COUNT=1 \
  sh "$ROOT/model-catalog-sync.sh"

CONFIG="$TMP/generated/config.yaml"
test -s "$CONFIG"

# Paid models remain individually addressable, but never enter Auto.
grep -Fq "model_name: 'Google Gemini:gemini-2.5-pro'" "$CONFIG"
grep -Fq "model_name: 'OpenAI:gpt-4.1'" "$CONFIG"

# Provider-confirmed retired model must be absent from the whole generated catalog.
if grep -Fq "gemini-2.5-flash-lite" "$CONFIG"; then
  echo "FAIL: retired Gemini model remains in generated config" >&2
  exit 1
fi

AUTO_BLOCK="$TMP/auto.yaml"
awk "/model_name: 'auto'/{inside=1} inside && /router_settings:/{inside=0} inside" "$CONFIG" > "$AUTO_BLOCK"

grep -Fq "model: 'gemini/gemini-3.5-flash-lite'" "$AUTO_BLOCK"
if grep -Eq "gemini-3.5-flash'|llama-3.3-70b" "$AUTO_BLOCK"; then
  echo "FAIL: unapproved Gemini or third-party free model entered Auto" >&2
  exit 1
fi
auto_count=$(grep -c "^  - model_name:" "$AUTO_BLOCK")
test "$auto_count" -eq 1
if grep -Eq "gemini-2.5-pro|gpt-4\\.1|claude-haiku" "$AUTO_BLOCK"; then
  echo "FAIL: a non-free model entered the LiteLLM Auto group" >&2
  exit 1
fi

# No LiteLLM fallback may silently route Auto to paid Anthropic models.
if grep -Fq "fallbacks:" "$CONFIG"; then
  echo "FAIL: unexpected model fallback configuration" >&2
  exit 1
fi

# Anthropic's same-name deployments are intentional key-rotation entries.
anthropic_deployments=$(grep -Fc "model_name: 'Anthropic:claude-haiku-5-5'" "$CONFIG")
test "$anthropic_deployments" -eq 2
grep -Fq "api_key: os.environ/ANTHROPIC_API_KEY" "$CONFIG"
grep -Fq "api_key: os.environ/ANTHROPIC_API_KEY_1" "$CONFIG"

echo "PASS: Auto allowlists only the verified Gemini Flash-Lite model, excludes all other free/paid candidates, has no paid fallback, and Anthropic key rotation is preserved"
