#!/usr/bin/env bash
#
# Build the committed publications, and refuse them if the code writes other pages than are committed.
# The Pages workflow runs it before it deploys.
#
# What is deployed has to be what was reviewed, which the first build checks:
# from the committed text, offline and without the pictures, it is byte for byte what is committed,
# since a build is deterministic.
# A warning about a picture's source is allowed to differ, which only a download can say.
#
# The second, `--committed`, is what is deployed: the same code and text, with the pictures.
# They are not committed, so a source that has changed or is down can still change the pages,
# and `images.json`, which has their hashes.
# That is only warned of: a picture out of date holds nothing else back.

set -euo pipefail

# GitHub renders this as an annotation on the run;
# a terminal renders it as what it says.
fail() {
    if [[ -n ${GITHUB_ACTIONS:-} ]]; then
        echo "::error::$1" >&2
    else
        echo "$1" >&2
    fi
    exit 1
}

warn() {
    if [[ -n ${GITHUB_ACTIONS:-} ]]; then
        echo "::warning::$1" >&2
    else
        echo "$1" >&2
    fi
}

# The build writes into `site/`, so anything uncommitted there is about to be lost.
# Against `HEAD` rather than the index, so staged counts as uncommitted.
if ! git diff --quiet HEAD -- site; then
    fail "site/ has uncommitted changes and this rebuilds into it; commit or stash them first"
fi

# It builds elsewhere, and prints how what it wrote differs.
if ! uv run pytest -q "tests/test_committed_site.py::test_the_committed_site_is_what_an_offline_build_writes"; then
    fail "the pages this code writes differ from the \`site/\` that was committed; read the diff above, \
then rebuild \`site/\` with \`eta-publish all --offline\` and commit it"
fi

uv run eta-publish all --committed

if ! git diff --quiet HEAD -- site; then
    git --no-pager diff --stat HEAD -- site >&2
    warn "pictures have changed since \`site/\` was committed, \
which the build above warns of by name; rebuild \`site/\` and commit it"
    exit 0
fi

echo "site/ is what a fresh build writes"
