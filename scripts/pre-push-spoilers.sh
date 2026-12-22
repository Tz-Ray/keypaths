#!/usr/bin/env bash
# Optional git pre-push hook: the spoiler check of docs/10 §10 M18.
#
# It runs scripts/check_spoilers.py over the commit messages each push
# would send, then over every puzzles/challenge-*/hints.json at every
# commit, and refuses the push on a leak. It is not installed
# automatically. To use it, link it as the hook of this repository:
#
#   ln -s ../../scripts/pre-push-spoilers.sh .git/hooks/pre-push
#
# or of the site's clone (by absolute path to this file). The plaintexts
# always come from this repository. KEYPATH_SPOILER_ARGS adds options
# before the mode, e.g. "--spec <design spec JSON>" before 07-12 exist.
set -uo pipefail

remote="${1:-origin}"
here="$(dirname "$(readlink -f "${BASH_SOURCE[0]}")")"
project="$(dirname "$here")"
python="$project/.venv/bin/python"
[ -x "$python" ] || python=python3
check="$project/scripts/check_spoilers.py"
repo="$(git rev-parse --show-toplevel)" || exit 2
read -r -a extra <<< "${KEYPATH_SPOILER_ARGS:-}"

status=0
while read -r _local_ref local_sha _remote_ref remote_sha; do
  [[ "$local_sha" =~ ^0+$ ]] && continue  # a deleted ref sends no commit
  if [[ "$remote_sha" =~ ^0+$ ]]; then
    revs=("$local_sha" --not "--remotes=$remote")  # a new ref: what the remote lacks
  else
    revs=("$remote_sha..$local_sha")
  fi
  "$python" "$check" --repo "$repo" "${extra[@]}" commits -- "${revs[@]}" || status=1
done
"$python" "$check" --repo "$repo" "${extra[@]}" hints || status=1
exit "$status"
