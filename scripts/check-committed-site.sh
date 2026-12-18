#!/usr/bin/env bash
#
# Build the site, passing on any arguments to `eta-publish all`,
# and refuse the result if it differs from what is committed.
#
# What is deployed has to be what was reviewed.
# With no arguments, as the pre-push hook runs it,
# it builds from the documents as they are now,
# so a branch whose documents changed since its last commit fails before it is pushed.
# The Pages workflow passes `--committed`,
# which builds the committed text and fetches only the images,
# so what can still differ is the code's output or a picture the document has since changed.
#
# A build is deterministic, so unchanged documents rewrite the committed files
# byte for byte and there is no diff.
# `images.json` covers the pictures, which are not committed themselves
# but whose hashes are.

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

# The build writes into `site/`, so anything uncommitted there is about to be lost.
# Against `HEAD` rather than the index, so staged counts as uncommitted.
if ! git diff --quiet HEAD -- site; then
    fail "site/ has uncommitted changes and this rebuilds into it; commit or stash them first"
fi

uv run eta-publish all "$@"

# The whole diff, not a summary:
# reading it is the review the commit stands for.
# `--no-pager` because `pre-commit` runs hooks under a pseudo-terminal:
# `git` would see a TTY, start `less`, and wait forever for a keypress,
# with `pre-commit` holding back the output until the hook exits.
if ! git diff --quiet HEAD -- site; then
    git --no-pager diff --stat HEAD -- site >&2
    git --no-pager diff HEAD -- site >&2
    fail "the build differs from the site/ that was committed; \
read the diff above, and commit the rebuilt files now in the working tree"
fi

echo "site/ is what a fresh build writes"
