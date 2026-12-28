#!/bin/sh
# The sds kit's checks, for a git provider with no CI file of its own, or none.
# It needs git with the full history, and Python 3.10 or later. It exits 0 when
# every check passed, 2 when one could not be run, and 1 otherwise.
set -eu

# KIT_REF moves with the pin in .claude/settings.json, in the same ops commit.
KIT_REPOSITORY=TarikEren/development-skills
KIT_REF=v0.0.0
KIT=.sds-kit

usage() {
  cat >&2 <<'EOF'
usage: sh sds-checks.sh range BASE HEAD   the commits a pull request or a push adds
       sh sds-checks.sh tag TAG           a release tag: v1.4.0, or inventory/v1.4.0
EOF
  exit 2
}

case "${1:-}" in
  range) [ $# -eq 3 ] || usage ;;
  tag) [ $# -eq 2 ] || usage ;;
  *) usage ;;
esac

cd "$(git rev-parse --show-toplevel)"
PYTHON=$(command -v python3 || command -v python) || {
  echo "NOT RUN - the checks need Python 3.10 or later" >&2
  exit 2
}

if [ ! -e "$KIT" ]; then
  # A read-only token, when the kit's repository is private; sds-ci allows no other secret.
  git clone --quiet --depth 1 --branch "$KIT_REF" \
    "https://${SDS_READ_TOKEN:+x-access-token:$SDS_READ_TOKEN@}github.com/$KIT_REPOSITORY.git" \
    "$KIT" || {
    echo "NOT RUN - the kit's release $KIT_REF could not be checked out" >&2
    exit 2
  }
fi
# A checkout left from another release would run that release's checks.
if ! git -C "$KIT" tag --points-at HEAD | grep -qx "$KIT_REF"; then
  echo "NOT RUN - $KIT is not at $KIT_REF, the release this script pins: remove it" >&2
  exit 2
fi

if [ "$1" = range ]; then
  "$PYTHON" "$KIT/project-kit/tools/commit_msg.py" --range "$2..$3"
  "$PYTHON" "$KIT/project-kit/tools/check_tests.py" --range "$2..$3" \
    --main "${SDS_MAIN:-origin/main}"
  "$PYTHON" "$KIT/project-kit/tools/check_levels.py" --range "$2..$3"
  "$PYTHON" "$KIT/project-kit/tools/check_project.py" --range "$2..$3"
else
  case "$2" in
    */*) release=$2 ;;      # a monorepo's unit is named with its version
    *) release=${2#v} ;;
  esac
  "$PYTHON" "$KIT/project-kit/tools/check_release_note.py" "$release"
fi
