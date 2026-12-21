#!/usr/bin/env bash
# Chaos for the data platform (Kafka and Trino in platform/data/).
# The scenarios, and what each one breaks, are in chaos/scenarios.sh.
#
#   chaos/data-chaos.sh list                      show the scenarios
#   chaos/data-chaos.sh <scenario>                dry run: show the change, then undo it
#   chaos/data-chaos.sh <scenario> --yes          do it
#   chaos/data-chaos.sh random [--yes]            a random git scenario
#
# Git scenarios commit one breaking change to main and push it, as the chaos harness
# does; Argo CD then syncs it. The fix has to come back through git (a revert or a PR).
# Runtime scenarios delete a pod with kubectl; Kubernetes recovers on its own.
#
# Environment: CHAOS_NAMESPACE (default data), CHAOS_BRANCH (default main),
# CHAOS_AUTHOR (default "demo-dev <demo-dev@localhost>", the harness's identity).
set -euo pipefail

here=$(cd "$(dirname "$0")" && pwd)
repo=$(cd "$here/.." && pwd)
# shellcheck source=chaos/scenarios.sh
source "$here/scenarios.sh"

NAMESPACE=${CHAOS_NAMESPACE:-data}
BRANCH=${CHAOS_BRANCH:-main}
AUTHOR=${CHAOS_AUTHOR:-"demo-dev <demo-dev@localhost>"}

die() { echo "error: $*" >&2; exit 1; }

list() {
  echo "Git scenarios (commit + push to $BRANCH):"
  for s in "${GIT_SCENARIOS[@]}"; do
    IFS='|' read -r name _ _ msg symptom <<<"$s"
    printf '  %-15s "%s"\n  %-15s -> %s\n' "$name" "$msg" "" "$symptom"
  done
  echo "Runtime scenarios (kubectl, namespace $NAMESPACE):"
  for s in "${RUNTIME_SCENARIOS[@]}"; do
    IFS='|' read -r name what symptom <<<"$s"
    printf '  %-15s %s\n  %-15s -> %s\n' "$name" "$what" "" "$symptom"
  done
}

run_git() {
  local name file expr msg symptom confirmed=$2
  IFS='|' read -r name file expr msg symptom <<<"$1"
  cd "$repo"
  [[ -z $(git status --porcelain) ]] || die "working tree is not clean; commit or stash first"
  [[ $(git rev-parse --abbrev-ref HEAD) == "$BRANCH" ]] || die "not on $BRANCH"
  git pull -q --ff-only

  sed -i -e "$expr" "$file"
  local changed
  changed=$(git diff --numstat -- "$file" | awk '{print $1}')
  if [[ $changed != 1 ]]; then
    git checkout -q -- "$file"
    die "$name: expected to change 1 line of $file, changed ${changed:-0} (already broken, or the manifest has changed)"
  fi
  git --no-pager diff -- "$file"

  if [[ $confirmed != yes ]]; then
    git checkout -q -- "$file"
    echo "dry run: nothing committed. Run again with --yes to commit and push."
    return
  fi
  local author_name=${AUTHOR% <*} author_email=${AUTHOR##*<}
  author_email=${author_email%>}
  GIT_AUTHOR_NAME=$author_name GIT_AUTHOR_EMAIL=$author_email \
  GIT_COMMITTER_NAME=$author_name GIT_COMMITTER_EMAIL=$author_email \
    git commit -q -m "$msg" -- "$file"
  git push -q origin "$BRANCH"
  echo "pushed $(git rev-parse --short HEAD) \"$msg\""
  echo "expect: $symptom"
}

run_runtime() {
  local name what symptom confirmed=$2 cmd
  IFS='|' read -r name what symptom <<<"$1"
  case $name in
    kafka-kill) cmd=(kubectl -n "$NAMESPACE" delete pod kafka-0 --wait=false) ;;
    trino-kill) cmd=(kubectl -n "$NAMESPACE" delete pod -l app=trino --wait=false) ;;
    *) die "no command for runtime scenario $name" ;;
  esac
  if [[ $confirmed != yes ]]; then
    echo "dry run: would run: ${cmd[*]}"
    echo "Run again with --yes to do it."
    return
  fi
  "${cmd[@]}"
  echo "expect: $symptom"
}

main() {
  local target=${1:-}
  local confirmed=no
  case ${2:-} in
    --yes) confirmed=yes ;;
    --dry-run | "") ;;
    *) die "unknown option ${2}" ;;
  esac
  case $target in
    "" | -h | --help) sed -n '2,15p' "$0" | sed 's/^# \{0,1\}//'; exit 0 ;;
    list) list; exit 0 ;;
    random) target=$(printf '%s\n' "${GIT_SCENARIOS[@]}" | cut -d'|' -f1 | shuf -n1)
            echo "random scenario: $target" ;;
  esac
  for s in "${GIT_SCENARIOS[@]}"; do
    [[ ${s%%|*} == "$target" ]] && { run_git "$s" "$confirmed"; return; }
  done
  for s in "${RUNTIME_SCENARIOS[@]}"; do
    [[ ${s%%|*} == "$target" ]] && { run_runtime "$s" "$confirmed"; return; }
  done
  die "unknown scenario '$target' (see: $0 list)"
}

main "$@"
