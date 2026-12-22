#!/usr/bin/env bash
# local-data encrypt/decrypt round-trips .chezmoidata/local.yaml through local.yaml.sops
# using a throwaway age identity (no Keychain needed when SOPS_AGE_KEY is set).
set -euo pipefail

repo="$(cd "$(dirname "$0")/.." && pwd)"
tmp="$(mktemp -d)"
trap 'rm -rf "$tmp"' EXIT

age-keygen -pq=false -o "$tmp/key" 2>/dev/null
export LOCAL_DATA_AGE_KEY="$(grep '^AGE-SECRET-KEY-' "$tmp/key")"
age-keygen -y "$tmp/key" > "$tmp/pub"
cp "$repo/.sops.yaml" "$tmp/.sops.yaml"
yq -i ".creation_rules[0].age = load_str(\"$tmp/pub\")" "$tmp/.sops.yaml"
mkdir -p "$tmp/.chezmoidata"
printf 'secret: value\nnested:\n  list: [1, 2]\n' > "$tmp/.chezmoidata/local.yaml"

"$repo/dot_local/bin/executable_local-data" encrypt "$tmp" >/dev/null
[ -s "$tmp/local.yaml.sops" ] || { echo "encrypt wrote nothing"; exit 1; }
if grep -q 'secret: value' "$tmp/local.yaml.sops"; then echo "plaintext leaked into local.yaml.sops"; exit 1; fi

rm "$tmp/.chezmoidata/local.yaml"
"$repo/dot_local/bin/executable_local-data" decrypt "$tmp" >/dev/null
yq -o=json '.' "$tmp/.chezmoidata/local.yaml" | jq -S . > "$tmp/decrypted.json"
printf 'secret: value\nnested:\n  list: [1, 2]\n' | yq -o=json '.' | jq -S . > "$tmp/expected.json"
cmp -s "$tmp/decrypted.json" "$tmp/expected.json" \
  || { echo "decrypt did not restore the data"; exit 1; }

echo "local-data: ok"
