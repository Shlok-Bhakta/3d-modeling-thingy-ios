#!/bin/sh
# SPDX-FileCopyrightText: 2026 Blender Authors
# SPDX-License-Identifier: GPL-2.0-or-later
#
# Build the site and publish it to the gh-pages branch, which GitHub Pages serves when its
# source is "Deploy from a branch". Use this while GitHub Actions is unavailable for the
# repository. The branch's older preview folders (devblender/, pr/) are kept.
set -eu

site_dir=$(cd "$(dirname "$0")" && pwd)
repository=$(git -C "$site_dir" rev-parse --show-toplevel)
remote=${1:-origin}
source_commit=$(git -C "$repository" rev-parse --short HEAD)

cd "$site_dir"
bun install --frozen-lockfile
bun run build

worktree=$(mktemp -d "${TMPDIR:-/tmp}/docs-pages.XXXXXX")
cleanup() {
  git -C "$repository" worktree remove --force "$worktree" 2>/dev/null || true
}
trap cleanup EXIT

git -C "$repository" fetch "$remote" gh-pages
git -C "$repository" worktree add --detach "$worktree" "$remote/gh-pages"
# Compare contents. The search index entry can keep its size and time while pointing elsewhere.
rsync -a --checksum --delete --exclude .git --exclude devblender/ --exclude pr/ \
  "$site_dir/dist/" "$worktree/"
touch "$worktree/.nojekyll"

cd "$worktree"
git add -A
if git diff --cached --quiet; then
  echo "gh-pages already matches the docs at $source_commit"
  exit 0
fi
git commit -q -m "docs: publish site from $source_commit"
git push "$remote" HEAD:gh-pages
