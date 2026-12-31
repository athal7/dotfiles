#!/usr/bin/env bash
# Behavioral checks for the OMP/AoE render results that a `chezmoi diff` cannot
# judge: cross-file derivations (packages.yaml → externals → config), values
# computed from other data, and generated scripts' runtime behavior.
# Plain template literals are intentionally not asserted here — review those in
# the `chezmoi diff` that `chezmoi-deploy` prints before it applies.
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
WORK="$(mktemp -d "${TMPDIR:-/tmp}/omp-models-test.XXXXXX")"
trap 'rm -rf "$WORK"' EXIT INT TERM

pass=0
fail=0
ok() { printf '  ok   %s\n' "$1"; pass=$((pass + 1)); }
bad() { printf '  FAIL %s\n' "$1"; fail=$((fail + 1)); }
check() { if [ "$2" = "$3" ]; then ok "$1 ($2)"; else bad "$1 (want '$3' got '$2')"; fi; }

DATA="$WORK/local.yaml"
MCP="$WORK/mcp.json"
EMPTY_MCP="$WORK/empty-mcp.json"
CONFIG="$WORK/config.yml"
EXTERNAL="$WORK/external.toml"
AOE="$WORK/aoe.toml"
ZSHENV="$WORK/zshenv"
PI_SETTINGS="$WORK/pi-settings.json"
PI_MODELS="$WORK/pi-models.json"
PI_AUTH="$WORK/pi-auth.json"
PI_MCP="$WORK/pi-mcp.json"
OPENCODE="$WORK/opencode.json"
AGENT_DIR="$WORK/agent"
BIN="$WORK/bin"
mkdir -p "$BIN"
cat > "$BIN/security" <<'EOF'
#!/usr/bin/env bash
exit 44
EOF
chmod +x "$BIN/security"
cat > "$BIN/spacelift-mcp-url" <<'EOF'
#!/usr/bin/env bash
printf '%s\n' 'https://spacelift.example.test/mcp'
EOF
chmod +x "$BIN/spacelift-mcp-url"
cp "$REPO_ROOT/local.yaml.example" "$DATA"
PATH="$BIN:$PATH" chezmoi cat -S "$REPO_ROOT" --override-data-file "$DATA" "$HOME/.config/omp/agent/mcp.json" > "$EMPTY_MCP"
yq -i '
  .runlayer.bigquery_mcp_url = "https://bigquery.example.test/mcp" |
  .runlayer.pagerduty_mcp_url = "https://pagerduty.example.test/mcp" |
  .orgs.your-personal-org.automated_review.bot_login = "CodeRabbitAI[bot]" |
  .omp_model_roles.smol = "test-provider/test-smol" |
  .pi_agent.model = "openai-compatible:test-model" |
  .pi_agent.openai_base_url = "https://otari.example.test/api/v1" |
  .pi_agent.openai_api_key = "otari-free-test" |
  .pi_agent.paid_token = "otari-paid-test"
' "$DATA"
PATH="$BIN:$PATH" chezmoi cat -S "$REPO_ROOT" --override-data-file "$DATA" "$HOME/.config/omp/agent/config.yml" > "$CONFIG"
chezmoi cat -S "$REPO_ROOT" --override-data-file "$DATA" "$HOME/.config/agent-of-empires/config.toml" > "$AOE"
chezmoi cat -S "$REPO_ROOT" --override-data-file "$DATA" "$HOME/.zshenv" > "$ZSHENV"
chezmoi cat -S "$REPO_ROOT" --override-data-file "$DATA" "$HOME/.pi/agent/settings.json" > "$PI_SETTINGS"
chezmoi cat -S "$REPO_ROOT" --override-data-file "$DATA" "$HOME/.pi/agent/models.json" > "$PI_MODELS"
chezmoi cat -S "$REPO_ROOT" --override-data-file "$DATA" "$HOME/.pi/agent/auth.json" > "$PI_AUTH"
PATH="$BIN:$PATH" chezmoi cat -S "$REPO_ROOT" --override-data-file "$DATA" "$HOME/.config/omp/agent/mcp.json" > "$MCP"
PATH="$BIN:$PATH" chezmoi cat -S "$REPO_ROOT" --override-data-file "$DATA" "$HOME/.pi/agent/mcp.json" > "$PI_MCP"
chezmoi cat -S "$REPO_ROOT" --override-data-file "$DATA" "$HOME/.config/opencode/opencode.json" > "$OPENCODE"
PLUGIN_INSTALL="$WORK/plugins-aoe.sh"
chezmoi execute-template -S "$REPO_ROOT" --override-data-file "$DATA" --file "$REPO_ROOT/.chezmoiscripts/run_onchange_after_plugins-aoe.sh.tmpl" > "$PLUGIN_INSTALL"
chezmoi execute-template -S "$REPO_ROOT" --override-data-file "$DATA" --file "$REPO_ROOT/.chezmoiexternal.toml.tmpl" > "$EXTERNAL"
extension_external="$(yq -p=toml -o=json '.' "$EXTERNAL")"

# Model roles are private machine data, not template content. Absence cannot be
# asserted from a machine that has its own local.yaml (`--override-data-file`
# merges with it), so the template itself is checked for shipped model names.
check "renders OMP model roles from private local data" "$(yq -r '.modelRoles.smol' "$CONFIG")" "test-provider/test-smol"
check "keeps model names out of the public OMP template" "$(grep -Ec 'gpt-|claude-|sonnet' "$REPO_ROOT/dot_config/omp/agent/config.yml.tmpl" || true)" 0
check "verifies the pinned OMP download by checksum" "$(jq -r '.[".local/bin/omp"].checksum.sha256 | length' <<< "$extension_external")" 64
check "marks the pinned OMP download executable" "$(jq -r '.[".local/bin/omp"].executable' <<< "$extension_external")" true
check "stops downloading the OMP extension beside the plugin that ships it" "$(jq -r 'has(".local/share/omp/extensions/agent-of-empires.ts")' <<< "$extension_external")" false
check "loads no OMP extension from config when local data names none" "$(yq -c '.extensions' "$CONFIG")" "[]"

if bash -n "$PLUGIN_INSTALL"; then
  plugin_install_valid=true
else
  plugin_install_valid=false
fi
check "renders the configured AoE plugin installer" "$plugin_install_valid" true

MOCK_HOME="$WORK/mock-home"
mkdir -p "$MOCK_HOME/.config/agent-of-empires/plugins/agent-of-empires.github"
mkdir -p "$MOCK_HOME/.config/agent-of-empires/plugins/agent-of-empires.omp/omp-extension"
cat > "$MOCK_HOME/.config/agent-of-empires/config.toml" <<'EOF'
[plugins."agent-of-empires.github".settings]
ignored_commenters = "ReviewBot[bot], CODERABBITAI"
EOF
HOME="$MOCK_HOME" chezmoi cat -S "$REPO_ROOT" --override-data-file "$DATA" "$MOCK_HOME/.config/agent-of-empires/config.toml" > "$WORK/custom-aoe.toml"
check "preserves locally added commenters while normalizing and merging bot logins" "$(yq -p=toml -o=json '.' "$WORK/custom-aoe.toml" | jq -r '.plugins["agent-of-empires.github"].settings.ignored_commenters')" "chatgpt-codex-connector, codecov, coderabbitai, copilot-pull-request-reviewer, github-code-quality, reviewbot"
MOCK_BIN="$MOCK_HOME/.local/share/mise/shims"
mkdir -p "$MOCK_BIN"
cat > "$MOCK_BIN/aoe" <<'EOF'
#!/usr/bin/env bash
case "$*" in
  "plugin update "*|"plugin install "*) exit 0 ;;
  *) exit 1 ;;
esac
EOF
cat > "$MOCK_BIN/omp" <<'EOF'
#!/usr/bin/env bash
printf '%s\n' "$*" >> "$OMP_LOG"
exit 0
EOF
chmod +x "$MOCK_BIN/aoe" "$MOCK_BIN/omp"
OMP_LOG="$WORK/omp.log"
: > "$OMP_LOG"
PATH="$MOCK_BIN:$PATH" HOME="$MOCK_HOME" OMP_LOG="$OMP_LOG" bash "$PLUGIN_INSTALL"
check "links the OMP extension the paired AoE plugin ships" "$(grep -Fxc "plugin install $MOCK_HOME/.config/agent-of-empires/plugins/agent-of-empires.omp/omp-extension" "$OMP_LOG")" 1
: > "$OMP_LOG"
PATH="$MOCK_BIN:$PATH" HOME="$MOCK_HOME" OMP_LOG="$OMP_LOG" bash "$PLUGIN_INSTALL"
check "relinks the OMP extension on every sync, not just the first" "$(grep -Fxc "plugin install $MOCK_HOME/.config/agent-of-empires/plugins/agent-of-empires.omp/omp-extension" "$OMP_LOG")" 1
check "omits the retired CQ MCP server" "$(jq '.mcpServers | has("cq")' "$MCP")" false
check "renders the Firefox MCP server for Pi from mcp.yaml" "$(jq -r '.mcpServers["firefox-devtools"].command' "$PI_MCP")" "firefox-mcp-broker"
check "renders the same MCP server set for Pi and OMP" "$(jq -c '.mcpServers | keys' "$PI_MCP")" "$(jq -c '.mcpServers | keys' "$MCP")"
check "renders the Firefox MCP server for OpenCode from mcp.yaml" "$(jq -c '.mcp.servers["firefox-devtools"].command' "$OPENCODE")" '["firefox-mcp-broker"]'
check "renders the Spacelift MCP URL at apply time" "$(jq -r '.mcpServers.spacelift.url' "$MCP")" "https://spacelift.example.test/mcp"
runlayer_mcp_urls=(
  "bigquery https://bigquery.example.test/mcp"
  "pagerduty https://pagerduty.example.test/mcp"
)
for connector_and_url in "${runlayer_mcp_urls[@]}"; do
  read -r connector url <<< "$connector_and_url"
  check "renders $connector MCP entry" "$(jq --arg connector "$connector" '.mcpServers | has($connector)' "$MCP")" true
  check "renders $connector MCP URL" "$(jq -r --arg connector "$connector" '.mcpServers[$connector].url' "$MCP")" "$url"
done
check "uses the official GitHub MCP endpoint" "$(jq -r '.mcpServers.github.url' "$MCP")" "https://api.githubcopilot.com/mcp/"
check "selects the official GitHub MCP toolsets" "$(jq -r '.mcpServers.github.headers["X-MCP-Toolsets"]' "$MCP")" "context,issues,pull_requests,repos,users,actions"
expected_github_authorization="!printf 'Bearer %s' \"\$(env -u GITHUB_TOKEN -u GH_TOKEN gh auth token)\""
check "resolves the GitHub token from gh in OMP" "$(jq -r '.mcpServers.github.headers.Authorization' "$MCP")" "$expected_github_authorization"
check "passes command headers through for Pi to resolve at connect time" "$(jq -r '.mcpServers.github.headers.Authorization' "$PI_MCP")" "$expected_github_authorization"
check "resolves the Spacelift MCP URL for Pi too" "$(jq -r '.mcpServers.spacelift.url' "$PI_MCP")" "https://spacelift.example.test/mcp"
check "removes the two Runlayer GitHub connectors" "$(jq -r '[.mcpServers | has("github-orgs"), has("github-other-orgs")] | any' "$MCP")" false
rendered_runlayer_environment="$(yq -p=toml -o=json '.environment' "$AOE" | jq -r '.[]' | sort | paste -sd ' ' -)"
check "exports OMP paths, shell settings, and configured Runlayer URLs to AoE sessions" "$rendered_runlayer_environment" "CARGO_BUILD_JOBS=4 PI_CODING_AGENT_DIR=$HOME/.config/omp/agent PI_CONFIG_DIR=.config/omp RUNLAYER_BIGQUERY_MCP_URL=https://bigquery.example.test/mcp RUNLAYER_PAGERDUTY_MCP_URL=https://pagerduty.example.test/mcp SHELL=/bin/zsh XDG_DATA_HOME=$HOME/.local/share"
check "selects Otari as Pi's default provider and model" "$(jq -r '[.defaultProvider, .defaultModel] | join("/")' "$PI_SETTINGS")" "otari/test-model"
check "installs the Pi Otari package in Pi" "$(jq -r '.packages == ["npm:@mozilla-ai/pi-otari"]' "$PI_SETTINGS")" true
check "keeps Pi's model selection in private models.json data" "$(jq -r '[.providers.otari.api, .providers.otari.baseUrl, .providers.otari.models[0].id] | join(" ")' "$PI_MODELS")" "openai-completions https://otari.example.test/api/v1 test-model"
check "lists the paid Otari model in Pi models.json" "$(jq -r '[.providers.otari.models[].id] | index("deepseek/deepseek-v4.1-flash-1214") != null' "$PI_MODELS")" true
check "prices the paid Otari model from the catalog" "$(jq -r '.providers.otari.models[] | select(.id=="deepseek/deepseek-v4.1-flash-1214") | [.cost.input, .cost.output, .contextWindow] | @tsv' "$PI_MODELS")" $'0.098\t0.294\t1048576'
check "keeps the personal and work Otari keys in Pi's auth store" "$(jq -r '[.otari.key, .["otari-work"].key] | join("/")' "$PI_AUTH")" "otari-free-test/otari-paid-test"
check "enables codemode in Pi settings" "$(jq -r '.defaultTools | index("+codemode") != null' "$PI_SETTINGS")" true
if bash -n "$ZSHENV"; then zshenv_valid=true; else zshenv_valid=false; fi
check "renders a valid shell environment" "$zshenv_valid" true
rendered_runlayer_shell_variables="$(grep '^export RUNLAYER_.*_MCP_URL=' "$ZSHENV" | cut -d= -f1 | sort | paste -sd ' ' -)"
check "exports only configured Runlayer MCP URLs to shell sessions" "$rendered_runlayer_shell_variables" "export RUNLAYER_BIGQUERY_MCP_URL export RUNLAYER_PAGERDUTY_MCP_URL"

mkdir -p "$AGENT_DIR"
cp "$CONFIG" "$AGENT_DIR/config.yml"
auto_resume="$(PI_CODING_AGENT_DIR="$AGENT_DIR" omp config get autoResume --json | jq -r '.value')"
check "OMP accepts disabled automatic resume" "$auto_resume" false

printf '\n== summary: %s passed, %s failed ==\n' "$pass" "$fail"
[ "$fail" -eq 0 ]
