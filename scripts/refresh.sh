#!/bin/bash
set -euo pipefail
repo=flora535/kdbx-ai
meta="$RUNNER_TEMP/release.json"
public_api() {
    curl -qfsS --retry 3 "https://api.github.com/repos/$repo/$1"
}
public_api "releases/latest" > "$meta"
read -r version digest < <(python3 -B -c 'import json,sys
sys.path.insert(0,"scripts")
from update_formula import release_info
print(*release_info(json.load(sys.stdin)))' < "$meta")
formula=Formula/kdbx-ai.rb
if grep -Fxq "  version \"$version\"" "$formula" && grep -Fxq "  sha256 \"$digest\"" "$formula" && [[ "$GITHUB_EVENT_NAME" == schedule ]]; then
    exit 0
fi
if ! grep -Fxq "  version \"$version\"" "$formula"; then
    # Match the public release to a successful production approval on the same commit.
    run=$(python3 -c 'import json,re,sys
print(re.search(r"\[Release checks\]\(https://github\.com/flora535/kdbx-ai/actions/runs/([0-9]+)\)",json.load(sys.stdin)["body"])[1])' < "$meta")
    sha=$(public_api "git/ref/tags/v$version" | jq -r .object.sha)
    public_api "actions/runs/$run" | jq -e --arg sha "$sha" '
      .conclusion=="success" and .head_sha==$sha and .head_branch=="main" and
      .event=="workflow_dispatch" and .path==".github/workflows/cloud-release.yml"' >/dev/null
    public_api "actions/runs/$run/jobs" | jq -e --arg job "Approve v$version for production" '
      any(.jobs[]; .name==$job and .conclusion=="success")' >/dev/null
fi
archive="$RUNNER_TEMP/kdbx-ai-$version-macos-arm64.tar.gz"
curl -qfsSL --retry 3 --max-filesize 104857600 --proto '=https' --proto-redir '=https' \
  "https://github.com/$repo/releases/download/v$version/${archive##*/}" -o "$archive"
python3 -B scripts/update_formula.py "$meta" "$archive" "$formula"
ruby -c "$formula"
echo "version=$version" >> "$GITHUB_OUTPUT"
echo "digest=$(shasum -a 256 "$formula" | cut -d' ' -f1)" >> "$GITHUB_OUTPUT"
if ! git diff --quiet -- "$formula"; then echo "changed=true" >> "$GITHUB_OUTPUT"; fi
