#!/usr/bin/env bash
#
# Build the committed publications, and refuse the result if it differs from what is committed.
# The Pages workflow runs it before it deploys.
#
# What is deployed has to be what was reviewed.
# `--committed` builds the committed text and fetches only the images,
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

uv run eta-publish all --committed

# The whole diff, not a summary:
# reading it is the review the commit stands for.
# `--no-pager` so a run from a terminal prints it rather than waiting in `less`.
if ! git diff --quiet HEAD -- site; then
    git --no-pager diff HEAD -- site >&2
    # After the diff, which can be thousands of lines, so the end of the log says which files.
    git --no-pager diff --stat HEAD -- site >&2
    fail "the build differs from the site/ that was committed; \
read the diff above, and commit the rebuilt files now in the working tree"
fi

echo "site/ is what a fresh build writes"
