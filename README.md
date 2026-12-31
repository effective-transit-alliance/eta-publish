# `eta-publish`

Convert an [ETA](https://www.etany.org/) publication Google Doc
into publish-ready HTML, Markdown, and PDF.

Publications are drafted in Google Docs and published on Squarespace.
That hand-off is entirely manual today,
and it is the source of both the tedium and the mistakes.

- [Why this exists](#why-this-exists)
- [What it does](#what-it-does)
- [Using it](#using-it):
  [setup](#setup), [building](#building), [adding a publication](#adding-a-publication),
  [publishing to GitHub Pages](#publishing-to-github-pages),
  [writing a publication](#writing-a-publication)
- [How it works](#how-it-works):
  [design decisions](#design-decisions), [source archiving](#source-archiving),
  [builds](#builds), [the Pages pipeline](#the-pages-pipeline),
  [Squarespace constraints](#squarespace-constraints), [rate limits](#rate-limits)
- [Development](#development)
- [Status](#status), [TODO](#todo), [possible directions](#possible-directions)

## Why this exists

The most recent publication,
[*Digging Out of a Very Deep Hole*](https://www.etany.org/reports/digging-out-deep-hole-sas-west),
is built from **162 hand-placed Squarespace blocks**:
86 text blocks, 54 image blocks, and 22 code blocks.
Squarespace itself [recommends no more than 60 blocks per page](https://support.squarespace.com/hc/en-us/articles/206543087-Page-limits),
warning that pages beyond that load and save slowly.

Those 22 code blocks are not charts or embeds.
They are hand-written anchor targets, one per footnote,
that exist only so the `↑` backlinks work:

```html
<a id="fn7-return"></a>
```

Maintaining that by hand across 21 footnotes went about as well as expected.
The published page is missing the backlink for footnote 13 entirely,
and carries two pieces of leftover debris:
a stray `#` inside an `id` (`id="#fn3-return"`),
and a duplicated `fn18-return`.

None of this is anyone's fault.
It is what happens when a person is asked to be a compiler.
So we should use a compiler.

## What it does

Reads the Google Doc, builds a document tree, and emits from that tree
the outputs below, named for a report;
a statement's are `statement.html`, `statement.md`, and so on:

| Output | Purpose |
| --- | --- |
| `report.partial.html` | One fragment to paste into a single Squarespace code block, linking its images and videos on GitHub Pages (`--no-hosted-media` links them relative to itself) |
| `report.partial.min.html` | `report.partial.html` minified, a fifth to a quarter smaller, and the one to paste: it links `assets/publication.min.css` and `assets/publication.min.js`, which have source maps. Made by every build, locally and on GitHub Pages, and not committed |
| `report.md` | Human-readable, diffable archive committed to git |
| `report.typ` / `report.pdf` | [Typst](https://typst.app/) source, and the compiled PDF |
| `report.html` | Standalone page for review, including any warnings, labeled with which kind of publication it is |
| `report.min.html` | `report.html` minified, linking the `.min` stylesheets and script; not committed |
| `report.squarespace.html` | Standalone page showing the publication as etany.org does: what is pasted, without the warnings, in the Embed block of a copy of a live page, with the site's header and footer, under the stylesheets and script Squarespace serves; not committed. The copy is of `/reports/ibx-automation`, which a build that is not `--offline` reads to warn about each way the copy no longer matches it: the script's and stylesheets' URLs, the two header settings in `eta_publish/assets/squarespace.js`, the Poppins `<style>`, and the header and footer |
| `report.squarespace.min.html` | `report.squarespace.html` minified, linking the `.min` stylesheet and script its fragment links; not committed |
| `index.html` / `index.min.html` | Links to `report.html` and `report.min.html`, so the directory serves the page at its own URL |
| `images/` | The doc's inline images, for hosting outside Squarespace |
| `archives.json` | Where each source the publication cites is archived |

Headings, anchors, the table of contents, footnote numbering,
the `Sources` section, and the `↑` backlinks are all generated.
They cannot drift out of sync, because nothing maintains them by hand.

# Using it

## Setup

[`mise`](https://mise.jdx.dev) is required, not optional:
it installs `uv`, `pre-commit`, `biome`, `bun`, and `ffmpeg` at the versions `mise.toml` pins,
and `biome` lays out every emitted page, so a build without it writes nothing.
`bun` installs the npm packages the build and the checks run, such as `svgo`,
at the versions `bun.lock` pins.
Chromium, as the headless shell `playwright` drives, draws each animated SVG's GIF and MP4,
which `ffmpeg` encodes;
`playwright install` downloads the one the `playwright` in `uv.lock` drives.
Install `mise` itself first,
then [activate it in your shell](https://mise.jdx.dev/getting-started.html#activate-mise)
so the tools it installs are on `$PATH`:

```sh
curl https://mise.run | sh
```

Then, from the repository:

```sh
mise install
uv sync
bun install
uv run playwright install --with-deps chromium-headless-shell
```

### Authentication

The Docs API needs an OAuth client.
The token it produces is per-person: it identifies you,
and grants read access only to documents you can already open.

ETA's Google Cloud project, `eta-publish`, already has one:
a **Desktop app** client, in a project whose audience is **Internal**,
so any `etany.org` account can sign in with it
and nobody else can.
Google never reviews an Internal app,
and its sign-ins don't expire weekly the way a Testing app's do.
[`docs/accounts.md`](docs/accounts.md#google) describes the project and its credentials.

1. Get the desktop client's JSON from one of the project's owners,
   or download it yourself if you are one, from
   [its clients](https://console.cloud.google.com/auth/clients?project=eta-publish).
2. Save it as `~/.config/eta-publish/client_secret.json`,
   or point `$ETA_CLIENT_SECRETS` at it.
3. Sign in with your `etany.org` account when the first run asks.

Without an `etany.org` account, use a project of your own instead:
enable the **Google Docs API** and **Google Drive API** in it,
set its audience to **External**, in **Testing**,
with your own Google account as a test user,
and create a **Desktop app** client there.
Nothing is being published to Google, so it never needs verification,
but a Testing app's sign-in expires after a week.

The first run opens a browser to approve read-only access.
The token is cached at `~/.config/eta-publish/token.json` and refreshes itself,
so this happens once.
Saving a public comment's clip in Drive asks once more, for access to add files
and to change only the files it added, cached apart in `upload-token.json`.
All of these files are secrets;
the repository ignores them by name, but they belong outside it anyway.

### Archiving new sources (optional)

Every build looks up existing Wayback Machine captures of the sources a publication cites,
which needs no account.
Asking for a *new* capture goes through
[Save Page Now](https://archive.org/account/s3.php),
which works best with an archive.org account:
put its keys in `$SPN2_ACCESS_KEY` and `$SPN2_SECRET_KEY`,
or run `ia configure` once, whose `ia.ini` is read when those are unset.
Without them a build asks for captures anonymously, and warns that it is:
one every 30 seconds, rate-limited much harder, and vaguer about failures.
In CI (wherever `$CI` is set) it does not,
and sources with no capture publish saying they have no archive, which is true.
`--no-archive` skips both halves.
[Source archiving](#source-archiving) explains what a build does with them.

## Building

```sh
# Every publication in `publications.toml`, into `site/unpublished/`.
# With a clone of `eta-drafts` in `drafts/` (see `docs/drafts.md`),
# also `drafts/publications.toml`, into `drafts/site/`.
# Only for this list and this output: not with another list, `-o`, or `--into`.
uv run eta-publish all

# Pull the documents: `publications.toml` alone, then a commit here
# for each publication or other file under `site/` that changed,
# as the drafts' pull commits in `drafts/` (see `docs/drafts.md`).
# Not with another list, `-o`, or `--into`.
uv run eta-publish all --commit

# Build the drafts site into `out`, uploading nothing:
# `publications.toml` and `drafts/publications.toml` laid out as one site,
# each page labeled with its kind and the commit it was built from,
# under an index grouping them by kind.
# Leaves `site/` and `drafts/site/` as they are; takes `--offline`.
uv run eta-publish drafts site out

# Build the drafts site as `drafts site` does, and upload it as a preview of this commit,
# at `<alias>-<commit>.eta-drafts.pages.dev`, or `<alias>-<commit>-dirty` with uncommitted edits,
# behind the sign-in. Not on `main`. `<alias>.eta-drafts.pages.dev` is CI's, on every push.
uv run eta-publish drafts preview

# The same, uploaded for `<branch>`, `main` included: what `eta-drafts`'s deploy runs.
# Only in GitHub Actions, with the token in `$CLOUDFLARE_API_TOKEN`.
# Both `main`'s deploy and the public site's `all --committed` stop before upload
# if a picture or embed cannot be fetched and has no usable fallback.
# The previous deployment stays live.
# Any other branch's preview is uploaded without it, with a warning.
uv run eta-publish drafts deploy --branch <branch>

# Or one document, before it is on the list, somewhere scratch.
uv run eta-publish one <google-doc-url> -o out

# Or a different list.
uv run eta-publish all drafts.toml -o preview

# Add a document to `drafts/publications.toml` as a draft, named as the document names itself.
uv run eta-publish add <google-doc-url>

# Or to the public list, `publications.toml`, on purpose.
uv run eta-publish add <google-doc-url> -p publications.toml

# Copy a draft from `drafts/publications.toml` into `publications.toml`, once it is out,
# by its name or its URL, with what its last build saved, as `automated` unless `--as manual`,
# and rebuild it there from its document.
# Commit it after, or have `--commit` do it. Merging that takes it out of the drafts.
uv run eta-publish publish <name>
uv run eta-publish publish <name> --commit

# Write `eta_publish/assets/logo.svg` from `logo.src.svg`, after editing the logo.
# Every build does this first anyway.
uv run eta-publish logo

# Download the fonts into `~/.cache/eta-publish/fonts/`, any not there yet, before building offline.
# Every build without `--offline` does this first anyway.
uv run eta-publish fonts

# Without asking how many comments are open, when the counts can wait.
uv run eta-publish all --no-comments

# Rebuild what is committed, from the responses saved beside it. No network.
uv run eta-publish all --offline
```

`all` takes a list and `one` takes a document.
A document can also be a directory a previous build wrote,
which holds the API response as `doc.json` beside its outputs,
so anything built once rebuilds with no network and no credentials.
A publication already in `publications.toml` can be named instead, in any case,
as in `eta-publish one 'IBX Automation' -o out`,
and is then checked against its entry as `all` checks it.
A name not in `publications.toml` is looked up in `drafts/publications.toml`
when `drafts/` is there, and a draft found is built with that list into `drafts/site/`,
as in `eta-publish one 'Three Door Buses'`.
`-p` names the one list to look in instead, and `-o` where the site goes.

Pass the full URL including its `?tab=` id.
ETA publications live in multi-tab documents,
and the Docs API defaults to the first tab, usually an earlier draft.
A multi-tab document with no tab specified refuses to guess and lists its tabs.
The URL is the only way to name a tab, on the command line and in `publications.toml` alike.

A publish is always a site, whether it holds one publication or four:
each lands under the path its own front matter names,
alongside an `index.html` listing them.
Outputs land in `out/<the publication's path>/`,
each publication's images in an `images/` directory beside its pages.
One publication failing to build does not stop the rest;
the run exits non-zero and the index names what failed.
Each failure is said again with its reason at the very end of the log, under `FAILED:`,
below every warning.
In GitHub Actions each is an error annotation as well, so it is on the run's own page.

Flags worth knowing:

- `--split` cuts at `h2` boundaries, for a publication over the
  [code block limit](#squarespace-constraints).
- `--no-images` skips the image download while iterating on the text.
- `--no-comments` skips counting comments, leaving the last count standing.
- `--offline` skips the network altogether, for a change to this code rather than to a document;
  see [builds](#builds) for what it cannot notice.
- `--no-archive` skips looking up and submitting archive captures.
- `--suggestions accepted` previews the document with its open suggestions accepted
  instead of rejected.

## Suggesting fixes in the documents

```sh
# Its help, ending with `all` and each listed publication's name, which the shell completes too.
uv run eta-publish suggest

# Say what each listed publication's warnings would add to its document. Writes nothing.
uv run eta-publish suggest all

# One document, by its name in `publications.toml` or `drafts/publications.toml`, or its URL;
# `--apply` writes it.
uv run eta-publish suggest 'IBX Automation' --apply
```

`suggest` turns a publication's warnings into suggestions and comments in its Google Doc,
where the writers will see them, signed by the service account `eta-publish-ci`.
A warning whose fix the code knows becomes a suggested edit at the place it is about.
One only a person can fix becomes a comment there,
saying what the warning says, with a last line naming it, as in `eta-publish: no-title`.
A comment that is one person's to act on, such as a contributor credited by address,
mentions them and is assigned to them.
A warning about no place in the document stays in the build's report.

It is a command of its own, never part of a build, and only says what it would do
(created, updated, reopened, resolved, deleted, or skipped, and why) until it is given `--apply`.
Without a document, it goes through every publication in both lists; `-p` names other lists.

A second run changes only what changed, and nothing when nothing did.
It touches only its own threads, never a person's:

- A comment whose warning now says something else is reworded.
  One a person resolved while its warning is still there is reopened,
  and a suggestion a person rejected is suggested again:
  a wrong warning is fixed in `eta-publish`, not dismissed in the document.
- A comment whose warning is gone is resolved, and a suggestion no warning asks for is deleted.
- A comment whose text is gone from the document is deleted and made again where the warning now is.

The warnings are worked out afresh from the document as it is,
with what the last build recorded about its images, embeds, and sources.
The pictures with a crop or a live source are downloaded again, written nowhere,
to say whether one crops to nothing or differs from its source,
since only their bytes say whether they are still the pictures the last build had.
Every place is checked against the text as the build read it before anything is written there.
A fix whose suggestion would overlap or touch someone else's open suggestion
becomes a comment with the fix written out,
and once theirs is out of the way, a later run suggests the fix and resolves the comment;
`--overlap suggest` suggests it over theirs instead, and `--overlap skip` leaves it, saying so.
A fix is never suggested over one of its own suggestions for another warning,
since Docs merges overlapping suggestions by one author into one.

Each document has to be shared with `eta-publish-ci@eta-publish.iam.gserviceaccount.com`
as a **Commenter**, which is enough to suggest and comment, and not to edit.
Locally it acts as that account through `gcloud`,
which needs `roles/iam.serviceAccountTokenCreator` on it (see [`docs/accounts.md`](docs/accounts.md#workload-identity-federation));
in CI, the Workload Identity Federation sign-in already is that account.

## Adding a publication

Adding the next publication is an entry in a list and nothing else,
which `eta-publish add <url>` writes,
into the drafts' list, `drafts/publications.toml`, in the clone of `eta-drafts`:

```toml
[[report]]
name = "Next Publication"
tab = "Draft 2"
url = "https://docs.google.com/document/d/<id>/edit?tab=<tab>"
published = "draft"
```

`name` and `tab` are what the document and its tab are called in Drive,
which is why the command writes them rather than asking anyone to type them:
a `?tab=` id is opaque, so nothing but the document itself
says which of its drafts an entry points at.
A build holds both up against the document it fetched
and refuses the publication when they disagree,
a blank one included: no document is called nothing.

The table is which kind of publication it is:
`[[report]]` for a report, longer and researched,
and `[[statement]]` for a statement, shorter, usually answering something, and out much quicker.
The document's `URL:` line says the same thing,
`/reports/` for a report and `/statements/` or `/public-comments/` for a statement,
and a build refuses the publication when the two disagree, as it does a wrong `name`;
`add` reads it off that line.
A `/briefs/` path is built as a report, with a warning:
a brief is a short report, not a kind of its own.

`add` writes to the drafts' list unless told otherwise,
because the two mistakes are not alike:
a draft added there by mistake stays private,
while one added to `publications.toml` is public once pushed,
on the Pages site and in this repository's history even once it is taken off again.
With no `drafts/`, or no `drafts/publications.toml` in it, `add` refuses,
rather than adding to the public list instead;
`-p publications.toml` adds there, on purpose.

`published` is whether the publication is out on Squarespace, and how:
`automated` when the live page is the pasted `report.partial.html`,
`manual` when it is a page built by hand,
and `draft` until it is out.
It is required, and `add` writes `draft`.

Once a draft is out, `eta-publish publish <name>`
copies its entry from `drafts/publications.toml` to the end of `publications.toml`,
in its own table, with its comments and fields, and `published` set to `automated`,
since new publications should be automated, or to `manual` with `--as manual`.
The draft can be named by its `name`, in any case, or by its URL.
What the draft's last build saved for it is copied too,
from `drafts/site/unpublished/` to the same path in `site/unpublished/`:
its `doc.json`, which an `--offline` build is built from,
and the `images.json`, `archives.json`, and `embeds.json` every build reads back.
It refuses a draft the drafts' list does not have, a name two drafts have,
a document `publications.toml` already lists,
and a path in `site/unpublished/` that something is at already.
Then it builds that publication into `site/` from its document, as `all` does, and no other,
so no other document's changes come with it.
The gitignored `site/unpublished/index.html` lists only that one until the next `uv run eta-publish all`.
It refuses to build at a path another publication in `publications.toml` was last built at.
If the build fails, the draft is in `publications.toml` all the same,
and the command says how to rebuild it.

Nothing changes in `drafts/`.
The draft is taken out of it by the drafts commit for the commit made here (see [`docs/drafts.md`](docs/drafts.md)),
so merging a pull request with that commit is all it takes to publish.

`--commit` makes that commit, on the branch checked out, and doesn't push it:
`publications.toml` and the publication's directories in `site/unpublished/` and `site/published/`.
Anything else changed, staged, or untracked stays as it was,
and what else the build changed under `site/`, such as `staff.json`, is named to commit apart.
It is refused before anything changes if what it would commit has uncommitted changes already.
If the build fails, it commits nothing.
If a hook refuses the commit, it says what is left to commit,
with a command that commits only what it left staged.

Putting a publication on the list is the act that says it is ready:
nothing published is built from anything else.
Build a document on its own first with `uv run eta-publish one <url> -o out`.

## Publishing to GitHub Pages

`.github/workflows/pages.yml` runs `eta-publish all --committed`,
which builds **every publication in `publications.toml`**
from its committed `doc.json`, with the images from its live document,
and deploys them as one site.
Each lands at the path its own front matter names,
so `/reports/digging-out-deep-hole-sas-west` in the header
becomes `<unpublished>/reports/digging-out-deep-hole-sas-west/`,
where `<unpublished>` is `publications.toml`'s `[site] unpublished`,
which every list has to name: there is no default host,
serving `report.html` there, through its link `index.html`,
alongside `report.partial.html`, `report.pdf`, and its images.
The site's front page lists them,
with each publication's date, byline, and warning count,
and names any publication that failed to build.

It runs on a push to `main`,
and on `workflow_dispatch` to redeploy the same list on demand.
CI authenticates as a **service account**, not a person;
[the Pages pipeline](#the-pages-pipeline) explains why.

It signs in with **Workload Identity Federation**, so there is no key to store:
each run trades the token GitHub signs for it
for short-lived credentials as the service account.
The organization's policy forbids service account keys in any case.

Set it up once:

```sh
gcloud auth login
gcloud config set project eta-publish

gcloud iam service-accounts create eta-publish-ci \
  --display-name "eta-publish CI"

# Turned on once, for the token exchange.
gcloud services enable iam.googleapis.com iamcredentials.googleapis.com sts.googleapis.com

# The pool holds one provider per repository that signs in.
gcloud iam workload-identity-pools create github-actions \
  --location global --display-name "GitHub Actions"

gcloud iam workload-identity-pools providers create-oidc eta-publish \
  --location global --workload-identity-pool github-actions \
  --display-name eta-publish \
  --issuer-uri https://token.actions.githubusercontent.com \
  --attribute-mapping google.subject=assertion.sub,attribute.repository=assertion.repository,attribute.repository_id=assertion.repository_id \
  --attribute-condition "assertion.repository=='effective-transit-alliance/eta-publish' && assertion.environment in ['github-pages', 'pull']"

gcloud iam service-accounts add-iam-policy-binding \
  eta-publish-ci@eta-publish.iam.gserviceaccount.com \
  --role roles/iam.workloadIdentityUser \
  --member principalSet://iam.googleapis.com/projects/635412927675/locations/global/workloadIdentityPools/github-actions/attribute.repository/effective-transit-alliance/eta-publish
```

No other IAM roles are needed: access to the document comes from sharing it,
not from a project role.

Then share each publication with
`eta-publish-ci@eta-publish.iam.gserviceaccount.com` as a **Viewer**,
or as a **Commenter** for [`eta-publish suggest`](#suggesting-fixes-in-the-documents) to write into it.
Sharing the folder a publication lives in is the better move:
it covers the document, the images, and the Drive files
the document links as `SVG:` charts in one action,
and it covers the next publication in that folder without another visit.
Without the chart files, the vectors fall back to the rasters with a warning.

The [daily pull](#pulling-the-documents-every-day) signs in from an environment of its own,
`pull`, which admits only `main`, as `github-pages` does:

```sh
gh api -X PUT repos/:owner/:repo/environments/pull \
  -F deployment_branch_policy[protected_branches]=false \
  -F deployment_branch_policy[custom_branch_policies]=true
gh api -X POST repos/:owner/:repo/environments/pull/deployment-branch-policies \
  -f name=main -f type=branch
```

Finally, have Pages serve what the workflow uploads, rather than a branch:

```sh
gh api -X POST repos/:owner/:repo/pages -f build_type=workflow
```

Then run it with `gh workflow run Pages`,
or from the Actions tab.

Two things to know about the sign-in:

- **Only `main`'s Pages workflow and [daily pull](#pulling-the-documents-every-day) can sign in,
  running `main`'s code.**
  The provider's condition requires this repository and the `github-pages` or `pull` environment,
  and each admits only `main`.
  The pull may run on an open pull request's branch,
  but only one that changes nothing but `site/` since `main`,
  and with `main` merged into it first, so its code is `main`'s.
  Fork pull requests never get a token to trade,
  and `pull_request_target`, which would hand one to unreviewed code,
  is deliberately not used here.
- **Revoke it with**
  `gcloud iam workload-identity-pools providers disable eta-publish --location global --workload-identity-pool github-actions`,
  which stops every exchange at once.
  Nothing is stored, and the access a run is given expires within the hour.

The deployed site is public.
It publishes an unreleased publication at a stable URL,
which is a decision rather than a detail:
build it as a plain artifact instead
(swap the last two steps for `actions/upload-artifact`)
if a publication should stay inside the repository until it ships.

## Pulling the documents every day

`.github/workflows/pull.yml` runs `eta-publish all --commit` every day at 5 a.m. Eastern,
and can be started by hand.
It builds `publications.toml` from the live documents
and makes one commit for each publication, or other file under `site/`, that changed,
as the drafts' pull does in `eta-drafts` (see `docs/drafts.md`),
each ending in `Pulled-by: pull.yml`.
It never deploys: the commits go out in a pull request,
and reach the site only once it is merged.

The pull request's branch is `pull-<yyyy-mm-dd>`, for the Eastern date it was opened,
and its title names that date.
While one the App opened from a `pull-*` branch is open, each day's pull is made on top of its branch
and pushed to it, never forced, and its description lists every commit since `main`;
otherwise the pull branches from `main` and opens a new one.
`main` is merged into an open pull's branch before each pull, so it always builds with `main`'s current code.
Where the two conflict, `main`'s side is taken, since the pull writes those files again from the documents.
The merge is pushed only along with a pull's commits.
With nothing changed, it pushes nothing and opens nothing.
A push the branch refuses, as when someone pushed to it meanwhile, fails the run,
and so does an open pull's branch that changes anything but `site/` since `main`,
before it builds, since the run signs in to Google and holds a token that pushes.

It signs in to Google as the Pages workflow does, but in an environment of its own, `pull`,
so its runs don't show as deployments of the site.
It pushes and opens the pull request as the GitHub App `eta-publish-ci-pull`,
so CI runs on them, as it does not on what `GITHUB_TOKEN` pushes or opens
(see `docs/accounts.md`).

A document that fails to build doesn't stop the others:
its files are left as they were, for the next day's pull to try again,
the rest are committed and pushed, and the run fails, naming it.
A run that fails, in any of these ways or another, comments on the open issue titled `Daily pull failed`,
opening one, assigned to `kkysen`, if there is none.

## Writing a publication

The converter reads structure, so the doc has to carry it.
Anything it cannot classify is reported as a warning rather than silently dropped.

None of this is fixed. If a convention is awkward to write,
it is easier to change the converter than to fight it in every publication, so say so.

### Front matter

"Front matter" is the block of `Key: value` lines at the top of a document
that describes it rather than being part of it:
where it publishes, what its summary is, who wrote it.
The name comes from printing, where the front matter is the title page
and copyright notice, as distinct from the body.

ETA publications already have one, under the `Header` heading:

```text
Header
Project Manager: Khyber Sen
Phase: published
URL: /reports/digging-out-deep-hole-sas-west
SEO Description: A 125 St subway should be a slam dunk ...
```

The converter reads that block into metadata and keeps it out of the body.
`URL:` becomes the published path, and a document without one is refused
rather than published under a guess at it.
`SEO Description:` becomes the page description,
`Short:` is a blog post's Squarespace excerpt, or a page's line in `What's New`,
and the summary on the publication's card in the site index,
`Excerpt:` is no longer used and warns, suggesting `Short:`,
`Public Contributors:` becomes the byline,
named the way the header lists them,
and `Publish Due Date:` becomes the dateline.
In the site index, a published publication says `Published` and that date,
and a draft says the last of `Draft Due Date:`, `Press Due Date:`, `Final Due Date:`, and `Publish Due Date:` it has a date for,
passing over one that isn't a date, such as `???`,
e.g. `Final due December 7, 2026 11:59 PM`.
The time is there where the date chip has one,
in the reader's own time zone where the chip has a time zone,
and as the chip shows it where it has none.
`Social Title Card:` names the share card, the picture a link to the publication unfurls as,
which is what Squarespace calls the page's social image:
the value is the file's name, linked to the file, or the file's Drive chip,
and the picture itself goes on the line under it.
The card is published from that file, as a figure is from its `Source:`,
and a line that links none warns.
A header without the line warns, and a picture above the headline stands in as the card.
`Private Contributors:` is never read for the byline,
which is the point of the two fields being separate.
`SME/Liaison:`, `Goals:`, and `Audience:` are for the editors and never published,
but a header without them warns; `SME/Liaison:` may be left empty.
Everything else is carried along and made available to the templates.

Three rules matter, because all three are load-bearing:

**The name is underlined, up to but not including the colon.**
That is what makes a line a field rather than prose that holds a colon,
and it is the only thing that does.
Docs carries the underline forward as you keep typing,
so turn it off after the name:
an underline running onto the colon or into the value is reported.
So is a link Docs carried onto part of the name from the line above,
which looks like the underline;
the name still reads as the label it is.

**The block runs to its last `Key: value` line, and ends at the headline or the first heading.**
A line between fields whose label is not underlined is a note for writers:
it is skipped, and nothing is said about it.
A paragraph containing an image does not end it either.
Prose after the last field is the body's, not the header's.

Lines *before* the `Header` heading are production scaffolding and are dropped,
each one reported so nothing leaves silently.
The SAS West tabs open with `Header` directly, so this is defensive.

**The headline must be styled `Title`.**
The underline rule already keeps
`Digging Out of a Very Deep Hole: Saving Billions on 125th Street`
out of the metadata, but the headline still has to be a headline:
without the style the converter falls back to the Drive filename,
a working name (`SAS West Feasibility Response`) and not what should publish.
Alternatively, put `Title:` in the header block.

Unrecognized keys are kept rather than treated as body text,
so adding a field to a future publication is safe.

### The rest

- **Real heading styles**, not bolded body text.
  Heading text determines the anchor, which is a published URL,
  so renaming a heading moves it unless an override is set.
- **Real footnotes.** Numbering and backlinks are generated from them.
- **Images inserted inline.**
  The lines around an image are folded into its figure:
  the caption, a `Credit:` line,
  and a `Source: <file>` or `Source: <url>` paragraph under it, before or after the caption,
  or an `[Image Source](<url>)` paragraph after the caption.
  `Image Source` still works but warns, asking for a `Source:` line in its place:
  one label for every image.
  Its fix makes it one, with the URL it links after the colon.
  So does `Uncropped Source:`, with a suggestion to delete `Uncropped`:
  the crop is the document's, so every source links the uncropped file.
  Each of these names is underlined too, for the same reason a field's is;
  a linked one needs no underline, since Docs draws one under every link.
  The underline marks the line and is not published:
  a figure's credit reaches the page with no rule under `Credit`.
  A paragraph whose entire text is the link, reading just `Image Source`,
  counts as the same note;
  a paragraph that merely starts with the word is prose and is left alone.
  Both spellings of the source are treated as editorial notes:
  they are kept in the Markdown archive as comments
  and never appear in the published HTML or the PDF,
  matching the live page,
  where `Source:` and `Image Source` each appear zero times
  and `Credit:` appears 26 times.
  When an image has no alt text in Docs, its caption is used,
  which is what the live page does by hand.
- **A subway route in brackets is its bullet.**
  `[7]` is drawn as a round bullet, `[7X]` as the express diamond, and `[SIR]` as the Staten Island Railway's,
  in the MTA's own colors, and `[N][Q][R][W]` as four in a row.
  Only a real route in capitals is one: `1` to `7`, `A` to `G`, `J`, `L`, `M`, `N`, `Q`, `R`, `S`, `W`, `Z`, `SIR`,
  and the express `6X`, `7X`, and `FX`.
  Anything else in brackets, like `reminder[s]` or `[8]`, is the text it is.
  It works in any of the publication's text: the headline, headings, paragraphs, lists, captions, footnotes, and tables,
  in a link or in bold too, but not in a URL, a `Source:` line, or the `Header` section's fields.
  Markdown, alt text, page titles, and links to headings say `7`, `7 express`, or `N Q R W` instead.
- **A link to a heading is a link to its section.**
  Docs makes one with Insert > Link, under `Headings and bookmarks`.
  Its text can be anything, and it still works after the heading is reworded.
  One to a heading since deleted, to a bookmark, or to another tab
  is warned about and published without the link.
  A section's name in italics, written just as its heading is, becomes a link to it too,
  but is warned about, and `eta-publish suggest` suggests making it a link in the document.
- **A chart credited to ETA carries the ETA logo.**
  An SVG whose `Credit:` line starts with `ETA` gets the logo, with `etany.org` under it,
  in its top right corner,
  where that corner is empty.
  Where it is not, the chart grows a strip along its top, in its own background color,
  and the logo goes there, so it never covers anything the chart draws.
  The chart is drawn with `resvg` to see which,
  with DejaVu standing in for whatever fonts it names.
  A chart the build draws itself, from a `Chart:` table or from a Sheets chart linked in Docs,
  gets it too unless its figure's `Credit:` line names anyone but ETA,
  since ETA draws those from its own tables and sheets.
  If it has a title, its plot starts under that corner, so the logo is beside the title.
  A `Credit:` line directly under a `Chart:` table is its figure's, and decides it the same way.
- **A picture whose file is gone falls back to another copy of it.**
  A live page links the files of the build it was pasted from, and a later build can rename them.
  When a resized copy does not load, `publication.js` shows the original instead,
  and when the original is a `404`, the lightbox's picture links the largest resized copy instead.
  Live pages load `publication.js` from GitHub Pages, so this reaches them without a paste.
  An SVG has no resized copy, and a picture with both files gone stays broken until the page is pasted again.
- **An SVG is offered in other formats too.**
  A figure's lightbox links its SVG to download, the one to pass on since it is sharp at any size,
  and after it a PNG, 2048 pixels along its longer side, for whatever an SVG will not go into.
  An SVG that moves, by SMIL or by CSS, has a GIF and an MP4 there instead,
  `Download: SVG · GIF · MP4`, since a PNG would show it stopped;
  in the document it is placed as a GIF, which Docs can show moving, with an `SVG:` line linking the SVG.
  Chromium draws one whole loop of it, every animation paused and set to each frame's time,
  and `ffmpeg` encodes the frames:
  the MP4 1080 pixels wide at 30 frames a second,
  and the GIF 936 pixels wide at 15, in one palette of 64 colors over the whole loop.
  Both are kept in the build cache by what they were made from, so each is drawn once.
- **A table can be titled.**
  A `Title:` line directly under a table, its `Title` underlined as every label is,
  is the table's caption, set above it in every format:
  a `<caption>` on the page, a line of its own above it in Markdown, and an unnumbered caption in the PDF.
  Under a `Chart:` table, before or after its `Chart:` and `Credit:` lines,
  it is the chart's title too, drawn above the chart, and the start of its alt text.
  It is read only under a table, so it is never taken for the `Header` section's `Title:` field.
  A chart the build draws with no title is warned about,
  `chart-untitled` for a `Chart:` table with no `Title:` line under it,
  and `linked-chart-untitled` for a chart linked from Sheets whose title in Sheets is empty;
  a table drawn as no chart needs none.
- **Combined cells in a table stay combined,** on the page and in the PDF.
  Markdown has no such cell, so there the text is in the first of them and the rest are empty.
- **A table can be drawn as a chart.**
  A `Chart: bar`, `Chart: stacked bar`, `Chart: column`, or `Chart: line` line directly under a table, its `Chart` underlined as every label is,
  draws the table as a chart, with the table itself under it, closed under `Data Table` on the page,
  each column as wide as its values and its header wrapped to fit,
  and centered under the chart, its title and `Data Table` with it.
  The first column is what each row is for: a bar's label, or a line's x value,
  placed by value where every one is a number, so 2, 3, 6, and 8 are spaced as they are,
  and labeled evenly, as the values are, so 4, 5, and 7 are labeled too.
  The header row names the series, one to a column.
  A stacked bar shows one row per bar, with a segment for each series.
  Write every value as a nonnegative percentage and have each row add up to 100%.
  For example, under a table headed `Route | Announcements | Quiet` with the row `[7] | 25% | 75%`,
  shade `Announcements` red and `Quiet` blue, put a picture beside each, and write `Chart: stacked bar`.
  A subway route in brackets in the first column or in a series' name is drawn as its bullet, on every kind of chart,
  larger where it is the whole label, and in line with the text in a longer one, like `[7] to Flushing`.
  A second header row with its first cell empty names them instead,
  and what the row above says across them titles the axis the values are read along.
  A cell of that row combined over only some of the series is part of their names,
  so `Separate stops` under `Off-board fares` is `Off-board fares: Separate stops`.
  Shade the header cell that names a series to draw the series in that color,
  its bars, its columns, or its line and points, and its sample in the legend, on every kind of chart.
  A cell with no shading, or a white one, leaves the series the color it has by its place in the table.
  A picture in that cell, beside the name, is drawn centered on each of the series' bars in a stacked bar chart:
  link the picture to its SVG, which is what is drawn, since Docs itself takes no SVG.
  One in Drive goes by its name there, which `images.json` records for the builds that do not ask Drive.
  The picture is only a copy of it for the document's editors, so a small PNG will do.
  One that would not show on the color of its bar is drawn on a light or dark circle.
  It is part of the chart rather than a figure, so it needs no `Source:` line, caption, or alt text.
  One that links no SVG is not drawn, with a warning,
  nor is one on any other kind of chart, or in a header cell that names no series.
  Every other cell is a number, written with its unit if it has one, like `60%`, `2.36 s`, or `$1,500`;
  the unit labels the axis, a currency before the number and commas between its thousands as the cells have them.
  Bars run sideways, since what they are for is often a phrase,
  and columns stand upright, for what is short enough to label under one,
  both grouped where there are several series,
  A table may say what its rows are for in two columns, a group and then each row's own name,
  told by a cell of the first column combined down over two or more rows,
  as `SAS West` is beside `Lenox Ave` and `Broadway`;
  columns and points along a line are then labeled by the second column,
  with each group's name written once under its own, its header left off the chart,
  and a bar is labeled with its group after its name, as `Broadway (SAS West)`, there being room up the side.
  and lines have a marker on every value and a legend where there are several.
  Where two lines are the same from one value to the next, their colors alternate in dashes,
  so that neither hides the other.
  Where a line chart's series are a grid, as `Separate stops` and `Same stops` under each of three fares are,
  each group has a color and each name in it a marker and dashes,
  and the legend is the same grid, with a row for each group, if it fits the chart's width.
  A `Reference: <name>, <value>` line under a `Chart:` table or a chart linked from Sheets, its `Reference` underlined as every label is,
  draws a line across the plot at that value, and `Reference: <name>, <low>–<high>`, with an en dash, a line at each end of the range.
  Each reference is drawn in a color of its own, the next of the series' colors after the ones its series use.
  A chart can have any number of them, named in its legend after its series, which they give a chart of one series too.
  A grid's legend keeps its rows and columns, with the references as a small column of their own after its names.
  They run along the value axis: up a bar chart, across a column or line chart,
  and the axis reaches every one.
  Values are written as the table's cells are, in the same unit, both ends of a range too, like `105%–120%`;
  the name is what comes before the first comma, so `$1,500` keeps its own.
  `Reference: Average`, with no value, in any letter case, draws a line at the mean of the chart's one series,
  empty cells and empty columns left out, and writes the mean in the legend, as `Average (29)`, and in the alt text,
  rounded to as many decimals as the values have; the line is at the exact mean.
  A chart of more than one series needs the value written out, `Reference: Average, 29`, and is warned about without it.
  A line that cannot be read, with no name or comma, a value that is not a number or not in the chart's unit,
  or a range that does not run from lower to higher, is warned about and the chart is drawn without it,
  and so is one that is not directly under a chart.
  The alt text says them too: `with a reference range, Best practice, from 105% to 120%`.
  A chart it cannot draw, a kind it does not know, a cell that is not a number,
  or numbers in different units, is warned about and published as the table.
  The chart is an SVG drawn with `matplotlib`, its text set in Yaldevi and carried in the file,
  and published as a figure is, with a dark mode and a larger view;
  its alt text says what is plotted against what, and the table holds the numbers.
  It is named for its title, as an image is for its `Source:` line:
  `Title: Seconds per passenger, by action` publishes `Seconds_per_passenger__by_action.svg` in a figure linked as `#Seconds_per_passenger__by_action`,
  and two charts with one title each carry a hash of what they are drawn from as well.
  An untitled one is named for that hash alone, so a changed number names a new file.
  Its title in italics anywhere in the text becomes a link to it, as a section's name does,
  since Docs can't link to a chart.
- **A chart linked from Sheets is drawn from the sheet.**
  A chart pasted from Google Sheets with its link kept is drawn the same way,
  from the values the sheet shows, its currency and commas included,
  rather than published as the PNG Docs holds of it.
  Column, bar, and line charts are drawn, with the chart's title above it and its axes' titles on its axes,
  each series read along its row or down its column, whichever the chart's ranges are,
  and so are combinations of columns and lines, each series drawn as the chart says, in one plot.
  A bar or point the chart sets apart in a color of its own is drawn in that color,
  and rows at the end that are empty in every range are left out.
  Its values are in a table under it, as the sheet shows them and titled as the chart is,
  closed under `Data Table` on the page as a `Chart:` table's are;
  under charts side by side, their tables follow in order.
  `Reference:` lines under it, before, between, or after its caption, `Credit:`, and `Source:` lines,
  draw lines across it as they do under a `Chart:` table, and add nothing to its table of values.
  Its alt text says them too, unless the picture has alt text of its own in Docs.
  One under a chart that keeps the PNG, or under any other picture, is dropped with a warning.
  A series the chart turns value labels on for has each value written above its column or beside its point, in the color of its mark,
  and a chart that places them inside its columns, or labels them with other text, keeps the PNG with a warning.
  Labels along the bottom that would run into each other are slanted at 45°, reading up to the right,
  or, where that still has them run together, turned upright,
  and where neither keeps them apart, slanted and set smaller until they are, down to 6 points;
  every label is kept.
  Each series is named as the chart's legend names it, which only the spreadsheet's `.xlsx` export from Drive says,
  in the chart's own words or by a cell;
  the export has no chart ids, so the chart in it is the one that plots the same ranges.
  Where no chart in it does, more than one does, or it cannot be read,
  the cells at the start of each series name it, with a warning saying so;
  where Drive fails to export it in a way that may pass, the chart in the export the last build read is used.
  The export also says what the values are for where the chart's spec does not, as a combination chart's may not,
  and the color of a bar or point set apart in a color of the spreadsheet's theme.
  The fetch asks Sheets for the chart and its values on every build, edited document or not,
  since editing the sheet does not edit the document,
  and saves them in `doc.json`, so a build offline draws the same chart.
  A chart of another kind, a combination chart with a series drawn as anything but columns or a line,
  one that cannot be read from Sheets, one whose export cannot say what its values are for where its spec does not,
  one whose ranges are neither a row nor a column, one with a value that is not a number
  or numbers in different units, a stacked one, one with a series on the right axis,
  or one that leaves out hidden rows or columns
  keeps the PNG, with a warning saying why.
  A chart Sheets refuses or does not have, or answers for in a shape it does not expect,
  is recorded as unread;
  where it fails in a way that may pass, a timeout, a dropped connection, a rate limit, or a server error,
  the last build's record of that chart is kept, with a note on the console.
  A chart Sheets answers for is named for its title there, drawn or not,
  so it needs no `Source:` line; one still names it instead.
  One untitled in Sheets, or not read from it, is named for a hash as any picture with no `Source:` line is.
  CI reads the sheet as the service account,
  which sees only what is shared with it,
  so a spreadsheet a chart is linked from is shared with
  `eta-publish-ci@eta-publish.iam.gserviceaccount.com` as a viewer,
  or the deployed page keeps the PNG.
- **A `Source:` line's file is the picture.**
  The file a `Source:` line links is published in place of the copy pasted into the doc,
  since Docs shrinks what is pasted, and a file that changes publishes without being pasted again:
  every build asks its host for it, and downloads it unless the host says it is the one last downloaded.
  The doc's crop is still applied to it.
  A JPEG is published as a JPEG, even where Docs keeps its copy as a PNG,
  since a photo is several times the size as a PNG.
  Any other type is published in the type the doc's copy has.
  The page for a file in an `effective-transit-alliance` or `kkysen` repo on GitHub is read as the file itself,
  and an `.svg` there is taken exactly as an `SVG:` line linking it would be.
  An `SVG:` line wins over any `Source:`.
  A file in Drive is read as whoever is building, which in CI is
  `eta-publish-ci@eta-publish.iam.gserviceaccount.com`, so it is shared with it as a viewer.

  Where the file cannot be downloaded, or is a page rather than a picture,
  the copy of it that [`archives.json`](#source-archiving) records is published,
  and where there is none, the doc's copy, each with a warning.
  A file that is not the same picture as the doc's copy is warned about.
  One in our GitHub repos is published all the same,
  since a regenerated chart is not pasted again, and the doc is then showing its editors an outdated picture.
  For any other, the doc's copy is published, since the link may be to the page a picture was cut from:
  to publish part of a file, paste all of it and crop it in the doc.
  They are compared upright, and with the larger scaled to the smaller, since Docs shrinks a wide paste.
  Where they are the same picture and the doc's copy is the larger, the doc's copy is published, with a warning,
  since a site may offer only a smaller file than the one that was pasted; one in our repos is published here too.
- **Suggestions are rejected.**
  The doc is fetched as it currently reads, with every open suggestion rejected,
  so nothing publishes because someone proposed it and no one noticed.
  `--suggestions accepted` previews the other way.
- **Tabs.** Pass the URL including its `?tab=` id.
  The SAS West document has eight tabs,
  including `Draft 1 [OBSOLETE]`, `Draft 3 [OBSOLETE]`, `Research`, and `Notes/Scratch`.
  The Docs API returns only the first tab unless asked otherwise,
  so publishing the wrong draft is a real possibility rather than a theoretical one.
  A multi-tab document with no tab named refuses to guess and lists what it found.

### Public comments at an MTA Board meeting

What ETA staff said at one meeting of the MTA Board, or of one of its committees, is one statement, whose `URL:` line has the meeting's date:

```text
Header
URL: /public-comments/mta-board/2026-12-16
Video:
Publish Due Date: Dec 22, 2026

(an introduction, if there is one)

OPTO
Speaker: Blair Lorenzo
Time: 9:17:28–9:18:49 AM

Hello, my name is Blair Lorenzo, ...
```

That URL is what makes it one.
It is not under `/statements/`, which is a blog on Squarespace, where only its posts can be:
this is a page, as a report is.
It needs none of a report's other fields, warning about any it has.
Each comment is a `Heading 1` with its lines directly under it, their labels underlined as every label is:

- `Speaker:` is who gave it. The byline is the speakers, in order,
  and the site index lists them as the project managers.
- `Time:` is when it was given, in New York, to the second for a clean cut.
  With no end, the video plays on.
- `Clip:` is where it is in the video instead, as `20:19–21:40`,
  for correcting what `Time:` comes to.
- `Video:` links another YouTube video that it is in, with a `Clip:` line for where.
  The MTA posts some comments apart, as `Additional Public Comments`,
  with nothing to say when each was given.

The headline is the comments' headings, unless there is a `Title`.
Above it and the picture is a line with `MTA Board Meeting Public Comment` at the left
and the meeting's month and year at the right.
The page's search and social titles have all three.
`Short:` and `SEO Description:` say the same in a sentence, unless they are written.
The social title card is drawn, with the logo, a photo of the boardroom, and the headline under that line,
unless there is a `Social Title Card:` line.
The page opens with everyone who spoke, up to four, side by side in the frames of their previews,
with a caption naming them and the date,
or with that photo where any of those can't be had,
unless the document opens with a picture or a video.
Without a `Publish Due Date:`, the page is dated by the meeting, with a warning.

The meeting's video is the one with that date in its title on the MTA's YouTube channels,
`MTA Live` and then `mtainfo`, unless the header's `Video:` line links one.
On a day the board didn't meet, it is the video of the committee meeting that every comment's `Time:` is during.
If there is none, or more than one, as when two committees meet at once, there is a warning, and a `Video:` line settles it.
The video's title is what says which committee it was.
The page is still titled `MTA Board Meeting`, as it is the board's committee;
the committee is between each speaker's name and the date under their comment's heading,
and the summaries and the opening picture's caption say `MTA Board's NYCT Committee meeting`.
YouTube says when its stream started, so a comment's `Time:` says where in it the comment is.
That is right to within about 15 seconds of a clock,
and exact for a `Time:` worked out from the video's own start.
A video missing part of its stream is warned about, since its times can be further off.
Each comment's preview file is named for its speaker.
It shows a frame from two seconds after the comment starts,
or after the camera's last cut in its first 20 seconds, if that is later,
since it may be on the board until then,
or YouTube's one picture for the whole meeting, with a warning, if a frame can't be had.
YouTube refuses every download from GitHub's servers, so CI can't take one from there:
a build on your own machine downloads each comment's part of the video,
saves it in the Drive folder the document is in, and records it in `embeds.json`,
and CI downloads it from Drive.
If the comment's end changes, the next build on your own machine replaces the clip in Drive,
and until then CI takes its frame from the old one.
The first build to save one asks you to sign in again, for access to add files to Drive.
The page plays only the comment, and Markdown and PDF link to where it starts.
What was found is recorded in `recording.json`, so a later build plays the same video.
Until there is a video, the comments are published without one, with a warning, and each build looks again.

### House style

The build also reads prose that parsed cleanly, and says where it is spelled
against the way every other publication spells the same thing.
None of these is rewritten on the way out:
making the publications agree is the writer's, and the build only says where to look.

- **One space after a sentence**, not two.
  The pair is invisible everywhere anybody would catch it:
  Docs shows one space either way and HTML collapses it,
  so only the Markdown archive keeps it, and keeps it forever.
- **One space between two words.**
  The same characters and a different mistake, so a different warning:
  between sentences the pair is a typewriter habit, and mid-clause it is
  a slipped finger.
- **No space beside an em or en dash.**
  Every dash in the publications today is closed up;
  a spaced one arrives by pasting from somewhere that sets them open.
- **An em dash sets off a phrase, an en dash joins a range or a pair**:
  `the platform—one of which`, `10–15 minutes`, `Hoboken–Newark`.
  A spaced en dash between words, `Robert – ADA`, is a phrase set off,
  the way British typesetting writes one, and so is one closed up between
  two lowercase words, `platform–one`, other than `north–south` and the like.
  An em dash between two numbers is a range.
  Two hyphens, `--`, are a dash typed where none was to hand.
- **The Oxford comma**: `an elevator, lift, or ramp`.
  Only a list of three one-word items is checked, all starting alike
  (lowercase, capitals, or digits) and opened by the start of a sentence,
  an article, or a preposition, since a comma before two words joined by
  `and` is as often a phrase ending as a list starting:
  `With the increased frequency, frequent and reliable transfers`.
  A list inside double quotes is left as its source wrote it.
- **`ETA`, not `the ETA`**, the way one writes `NASA said`.
  Spelled out it does take the article: `the Effective Transit Alliance`.
- **Stations and streets as the MTA writes them**:
  `125 St`, not `125th Street`; `2 Av`, not `2nd Ave`;
  `Queens Blvd`, `Fordham Rd`, `Henry Hudson Pkwy`.
  A reader who goes looking for the station should be looking for what the
  platform says, so a number written as a word is a digit too:
  `Second Avenue` is `2 Av`.
  The exception is the phrase `Second Avenue Subway`, the project's own name,
  which `Second Ave Subway` is corrected towards rather than to the station.
  A street somewhere else has no MTA spelling,
  so `Nanba Road` and `Heping South Street` are listed in `ELSEWHERE`
  in `eta_publish/style.py`, which is where the next one goes.
- **Units as symbols after a number**:
  `137 ft`, `180 m`, `3 lb`.
  A column of `137 ft`, `140 ft`, `969 ft` is a comparison;
  the same numbers spelled out is a paragraph to read twice.
  Times may be either: `5 min` and `5 minutes`, `30 sec` and `30 seconds`.
  `mile` is the one length written out, and a number written as a word is
  left alone: `ten minutes` is a duration being described rather than measured.
  The units `eta_publish/style.py` knows are the ones these publications use:
  `ft`, `in`, `m`, `km`, `mm`, `cm`, `t`, `lb`, `kg`, `min`, `sec`, `mph`,
  `km/h`, `tph`, `dB`, `Hz`, `V`, `kV`, `kW` and `MW`.
  A unit introduced with its symbol after it, `30 trains per hour (tph)`,
  is being defined rather than misspelled, and is left alone.
- **`$` and `%`, never the word**:
  `3.5 percent` is `3.5%`, and `7.7 billion dollars` is `$7.7 billion`,
  with the scale carried across rather than left behind.
  `in 2026 dollars` is not a sum of money and is left alone.
- **No hyphen between a number and its unit**, even where English wants one.
  `a 600-foot train` is `a 600 ft train`, so a measurement is written one way
  wherever it appears and a search for `600 ft` finds all of them.
  The hyphen and the spelling are separate warnings,
  since a measurement can have either mistake without the other.

Each warning opens with `style: `,
because the rest of a document's warnings are things the build could not do
and these are things somebody may want to write differently.
The spaces a warning is about are drawn as `·`,
since quoted as themselves they are one space in HTML and in the PDF alike
and the line looks correct.
In a terminal they are highlighted as well as drawn.

These read the whole document: the body, the headings, the captions,
the footnotes, and the header's own prose in `SEO Description:`.

# How it works

## Design decisions

### The Google Docs API, not an HTML export

We read the doc with the Docs API (`documents.get`),
not Drive's HTML export.
The export is `<span class="c12">` soup with no semantics.
The API JSON gives us the three things a publication actually needs:

- `footnotes` as first-class objects, with `footnoteReference` inline,
  so numbering and backlinks are derived rather than typed
- real named paragraph styles, so headings are headings
- `inlineObjects`, so images carry their alt text

### One tree, three emitters

Every output is emitted from the same document tree.
In particular, the HTML is **not** rendered from the Markdown.
Chaining them would add a lossy hop
(the source/caption/credit triple, superscripts, exact link targets)
and would create two sources of truth
the moment someone hand-edited the `.md`.

### Audio recordings

Put each recording on its own line, for example `Audio: Berlin U-Bahn`.
Underline only `Audio` and link the name after the colon to the recording.
Use a Drive file chip, a Drive file link, or a direct HTTP or HTTPS link.
Share Drive files with `eta-publish-ci@eta-publish.iam.gserviceaccount.com` as a viewer.

The server or Drive must identify the file as MP3, WAV, Ogg, or M4A audio.
The build saves a copy alongside videos in `videos/`.
HTML shows a labeled player, and Markdown and PDF link to the recording.
If no usable copy is available, readers get the original link.

### Determinism is a feature, not a nicety

Unchanged input must produce byte-identical output.
The `.md` is committed to git, so every accidental difference
becomes noise in a diff that someone has to read.

So image filenames are keyed on what the document says about an image
rather than on a counter:
the file its `Source:` line names,
or the file at the end of the URL a `Source:` or `Image Source` links,
and the stable Docs object id where there is no such line.
A character that name wrote percent-encoded, as one copied out of a URL does, is kept:
`TTC%2C_showing.jpg` is published as `TTC,_showing.jpg`, and every URL to it has `%2C`.
Anything else a URL cannot carry as it is becomes `_`,
as does an encoded space or a character Windows allows in no file name, such as `%2F` or `%3A`.
A `Video:` line's file is named for its link's text, or hashed from its URL where the text is the URL.
Two `Source:` lines naming one file tell two pictures apart by a hash too,
unless they are one picture placed twice:
placements with one name, one crop, and the same pixels are published as one file under the plain name.
A build that downloads the pictures hashes their pixels before naming them,
and one that does not reads the `pixels_sha256` the last build recorded in `images.json`,
so every kind of build gives them the same names.
Inserting one image into a 54-image publication
must not rename the other 53 or move their published URLs.
The same applies to heading anchors.

A paragraph has no name of its own,
so it is named by the section it is in and its place in that section:
`#ground-conditions-p2`.
That is a link worth reading before following it,
and it survives the copy edits that are most of what happens to a live publication.
It does not survive an insertion above it in the same section,
a smaller blast radius than numbering the page as a whole
and a larger one than hashing the text,
which moved the id of every paragraph anyone corrected.

### Semantic line breaks in the Markdown

The `.md` breaks lines at sentence and clause boundaries
rather than wrapping to a fixed width.
Wrapped, a paragraph is a single line
and correcting one word shows up as the whole paragraph changing.
Broken at sentences, the August 21 addendum to the SAS West report
is a three-line diff.

The splitter is conservative,
because the text is full of `125 St.`, `Phase 2.`, and `$7.7 billion.`,
and an over-eager one would churn the diff on every regeneration.
Changing it reflows every file, and should be its own commit.

## Source archiving

A link is a claim about a page nobody promised to keep.
*Digging Out of a Very Deep Hole* cites 113 of them:
33 on `www.mta.info`, 12 on `transitcosts.com`, 9 on `mp.weixin.qq.com`,
the rest agency press releases and news sites,
which are exactly the pages that get reorganized.
The publication is supposed to outlive them.

So every external link carries a `[n]` into a `Sources` section at the end,
where the entry names the page and the capture of it,
with a `↑` back to each citation.
Hovering a citation does show the pair, built from the entry by `publication.js`,
but it is not the way to it:
a phone has no hover and a printed page has no links at all,
so the number and the section are what always work.

`archives.json`, committed beside `report.md`, is the record of
which capture belongs to which source, keyed by the original URL
without its fragment.
A fragment never reaches a server: `#page=28` is an instruction to the PDF
viewer once the file has arrived, so the fifteen pages of one MTA PDF that
SAS West cites are one file to capture, and the page goes back on the
archived link so it still opens where the citation meant.

A `#page=` citation is archived with Wayback's `id_` modifier,
which is what makes that work.
The ordinary Wayback URL for a PDF is not the PDF:
it is an HTML page carrying the capture toolbar with the file inside it,
so the browser applies `#page=50` to that wrapper and the reader gets the cover.
Asked for raw, the same capture comes back as the PDF itself.
For a public Google Drive file link, the publisher checks the download for a PDF signature.
If it finds one, it asks Wayback for the download and checks that the raw capture opens as a PDF.
The citation and the key in `archives.json` keep the original Drive link.
The archive link opens the file directly, even when the citation names no page.
An HTML capture is the archived document,
so an anchor in one already resolves and it keeps the ordinary URL.
A build submits only what is missing from it,
so a source keeps the capture it has:
the point of a snapshot is that it is of the page as the publication read it,
and recapturing would quietly move it forward to whatever the page says now.
A source the archive gave no answer about,
because it was busy, refused for the day, or is still capturing it,
publishes as not archived with the reason, and warns,
and is recorded `pending` so the next build that can asks again;
the build itself succeeds.
A capture already asked for is asked about by its Save Page Now job,
which the build keeps in its cache, rather than submitted again,
and a capture of any one source is asked for at most once a day.
A document that already writes a link as `web.archive.org/web/<ts>/<url>`
has it unwrapped on the way in and seeds the record with the capture it named,
so a source archived by hand and a source archived here are one source.

### Finding an existing capture

Every build asks the Wayback Machine what it already holds,
which needs no account and is most of the answer:
11 of IBX Automation's 14 sources were already archived by somebody else.
Only the newest capture that came back `200` counts,
because a page that has been taken down still gets crawled
and its newest captures are of the 404.
The replay is asked first and the index only if it did not answer.
`web.archive.org/web/2099/<url>` redirects to the capture closest to a date
nothing is archived past, which is the newest one,
and asking for that capture says whether it serves the page:
a point lookup of about 200 ms against a filtered scan of a URL's whole row set,
which took anywhere from 0.5s to 31s for the same query.
Sixteen sources took 11.7s that way and 47.3s through the index.
`wayback/available` would be a third way to ask and answers `429` outright.

`200` from the replay is the answer the index is asked for,
arrived at the other way round, and on one point it is better evidence:
the index says a crawler once logged `200`,
while this says the URL the publication is about to publish serves the page.
It is looser on `warc/revisit`, a capture recording that the bytes
had not changed, which carries no status in the index and is filtered out
but which the replay resolves and serves.
`hsr.ca.gov`'s 2026 business plan is one, five weeks newer
than the newest row the index allows and the same digest.
Anything but `200` falls through to the index,
because the newest capture that *was* the page is a different question:
the NYT's 125th Street piece is captured daily
and its newest capture replays `403`.
A source with no capture falls through too,
so `not archived` still rests on the index rather than on a `404`.

What cannot be checked: a capture that answered `200`
with a login wall or a site's own "page not found"
is a capture of a page that loaded,
and nothing in the index tells it from the real thing.

### Remembering what was not found

An index lookup that finds nothing is remembered for a week,
in `archive.json` in the user cache directory `platformdirs` finds
(`~/.cache/eta-publish` on Linux) and never committed.
The index takes seconds per source and sometimes half a minute,
so a publication with twenty unarchived sources spent minutes on every build
to write down the same nothing;
and nothing is what it writes, because a source with no capture
has no entry in `archives.json` either way.
So the cache cannot change what a build produces,
which is what lets it expire, be thrown away, or be missing on a fresh clone
without `scripts/check-committed-site.sh` noticing.
What changes the answer is somebody else archiving the page,
which happens on the scale of weeks if it happens at all.
CI keeps the same file through `actions/cache`,
because a runner starts with nothing and would re-ask about all of them.
A build that has [Save Page Now keys](#archiving-new-sources-optional) skips the cache:
that one submits a capture instead, and the source leaves the record for good.

The replay is remembered too, for an hour, in the same file.
It is the half that notices a capture somebody else has just made,
so it cannot be held back for a week the way the index is;
an hour is long enough that rebuilding twice in a row asks nothing twice.
A capture made inside that hour is not seen until the hour is up.

## Builds

`all` takes a list and `one` takes a document, so nothing has to be told apart:
which of the two a reference is used to be worked out from how it was spelled,
and the command name says it instead.
One at a time either way: building several in one run is what a list is for,
and a list is a file that can be committed and reviewed
rather than a shell line that was right once.

A build spends nearly all its time waiting on Google.
Most of that it now skips on its own: before fetching a document it asks Drive
when the document was last edited, which takes half a second against two for
the document and two more for its suggestions, and reuses the response saved
beside the last build when the answer has not moved. Editing is what moves it,
and proposing or resolving a suggestion is editing, so both are safe to reuse.
The document's pictures are safe to reuse for the same reason, and are kept in `~/.cache/eta-publish`.
Commenting is not editing, so Drive is also asked whether anyone has commented since the last count,
and the comments are counted again only if someone has.
Nor is editing a spreadsheet a chart is linked from, so those charts are read every time too.
A saved response also records how it read the document's suggestions
and which shape a build wrote it in, and a build reuses only what it would
have written itself: changing either is a change Drive cannot see,
since the document did not move, the code did.

Beyond that, a rebuild that has to be quicker still has two ways to be:
`--no-comments` skips the text export that counts the comments, which costs more than fetching the
document does and answers a question that changes slowly, leaving the last
count standing; `--offline` skips the network altogether and rebuilds each
publication from the `doc.json` saved beside its outputs, which is the whole of a
build apart from asking Google for the text. Offline cannot notice a document
that changed, so it is for a change to this code rather than to a document,
and it is not what the workflow runs.

The pages and the PDF are set in Yaldevi, which a build downloads once as a `ttf`, pinned by its checksum,
into `~/.cache/eta-publish/fonts/`, as `eta_publish/fonts.py` says,
beside DejaVu Sans and its bold, downloaded the same way,
which only the PDF is set in: the charts' text, and any character Yaldevi lacks.
`typst` reads those `ttf`s, its own fonts, and none of the machine's,
and the pages load a `woff2` made from Yaldevi, `assets/fonts/Yaldevi.woff2`, which is not committed.
An offline build downloads nothing,
so on a machine that has not downloaded them, every publication fails.
`eta-publish fonts` downloads them without building anything.

What a build makes from the pictures and the page fonts is kept in `~/.cache/eta-publish`, as `eta_publish/build_cache.py` says,
in `images/found/`, `images/checked/`, `images/edited/`, `images/web/`, `images/print/`, `woff2/`, and `pdfs/`:
what the image index finds in each picture, what comparing it with its source finds, the picture cropped or in another type,
the page's and the PDF's copies of each, the `woff2` made from each page font, and the PDFs,
each under a hash of everything it is made from, its sources' bytes and what made it.
So a build links in whatever any build already made,
whether its own last build, another publication's, or a drafts build,
and makes only the rest.
A file no build has used for a week is removed, or for a PDF, a day.
None of it is committed, and a build with none of it writes the same files, only more slowly.

The files a build downloads are kept there too, in `downloads/`, as `eta_publish/downloads.py` says,
and one is downloaded again only once it may have changed:
a document's picture once the document is edited, a Drive file once Drive gives another hash for it,
the export of a spreadsheet a chart is linked from once Drive gives it another version or Sheets another chart,
and any other once its host says it has changed, or where its host can't say.

The pictures themselves are kept there too, in `images/recorded/`, each under the hash `images.json` records for it.
An offline build uses the ones its own branch's `images.json` records,
even if the last download was on another branch, where the document had other pictures.
They are kept for 90 days without use, since a picture replaced in the document can't be downloaded again.

Publications are built several at a time, since a build is nearly all waiting,
so a list takes about as long as its slowest document rather than as long as
all of them. They are still reported in the order the list gives them.

## The Pages pipeline

Nothing else in the repository or the workflow names a document
but `publications.toml`,
and one publication failing to build does not take the others with it;
the run still exits non-zero, and the failure is on the front page.

Nothing published is built from anything but that list.
A publication the list does not name has nothing committed
for the build check to compare against,
so publishing it from CI would publish what nobody had reviewed.

It runs on a push rather than a schedule:
a publication goes out when someone decides it is ready,
where a schedule would put whatever the doc said at 3 a.m.
onto a public URL with nobody looking.

The job builds each publication's text from its committed `doc.json`,
so a merge publishes what was reviewed,
not whatever the document says by the time the job runs.
It still fetches the document, but only for its images,
because the images are not in the repository
and cannot be recovered from what is:
the `contentUri` values in a saved `doc.json` are signed and short-lived,
and are already `403` the next day.
Each image is matched to the committed `doc.json` by its object id.
A picture with a source is published from its source, even where the file behind the link has changed since,
or else from the first of these that is the picture `images.json` records:
the source's archived copy, the document's copy,
and the copy the last build kept in `~/.cache/eta-publish`.
One with no source, or whose copy in the document was published for being the larger,
is looked for there first, and in the kept copy.
Where no copy is the picture recorded, any other is published:
the source's archived copy, or else the document's, however much smaller or different.
A source is published in the type of the file recorded there.
The `source_sha256` recorded there is the hash of the source file as it was downloaded,
which says whether the file behind the link has changed since.
What the download found wrong with a source, such as its being smaller than the document's copy,
is recorded there too, as `source_finding`,
so a build that downloads nothing warns of the same.
A picture whose decoded pixels differ from the `pixels_sha256` in the committed `images.json`
is only warned about; one there is no copy of anywhere fails.
An SVG is treated the same, except that the picture in the document never stands in for it.
Pixels rather than bytes, because Docs re-encodes a picture between downloads.
The archive, the staff page, and the embeds are not asked about either,
since their answers would change committed pages;
the build uses what the last commit recorded.
An embed with no record shows as a link, as in an `--offline` build,
and the videos of the recorded ones are downloaded, since they are not committed.
What it makes from them is kept between runs, though,
since CI keeps `~/.cache/eta-publish` with `actions/cache`
(see `.github/actions/build-setup/action.yml`),
so a run makes again only what changed, as a local rebuild does.

So CI needs credentials, and they are a service account, not a person.
A service account is an identity inside the Cloud project, with no inbox,
no password, and an empty Drive of its own,
so signing in as it grants read access to exactly what has been shared with it
and to nothing else in anyone's Drive.
The interactive flow is unchanged and still the default:
`_credentials` uses a service account only when
`$GOOGLE_APPLICATION_CREDENTIALS` names one.

## Squarespace constraints

These are load-bearing.
The block counts, the 7.1 version, and the two documented limits
were verified against the live site and Squarespace's own documentation,
and the fragment sizes were measured from real builds.

- **There is no content API.** The public Squarespace API covers commerce only.
  Nothing can create or update a page from a script,
  so the final step is necessarily a human paste.
  The goal is to make it *one* paste instead of 162 placements.
- **`etany.org` runs Squarespace 7.1**,
  so Developer Mode, Git, and SFTP are unavailable; those are 7.0-only.
  A single code block on an otherwise empty page
  is the closest thing to a pure HTML page, and it is close enough.
- **A code block holds 400 KB (~300,000 characters).**
  The largest publication so far, the SAS West report,
  comes to 272 KB as `report.partial.min.html`, the copy pasted,
  inside the limit but not by much; the formatted `report.partial.html` is 401 KB.
  A build warns past 250 KB, and past 400 KB says to split it.
  `--split` cuts at `h2` boundaries for a publication that does not fit.
- **There is no file upload API.**
  Custom Files is a manual GUI that accepts images and fonts only.
  Host publication images elsewhere and reference absolute URLs;
  the PDF needs those same local files anyway,
  so one upload serves both outputs.

## Rate limits

Not a concern at this scale.
The Docs API allows
[3,000 read requests per minute per project, and 300 per minute per user](https://developers.google.com/workspace/docs/api/limits).
One publish is one request,
so an afternoon of rebuilding sits orders of magnitude under the limit,
and exceeding it returns HTTP 429 rather than costing anything.

# Development

After [setup](#setup):

```sh
pre-commit install
uv run pytest
```

`mise` pins the `biome` version in `mise.toml` and nowhere else,
because the emitted HTML is committed
and a formatter that changed its mind between versions
would rewrite every publication without a publication having changed.

With a clone of `eta-drafts` in `drafts/` (see `docs/drafts.md`),
the hooks also build the drafts with the code being committed,
and `scripts/drafts-commit.sh head` makes the drafts commit for the commit just made,
in `drafts/`, on the branch of the same name.
CI makes every drafts commit on push, so that is only for having it sooner.
Run `pre-commit install` in `drafts/` too,
for its check that what it pushes pins code already on GitHub.

`ruff format`, `ruff check`, `ty`, `pyrefly`, `biome format`, and `pytest`
run as pre-commit hooks and again in CI.
`biome format` lays out the stylesheets, scripts, and configuration in the repo,
which a build copies from but does not lay out itself.
The `pytest` hook skips a commit that changes only files no test reads,
like `docs/` and `README.md`, as `scripts/pytest-unless-unread.sh` lists them,
and a commit whose tree the tests already passed on in this checkout.
Tests run against checked-in Docs API responses,
so neither ever needs Google credentials or the network.

`pytest` also rebuilds all of `site/` with `eta-publish all --offline --no-images --into`,
in the background while the rest of the suite runs,
and fails if that differs from what is staged,
except in a warning about a picture's source, which only a build that downloads the pictures can give,
so a change to the code is committed with the pages it now writes.
It fetches nothing and needs no images, credentials, or network,
so it runs the same in CI as on a machine that has built the site.

The Pages workflow runs `scripts/check-committed-site.sh` before it deploys:
it first runs that test,
and then builds the committed text with the documents' images, which is what is deployed.
What differs then is only from pictures that have changed since the commit, and is only warned about.
Run locally, it needs credentials and the network.

`site/unpublished/` is every publication, drafts included, committed:
a publication at its published path with its `doc.json` and everything emitted from it,
and `site/unpublished/assets/` holding the one copy of the stylesheets and script
that every publication page links,
and the fonts each build makes, which are not committed.
It is what GitHub Pages serves.

`site/published/` is the part of it a live page needs:
for each `published = "automated"` publication,
its `report.partial.html` and any `--split` pieces, its `report.md`,
its `report.partial.min.html` with the `.min` assets and their source maps,
every file that `report.partial.html` links on the site,
and its share card, which a build gives the URL of as the `Social image` to upload to Squarespace,
at the same paths, so either directory serves the same URLs.
It is written from `site/unpublished/` after every build,
so a publication that failed to build keeps hosting its last copy,
and a build with the pictures on disk fails
when a live page links one that is not there, or its share card is not.
Only its text is committed, as with the rest.
It doubles as the project's main test corpus,
because an actual `documents.get` response for a real publication
is where every bug that mattered came from.

`tests/fixture/` is the same directory in miniature,
from a hand-written document,
for the tests that want to be fast rather than real.

Every build saves the response as `doc.json` in the publication's own directory,
so the pipeline re-runs against the last fetch with no network: pass the directory.
That is what the tests do.
Either `site/unpublished/` or `tests/fixture/` can be rebuilt that way,
which reads the saved response and needs no credentials:

```sh
uv run eta-publish one site/unpublished/reports/digging-out-deep-hole-sas-west
```

Add `--no-images` and it needs no network at all.
The one thing a no-network rebuild cannot reproduce is the image extensions:
a Docs `inlineObject` says nothing about what kind of file it is,
so `.jpg` and `.png` are learned by fetching, and without that the links lose them.
The names come from the document,
and each image's shape is read from the committed `images.json`,
so the page is otherwise the page that publishes.

When a snapshot changes, read the diff before accepting it:
it is exactly what the change does to a real live publication.
Regenerate with `uv run pytest --regenerate-snapshots`.

# Status

Every publication in `publications.toml` builds from its real document,
and the committed `site/` is what those builds write.
IBX Automation is live on Squarespace as its pasted `report.partial.html`;
the others are still pages built by hand there.

# TODO

## Preserve the anchors of live publications

Existing publications have short, hand-chosen anchors.
The live SAS West table of contents links to `#elephants` and
`#unlearned-lessons`, where generated anchors would be
`#the-elephants-in-the-room` and `#the-unlearned-lessons-of-recent-projects`.
Regenerating one of those publications as-is would break every inbound link
to a section, including links from outside `etany.org`
that we cannot see or fix.

`AnchorAllocator` already accepts an `overrides` mapping;
what is missing is somewhere in the doc to write them
and a decision between two approaches:

- **Remap**, pinning each heading to its existing anchor.
  Keeps one anchor per section and keeps the short readable URLs,
  which are nicer than slugified headline text regardless of history.
- **Emit both**, generating the new anchor and keeping the legacy one
  alongside it as an empty target, so old links keep working.
  Safer for links already loose in the world,
  at the cost of two anchors per section.

These are not exclusive: remapping suits publications we are actively
republishing, and duplicate legacy targets suit ones we are not.

Wherever the overrides live, they have to be in the Google Doc,
since that is the source of truth
and the person republishing a publication will be working there, not here.

# Possible directions

**Version history.** Because the `.md` is regenerated and committed
on every publish, git accumulates a usable history for free.
Reconstructing the *existing* Google Docs history is a separate problem
and probably not worth it: the Drive Revisions API merges revisions for Docs
and may omit older ones, so a faithful replay is not available.

**A PDF-first review loop.** The Typst template is deliberately plain.
Once a publication has actually been through it,
the house style is the obvious next thing to invest in.

**A static site.** `publications.etany.org` built from the same tree in CI
would remove the paste step entirely, along with the block limits,
and would give real per-draft previews.
Once the tree and emitters exist this is nearly free:
same HTML, different wrapper.
It is an organizational decision rather than a technical one,
and nothing here forecloses it.
