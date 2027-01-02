#!/usr/bin/env bash
# Publish the project site's own files from a release tag, and check the live page.
#
#   scripts/site.sh publish v1.2.3   copy landing/ at the tag to gh-pages, push, wait for the live page
#   scripts/site.sh check [v1.2.3]   compare the live page with landing/index.html at the tag
#                                    (default: the newest release tag)
#
# GitHub Pages serves the gh-pages branch, which also holds the studies and their data. `publish`
# builds its commit from that branch's tree and replaces only the files named in FILES, so it
# cannot delete or change anything else there, and it never force-pushes. The files are the tag's,
# byte for byte. Steps of a release: "Releases" in AGENTS.md. Needs Python 3.11 or later.
set -euo pipefail

FILES=(README.md check_facts.py index.html)
# What check_facts.py reads of the study.
STUDY=studies/mcp-savings/study
STUDY_FILES=("$STUDY/data/analysis.json" "$STUDY/data/exploratory.json" "$STUDY/harness/mcp_savings.json")
URL="${SITE_URL:-https://pedro-angel.github.io/mcp-for-kibana}"
ATTEMPTS="${SITE_ATTEMPTS:-40}" # the Pages build and its cache can take ten minutes
DELAY="${SITE_DELAY:-20}"

die() { echo "site: $*" >&2; exit 1; }
usage() { sed -n '4,6p' "$0" | sed 's/^# *//' >&2; exit 2; }

cd "$(git rev-parse --show-toplevel)"
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT

newest_tag() {
  git ls-remote --tags --refs origin 'v*' | sed 's|.*refs/tags/||' \
    | grep -xE 'v[0-9]+\.[0-9]+\.[0-9]+' | sort -V | tail -1
}

# The tag as GitHub has it; git refuses when the local tag of that name is another one.
fetch_tag() {
  [[ $1 =~ ^v[0-9]+\.[0-9]+\.[0-9]+$ ]] || die "'$1' is not a release tag (vX.Y.Z)"
  git fetch --quiet --no-tags origin "refs/tags/$1:refs/tags/$1" || die "cannot fetch tag $1 from origin"
  git cat-file -e "$1:landing/index.html" 2>/dev/null || die "$1 has no landing/index.html: it is older than landing/"
}

live_is() {
  git show "$1:landing/index.html" > "$tmp/want.html"
  curl -fsSL --max-time 30 -H 'Cache-Control: no-cache' "$URL/index.html" -o "$tmp/live.html" \
    && cmp -s "$tmp/want.html" "$tmp/live.html"
}

publish() {
  local tag=$1 newest old tree commit file
  fetch_tag "$tag"
  newest=$(newest_tag)
  [ "$tag" = "$newest" ] || die "$tag is not the newest release ($newest): publish that one"
  git fetch --quiet --no-tags origin +refs/heads/main:refs/remotes/origin/main \
    +refs/heads/gh-pages:refs/remotes/origin/gh-pages
  git merge-base --is-ancestor "$tag^{commit}" origin/main || die "$tag is not on main"
  grep -qF "data-fact=\"version\">${tag#v}<" <(git show "$tag:landing/index.html") \
    || die "landing/index.html at $tag does not show version ${tag#v}"

  old=$(git rev-parse origin/gh-pages)
  export GIT_INDEX_FILE="$tmp/index"
  git read-tree "$old"
  for file in "${FILES[@]}"; do
    git update-index --add --cacheinfo "100644,$(git rev-parse "$tag:landing/$file"),$file"
  done
  tree=$(git write-tree)
  unset GIT_INDEX_FILE

  mkdir "$tmp/site"
  git archive "$tree" "${FILES[@]}" "${STUDY_FILES[@]}" | tar -x -C "$tmp/site"
  python3 "$tmp/site/check_facts.py" --server-repo "$PWD" || die "check_facts.py failed, nothing was pushed"

  if [ "$tree" = "$(git rev-parse "$old^{tree}")" ]; then
    echo "site: gh-pages already has the files of $tag"
  else
    commit=$(git commit-tree "$tree" -p "$old" -m "docs: publish the site of $tag" \
      -m "The files of landing/ at $tag, byte for byte." \
      -m "Refs: $(git rev-parse "$tag^{commit}")")
    git diff --stat "$old" "$commit"
    git push origin "$commit:refs/heads/gh-pages"
  fi

  for ((i = 1; i <= ATTEMPTS; i++)); do
    if live_is "$tag"; then echo "site: OK: $URL shows $tag"; return; fi
    [ "$i" -eq "$ATTEMPTS" ] || sleep "$DELAY"
  done
  die "pushed, but $URL does not show $tag yet: see the Pages build, then run 'scripts/site.sh check $tag'"
}

check() {
  local tag=${1:-$(newest_tag)}
  fetch_tag "$tag"
  live_is "$tag" || die "$URL is not landing/index.html of $tag: run 'scripts/site.sh publish $tag'"
  echo "site: OK: $URL shows $tag"
}

case "${1:-}:$#" in
  publish:2) publish "$2" ;;
  check:1) check ;;
  check:2) check "$2" ;;
  *) usage ;;
esac
