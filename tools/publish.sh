#!/usr/bin/env bash
# Publish only the explicit artifact list and deploy those same labs from main.
set -euo pipefail
cd "$(dirname "$0")/.."
[[ ${TAG:-} =~ ^v[0-9][0-9A-Za-z._-]*$ ]] && git check-ref-format "refs/tags/$TAG" || {
  echo "Supply a version such as TAG=v0.2.0" >&2
  exit 1
}
head=$(git rev-parse HEAD)
repo=$(gh repo view --json nameWithOwner --jq .nameWithOwner)
[[ -z $(git status --porcelain) && $head == "$(gh api "repos/$repo/commits/main" --jq .sha)" ]] || {
  echo "Publish from a clean checkout matching $repo main" >&2
  exit 1
}
make release
(cd dist && sha256sum -c SHA256SUMS.txt)
[[ -z $(git status --porcelain) && $head == "$(git rev-parse HEAD)" ]] || {
  echo "The working tree changed during the build" >&2
  exit 1
}
gh release create "$TAG" --repo "$repo" --target "$head" --prerelease \
  --title "W1 $TAG" --notes "Engineering preview only. Do not fabricate or flash." \
  dist/W1C-{Labs,Print,Mechanical,Hardware,Checks}.zip \
  dist/W1C-Schematic.pdf dist/SHA256SUMS.txt
gh workflow run pages.yml --repo "$repo" --ref main -f "tag=$TAG"
