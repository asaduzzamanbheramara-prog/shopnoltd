#!/bin/sh
# Generates the LiteLLM config from the ai_providers / ai_models tables.
# - Anthropic: one deployment per API key (ANTHROPIC_API_KEY + _1.._N) => key rotation
# - "auto" group: a hard-coded, first-party-reviewed free-model allowlist AND DB free_tier=true
# - Auto never falls back to paid models; agent-level failover must honor catalog eligibility.
# - Project/account quota eligibility is an operational prerequisite, not inferable from this catalog.
# - Unknown providers are skipped with a warning instead of failing the pod
set -eu

: "${AI_DATABASE_URL:?AI_DATABASE_URL is required}"

# ai-platform stores an async SQLAlchemy URL; psql needs a plain PostgreSQL URL.
PSQL_DATABASE_URL="$(printf '%s' "$AI_DATABASE_URL" | sed 's/^postgresql+asyncpg:/postgresql:/')"
ANTHROPIC_KEY_COUNT="${ANTHROPIC_KEY_COUNT:-5}"
# Provider-qualified IDs confirmed retired by the provider. Override via env when needed.
AUTO_EXCLUDED_MODELS="${AUTO_EXCLUDED_MODELS:-Google Gemini:gemini-2.5-flash-lite}"
# Fail closed: only this exact Gemini Developer API model is approved for no-cost Auto.
# DB free_tier metadata alone is never sufficient; do not make this list env-overridable.
AUTO_ALLOWED_MODELS=" Google Gemini:gemini-3.5-flash-lite "

generated_dir="${GENERATED_DIR:-/generated}"
mkdir -p "$generated_dir"
out="$generated_dir/config.yaml"
body="$generated_dir/body.yaml"
auto="$generated_dir/auto.yaml"
rows_file="$generated_dir/rows.txt"
: > "$body"
: > "$auto"

psql "$PSQL_DATABASE_URL" -AtF '|' -c "
  SELECT p.name, p.provider_type::text, COALESCE(p.base_url, ''), m.model_name,
         (COALESCE(m.capabilities->>'free_tier', 'false') = 'true')::text
  FROM ai_models m
  JOIN ai_providers p ON p.id = m.provider_id
  WHERE m.is_active = true
    AND p.is_active = true
  ORDER BY m.priority ASC, p.name ASC, m.model_name ASC
" > "$rows_file"

# single-quote escaping for YAML scalars
q() { printf '%s' "$1" | sed "s/'/''/g"; }

# emit <file> <alias> <upstream> <key_env> [api_base]
emit() {
  printf "  - model_name: '%s'\n    litellm_params:\n      model: '%s'\n      api_key: os.environ/%s\n" \
    "$(q "$2")" "$(q "$3")" "$4" >> "$1"
  if [ -n "${5:-}" ]; then
    printf "      api_base: '%s'\n" "$(q "$5")" >> "$1"
  fi
}

ANTHROPIC_KEYS="ANTHROPIC_API_KEY"
i=1
while [ "$i" -le "$ANTHROPIC_KEY_COUNT" ]; do
  ANTHROPIC_KEYS="$ANTHROPIC_KEYS ANTHROPIC_API_KEY_$i"
  i=$((i + 1))
done

skipped=""
while IFS='|' read -r provider ptype base_url model in_auto; do
  [ -n "$model" ] || continue

  # Do not expose provider-confirmed retired model IDs in either the catalog or Auto.
  case " $AUTO_EXCLUDED_MODELS " in
    *" $provider:$model "*)
      echo "WARN: excluding retired model: $provider:$model" >&2
      continue
      ;;
  esac

  prefix=""
  keys=""
  use_base=1

  case "$provider" in
    "Google Gemini") prefix="gemini/"; keys="GEMINI_API_KEY" ;;
    "Groq")          prefix="openai/"; keys="GROQ_API_KEY" ;;
    "OpenRouter")    prefix="openai/"; keys="OPENROUTER_API_KEY" ;;
    "Cerebras")      prefix="openai/"; keys="CEREBRAS_API_KEY" ;;
    *)
      case "$ptype" in
        anthropic) prefix="anthropic/"; keys="$ANTHROPIC_KEYS"; use_base=0 ;;
        openai)    prefix="openai/"; keys="OPENAI_API_KEY"; use_base=0 ;;
        *)
          case " $skipped " in
            *" $provider "*) ;;
            *) skipped="$skipped $provider"; echo "WARN: skipping unsupported provider: $provider" >&2 ;;
          esac
          continue
          ;;
      esac
      ;;
  esac

  alias="$provider:$model"
  upstream="$prefix$model"
  base=""
  if [ "$use_base" = "1" ]; then base="$base_url"; fi

  # Repeated aliases for Anthropic are intentional: LiteLLM treats each as a
  # separate deployment so it can rotate across the configured API keys.
  for k in $keys; do
    emit "$body" "$alias" "$upstream" "$k" "$base"
    case " $AUTO_ALLOWED_MODELS " in
      *" $alias "*)
        if [ "$in_auto" = "true" ]; then
          emit "$auto" "auto" "$upstream" "$k" "$base"
        fi
        ;;
    esac
  done
done < "$rows_file"

body_count="$(grep -c '^  - model_name:' "$body" || true)"
auto_count="$(grep -c '^  - model_name:' "$auto" || true)"
[ "$body_count" -gt 0 ] || { echo 'ERROR: no active AI models found' >&2; exit 1; }

{
  printf '%s\n' 'model_list:'
  cat "$body"
  cat "$auto"
  printf '%s\n' '' 'router_settings:' '  routing_strategy: simple-shuffle' '  num_retries: 2' '  allowed_fails: 3' '  cooldown_time: 60' '  timeout: 120'
  printf '%s\n' '' 'general_settings:' '  master_key: os.environ/LITELLM_MASTER_KEY'
} > "$out"

printf 'Generated active AI model catalog: %s entries (%s in auto group)\n' "$body_count" "$auto_count"
