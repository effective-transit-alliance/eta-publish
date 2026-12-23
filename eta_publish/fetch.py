"""Fetch a Google Doc as raw Docs API JSON.

The Docs API rather than Drive's HTML export:
the export is `<span class="c12">` soup with no semantics,
where the API JSON carries real named paragraph styles,
first-class `footnotes`, and `inlineObjects`.

Tabs are the subtle part.
ETA publications live in multi-tab documents,
and by default `documents.get` fills `document.body` from the *first tab only*
and leaves `document.tabs` empty,
so a publication drafted in the third tab parses silently into a plausible, wrong document.
So we always request `includeTabsContent` and select a tab explicitly,
honoring the `?tab=` id in the URL handed to us.

Suggestions matter for the same reason.
The default, `DEFAULT_FOR_CURRENT_ACCESS`,
resolves to `SUGGESTIONS_INLINE` for anyone with edit access,
mixing suggested text into the content as though it were part of the document.
ETA publications are drafted with suggestions open,
so we ask for `PREVIEW_WITHOUT_SUGGESTIONS`: what the doc reads as today.
"""

import hashlib
import json
import os
import re
from collections.abc import Callable, Generator, Iterator
from concurrent.futures import Future, ThreadPoolExecutor
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from functools import cache, partial
from pathlib import Path
from queue import Empty, LifoQueue
from threading import Lock
from time import monotonic
from typing import Protocol, TypedDict, cast
from urllib.parse import parse_qs, urlparse
lazy import subprocess

lazy import google.auth
lazy from google.auth.credentials import Credentials
lazy from google.auth.exceptions import DefaultCredentialsError, RefreshError, TransportError
lazy from google.auth.transport.requests import AuthorizedSession, Request
lazy from google.oauth2.credentials import Credentials as UserCredentials
lazy from google_auth_httplib2 import AuthorizedHttp
lazy from google_auth_oauthlib.flow import InstalledAppFlow
lazy from googleapiclient.discovery import build
lazy from googleapiclient.errors import HttpError
lazy from googleapiclient.http import HttpRequest, MediaFileUpload, build_http
lazy from httplib2 import HttpLib2Error

from . import console
from .docs_json import JsonObject
from .downloads import keep_file, kept_file, recall, remember, sha256_of_md5
from .json_values import json_object, json_str
from .linked_charts import (
    LINKED_CHARTS,
    ExportedChart,
    LinkedChart,
    chart_reference,
    exported_charts,
    failed,
    read_chart,
    saved_chart,
)
from .nodes import DriveClip, Shown

SCOPES = [
    "https://www.googleapis.com/auth/documents.readonly",
    # Charts are linked as Drive files rather than embedded, since Docs cannot
    # place an SVG. Downloading one needs Drive read access, and Drive offers
    # nothing narrower for a file this application did not create.
    # It covers reading a spreadsheet too, which a chart linked from Sheets is drawn from.
    "https://www.googleapis.com/auth/drive.readonly",
]

# Rejecting is the safe default: it publishes what the document currently says,
# rather than silently adopting whatever anyone has proposed.
SUGGESTIONS = {
    "rejected": "PREVIEW_WITHOUT_SUGGESTIONS",
    "accepted": "PREVIEW_SUGGESTIONS_ACCEPTED",
    # Not a mode the command line offers: it is how suggestions are counted,
    # which is the only way to know there are any.
    "inline": "SUGGESTIONS_INLINE",
}

CLIENT_SECRETS = Path(
    os.environ.get("ETA_CLIENT_SECRETS", Path.home() / ".config/eta-publish/client_secret.json")
)
TOKEN_PATH = Path(os.environ.get("ETA_TOKEN", Path.home() / ".config/eta-publish/token.json"))


class TabNotFound(LookupError):
    pass


class FetchFailed(RuntimeError):
    """A Docs API request failed for a reason the user can act on."""


def _explain(error: object) -> str:
    """Turn a Google API error into something with a next step in it.

    `HttpError`'s own string is a wall of JSON with the useful sentence buried in it,
    and the failures worth naming here have a specific fix.
    """
    if not isinstance(error, HttpError):
        return str(error)

    details = [d for d in (getattr(error, "error_details", None) or []) if isinstance(d, dict)]
    reasons = {str(d.get("reason", "")) for d in details}
    messages = [str(d.get("message", "")) for d in details if d.get("message")]

    # An API not switched on for the project:
    # `SERVICE_DISABLED` from Docs, `accessNotConfigured` from Drive.
    # Both put the console URL in the message, so pass Google's own wording along.
    if reasons & {"SERVICE_DISABLED", "accessNotConfigured"}:
        enable = next((m for m in messages if "has not been used in project" in m), "")
        return enable or "an API this needs is not enabled for the OAuth project."

    status = error.status_code
    if status == 403:
        if "insufficient" in " ".join(messages).lower() or "ACCESS_TOKEN_SCOPE" in str(error):
            return (
                "the saved authorization does not cover this. "
                f"Delete {TOKEN_PATH} and run again to grant it."
            )
        return (
            "access denied. Either the account you authorized cannot open this, "
            f"or an API is not enabled for the OAuth project.\n{error.reason}"
        )
    if status == 404:
        return "not found, or the account you authorized cannot open it."
    if status == 429:
        return "rate limited by the API; wait a minute and try again."
    return f"the API returned {status}: {error.reason}"


def parse_ref(ref: str) -> tuple[str, str | None]:
    """Split a Docs URL into its document id and its `?tab=` id, if any.

    A bare document id is accepted unchanged.
    """
    if "docs.google.com" not in ref:
        return ref, None
    url = urlparse(ref)
    doc_id = url.path.split("/d/", 1)[1].split("/", 1)[0]
    tabs = parse_qs(url.query).get("tab", [])
    return doc_id, tabs[0] if tabs else None


# ---- tabs ----------------------------------------------------------


def iter_tabs(tabs: list[JsonObject], depth: int = 0) -> Iterator[tuple[int, JsonObject]]:
    """Yield `(depth, tab)` for every tab, descending into child tabs."""
    for tab in tabs:
        yield depth, tab
        yield from iter_tabs(tab.get("childTabs", []), depth + 1)


def tab_title(tab: JsonObject) -> str:
    return json_str(tab.get("tabProperties", {}).get("title", "(untitled)"))


def tab_id(tab: JsonObject) -> str:
    return json_str(tab.get("tabProperties", {}).get("tabId", ""))


def describe_tabs(document: JsonObject) -> str:
    return "\n".join(
        f"  {'  ' * depth}{tab_id(tab)}  {tab_title(tab)}"
        for depth, tab in iter_tabs(document.get("tabs", []))
    )


TAB_CONTENT_KEYS = (
    "body",
    "documentStyle",
    "footers",
    "footnotes",
    "headers",
    "inlineObjects",
    "lists",
    "namedRanges",
    "namedStyles",
    "positionedObjects",
)
"""Everything a `documentTab` holds, kept whether or not anything reads it yet.

The parser reads four of these. The rest are saved because a response is
the document as it was, and a build that wants one of them later should not
need the document re-fetched to find out what it said: `positionedObjects`
is the floating image an inline one is not, `headers` and `footers` are the
page furniture, and `namedStyles` is what the style names on each paragraph
are defined as.

Written with an empty default rather than left out where a document has none,
so every saved response is the same shape and `RESPONSE_FORMAT` means something.
"""

RESPONSE_KEYS = (
    *TAB_CONTENT_KEYS,
    "documentId",
    "tabId",
    "tabTitle",
    "title",
    "url",
)
"""Every key `select_tab` writes, which is what a saved response is made of.

Kept here rather than read off one, because the point is to notice
when it changes: `test_a_saved_response_says_what_shape_it_is`
fails the moment `select_tab` writes a key this does not list,
and updating this is what invalidates the responses saved in the old shape.

Not the keys added afterwards. `modifiedTime`, `suggestions`, `openComments`,
`openSuggestions`, and `linkedCharts` are written by `fetch` and some of them only sometimes,
so a `--no-comments` run would otherwise look like a different shape.
"""

RESPONSE_FORMAT = hashlib.sha256(",".join(RESPONSE_KEYS).encode()).hexdigest()[:8]
"""What the shape above comes to, recorded in every response written in it.

A saved response in an older shape is missing whatever was added since,
and reusing it publishes a publication built from half a document.
That is not something Drive can be asked about: the document did not change,
the code did. So the response says which shape it is,
and a build reuses only what it would have written itself.
"""


class DocJson(TypedDict):
    """The fields of a saved response, `doc.json`, that say which document it was built from."""

    documentId: str
    tabId: str | None


def document_url(doc_id: str, tab: str = "") -> str:
    """The URL of a document, or of one of its tabs, spelled one way.

    Built from the ids rather than kept from whatever was passed in,
    which can be a bare document id, a local path to a saved response,
    or a URL spelled `/edit`, `/view`, or however it was copied.

    Not what a saved response is matched by, which is the pair of ids:
    this is for whoever opens `doc.json` and wants the document it came from.
    """
    url = f"https://docs.google.com/document/d/{doc_id}/edit"
    return f"{url}?tab={tab}" if tab else url


def select_tab(document: JsonObject, wanted: str | None) -> JsonObject:
    """Return one tab's content, shaped like a single-tab document.

    The parser only sees `body`, `footnotes`, `inlineObjects`, and `lists`,
    so a tab and a document are interchangeable to it.
    Every other `documentTab` key is saved alongside them even though
    nothing reads it yet: see `TAB_CONTENT_KEYS`.

    What is left behind is the document around the tab rather than the tab:
    the other tabs, `revisionId`, which is for writing and this never writes,
    and `suggestionsViewMode`, which the response records as `suggestions`
    in the terms this build asked in.
    """
    tabs = list(iter_tabs(document.get("tabs", [])))
    if not tabs:
        # A document with no tabs at all still populates `body` directly.
        return document

    if wanted is None:
        if len(tabs) > 1:
            raise TabNotFound(
                f"this document has {len(tabs)} tabs; pass the URL including "
                f"the `?tab=` id of the one to publish:\n{describe_tabs(document)}"
            )
        chosen = tabs[0][1]
    else:
        matches = [tab for _, tab in tabs if tab_id(tab) == wanted]
        if not matches:
            raise TabNotFound(
                f"no tab `{wanted}` in this document; available tabs:\n{describe_tabs(document)}"
            )
        chosen = matches[0]

    content = chosen.get("documentTab", {})
    doc_id = str(document.get("documentId", ""))
    return {
        # Which shape this is, so a build that writes a different one
        # fetches rather than reusing a response missing what it now needs.
        "format": RESPONSE_FORMAT,
        # Which document and which tab this was, so a saved response says what
        # it is. Nothing else does: the outputs beside it are named after the
        # publication's own `URL:` line, which is a path and not an id.
        "documentId": doc_id,
        "tabId": tab_id(chosen),
        # The same two, as the link that opens them.
        "url": document_url(doc_id, tab_id(chosen)),
        "title": document.get("title", ""),
        "tabTitle": tab_title(chosen),
        **{key: content.get(key, {}) for key in TAB_CONTENT_KEYS},
    }


# ---- api -----------------------------------------------------------


_SIGNING_IN = Lock()
"""Held while the answer is being worked out, and not while it is being used.

Publications are built in parallel, and the cache alone does not stop two threads
that both miss it from both running the flow: on a machine with no saved token
that is two browser windows asking for the same consent, and the second
overwrites what the first wrote.
"""


def _credentials() -> Credentials:
    """The credentials to call the API with, worked out once per process."""
    with _SIGNING_IN:
        return _sign_in()


@cache
def _sign_in() -> Credentials:
    """Whatever this machine has to offer, interactive or not.

    Cached because nothing about it can change while a build runs,
    where a build of two publications otherwise re-reads and re-checks the token
    six times. `cache_clear` is what a test uses to be given a different answer.

    On a person's machine, the installed-app flow: a browser opens once, the token caches.
    Unattended, notably CI, there is no browser to open and no one to click,
    so a service account is used through `google.auth.default`.

    Those are checked first, because a machine that has them has them deliberately:
    they are set by an environment variable naming a credentials file, not found by accident.
    In CI, that file is what Workload Identity Federation writes, not a stored key.
    """
    ambient = _ambient_credentials()
    if ambient is not None:
        return ambient

    return _person(TOKEN_PATH, SCOPES)


UPLOAD_SCOPES = [
    # Only the files this makes, so nothing of anybody's can be changed or deleted with it.
    "https://www.googleapis.com/auth/drive.file",
    # To see the folder a document is in.
    "https://www.googleapis.com/auth/drive.readonly",
]

UPLOAD_TOKEN_PATH = TOKEN_PATH.with_name("upload-token.json")
"""A sign-in apart from `TOKEN_PATH`'s, so what only reads still can only read."""


@cache
def _upload_credentials() -> Credentials:
    with _SIGNING_IN:
        return _person(UPLOAD_TOKEN_PATH, UPLOAD_SCOPES)


def can_upload() -> bool:
    """Whether a person is running this, as only one may write to Drive: CI only reads it."""
    return not os.environ.get("GOOGLE_APPLICATION_CREDENTIALS", "") and CLIENT_SECRETS.exists()


def upload_beside(
    doc_id: str, name: str, path: Path, mime: str, *, replaces: DriveClip | None = None
) -> str:
    """Upload `path` as `name` to the folder document `doc_id` is in, returning its id.

    A file by that name already there is that one, from a build whose record was lost.
    `replaces` is an earlier one, which takes the new name and contents and keeps its id,
    unless it is gone or is someone else's, which this sign-in can't change.
    """
    service = build("drive", "v3", credentials=_upload_credentials())
    files = service.files()  # pyrefly: ignore[missing-attribute]
    try:
        [folder] = files.get(fileId=doc_id, fields="parents", supportsAllDrives=True).execute()[
            "parents"
        ]
        written = name.replace("\\", "\\\\").replace("'", "\\'")
        found = files.list(
            q=f"'{folder}' in parents and name = '{written}' and trashed = false",
            fields="files(id)",
            supportsAllDrives=True,
            includeItemsFromAllDrives=True,
        ).execute()["files"]
        if found:
            return json_str(found[0]["id"])
        if replaces is not None:
            try:
                files.update(
                    fileId=replaces.file_id,
                    body={"name": name},
                    media_body=MediaFileUpload(str(path), mimetype=mime, resumable=True),
                    supportsAllDrives=True,
                ).execute()
                return replaces.file_id
            except HttpError as e:
                if e.resp.status not in (403, 404):
                    raise
        made = files.create(
            body={"name": name, "parents": [folder]},
            media_body=MediaFileUpload(str(path), mimetype=mime, resumable=True),
            fields="id",
            supportsAllDrives=True,
        ).execute()
        return json_str(made["id"])
    except Exception as e:
        raise FetchFailed(_explain(e)) from e


def _person(token: Path, scopes: list[str]) -> Credentials:
    """The sign-in saved at `token`, or else the one the browser asks for, saved there."""
    creds = None
    if token.exists() and _granted_scopes(token) >= set(scopes):
        creds = UserCredentials.from_authorized_user_file(str(token), scopes)
    if creds and creds.expired and creds.refresh_token:
        try:
            creds.refresh(Request())
        except RefreshError as e:
            # A revoked or expired refresh token is exactly the case consent
            # has to be given again, so fall through to the flow below.
            reason = e.args[0] if e.args else e
            console.write(
                console.note(
                    f"the saved sign-in is no longer valid ({reason}); asking for it again"
                ),
            )
            creds = None
    if not creds or not creds.valid:
        missing = set(scopes) - _granted_scopes(token)
        if token.exists() and missing:
            console.write(
                console.note(
                    "asking for access again, because this now needs {}",
                    Shown(", ".join(sorted(missing))),
                ),
            )
        flow = InstalledAppFlow.from_client_secrets_file(str(CLIENT_SECRETS), scopes)
        # It prints the link to sign in at itself, which a bar would draw over.
        with console.paused():
            creds = flow.run_local_server(port=0)
        token.parent.mkdir(parents=True, exist_ok=True)
        token.write_text(creds.to_json())
    # Neither library this comes from states what it returns.
    if not isinstance(creds, Credentials):
        raise TypeError(f"signing in gave {type(creds).__name__}, not credentials")
    return creds


def _ambient_credentials(scopes: list[str] = SCOPES) -> Credentials | None:
    """Service account credentials, when the environment supplies them.

    `None` when it does not,
    so the interactive flow stays the default for someone running this by hand.

    A service account reaches only what has been shared with it,
    which is why CI can be given one.
    """
    if not os.environ.get("GOOGLE_APPLICATION_CREDENTIALS", ""):
        return None

    try:
        creds, _ = google.auth.default(scopes=scopes)
    except DefaultCredentialsError as e:
        raise FetchFailed(
            "$GOOGLE_APPLICATION_CREDENTIALS is set but the credentials it "
            f"names could not be loaded: {e}"
        ) from e
    if not isinstance(creds, Credentials):
        raise TypeError(f"`google.auth.default` gave {type(creds).__name__}, not credentials")
    return creds


SERVICE_ACCOUNT = "eta-publish-ci@eta-publish.iam.gserviceaccount.com"
"""Who writes into the documents: comments and suggestions are signed by it, not by a person."""

WRITE_SCOPES = ["https://www.googleapis.com/auth/documents"]
"""What writing comments and suggestions takes, and all it takes.

Reading a document with its suggestions and comments in it needs no more,
and nothing written into one goes through Drive.
"""


def service_account_credentials(scopes: list[str] = WRITE_SCOPES) -> Credentials:
    """The service account's own credentials, for writing into documents as it.

    In CI, what Workload Identity Federation's sign-in leaves in the environment,
    as the build reads with. On a person's machine there is no key to read
    (the organization forbids them), so `gcloud` acts as the account for whoever
    is signed in to it and allowed to (see `docs/accounts.md`), and hands over a token.

    The token is kept in memory and nowhere else, and lasts an hour,
    which is longer than writing into every listed document takes.
    """
    ambient = _ambient_credentials(scopes)
    if ambient is not None:
        return ambient
    command = [
        "gcloud",
        "auth",
        "print-access-token",
        f"--impersonate-service-account={SERVICE_ACCOUNT}",
        f"--scopes={','.join(scopes)}",
    ]
    try:
        done = subprocess.run(command, capture_output=True, text=True, check=False)
    except FileNotFoundError as e:
        raise FetchFailed(
            f"no `gcloud` here to act as {SERVICE_ACCOUNT} with; install the Google Cloud CLI"
        ) from e
    if done.returncode != 0:
        # Its last line is the one with the next step in it, `gcloud auth login` as often as not.
        said = done.stderr.strip().splitlines()
        raise FetchFailed(
            f"`gcloud` could not act as {SERVICE_ACCOUNT}: {said[-1] if said else done.returncode}"
        )
    return UserCredentials(token=done.stdout.strip())


def _granted_scopes(token: Path) -> set[str]:
    """What the sign-in saved at `token` was actually granted.

    From the file rather than from `Credentials`,
    whose `scopes` are whatever was passed to the loader, not what was consented to.
    Adding a scope must trigger a new consent, and the object would always answer yes.
    """
    try:
        return set(json.loads(token.read_text()).get("scopes") or ())
    except OSError, ValueError:
        return set()


class _Documents(Protocol):
    """What makes the Docs API's requests about documents, of which a build makes only this one.

    `build` makes each client's methods at runtime from the API's description,
    so no static type has them but these."""

    def get(
        self, *, documentId: str, includeTabsContent: bool, suggestionsViewMode: str
    ) -> HttpRequest: ...


class _Values(Protocol):
    """What makes the Sheets API's requests about the values in a spreadsheet's cells."""

    def batchGet(
        self, *, spreadsheetId: str, ranges: list[str], valueRenderOption: str, majorDimension: str
    ) -> HttpRequest: ...


class _Spreadsheets(Protocol):
    """What makes the Sheets API's requests about spreadsheets."""

    def get(self, *, spreadsheetId: str, fields: str, ranges: list[str] = ...) -> HttpRequest: ...

    def values(self) -> _Values: ...


class _Files(Protocol):
    """What makes the Drive API's requests about files."""

    def get(self, *, fileId: str, fields: str) -> HttpRequest: ...

    def get_media(self, *, fileId: str) -> HttpRequest: ...

    def export(self, *, fileId: str, mimeType: str) -> HttpRequest: ...


class _Comments(Protocol):
    """What makes the Drive API's requests about the comments on a file."""

    def list(
        self,
        *,
        fileId: str,
        startModifiedTime: str,
        includeDeleted: bool,
        pageSize: int,
        fields: str,
    ) -> HttpRequest: ...


_MAKING_CLIENTS = Lock()
"""Held while a client is made, so threads that want the same one at once make it once."""


def _client(api: str, version: str, collection: str) -> object:
    """What makes the requests of one `collection` of a Google API, such as Drive's `files`.

    Made once a process: `build` writes its methods, and their documentation,
    from the API's description, in tens of milliseconds that hold the interpreter's lock,
    and a collection's again each time it is asked for by name.

    It only makes requests, which any thread may do at once. `_answer` sends them.
    """
    with _MAKING_CLIENTS:
        return _made_client(api, version, collection)


@cache
def _made_client(api: str, version: str, collection: str) -> object:
    # Never sends anything itself, so it is made with no sign-in.
    made: object = getattr(build(api, version, http=build_http()), collection)()
    return made


def _documents() -> _Documents:
    return cast(_Documents, _client("docs", "v1", "documents"))


def _spreadsheets() -> _Spreadsheets:
    return cast(_Spreadsheets, _client("sheets", "v4", "spreadsheets"))


def _files() -> _Files:
    return cast(_Files, _client("drive", "v3", "files"))


IDLE_LIFETIME = timedelta(minutes=1)
"""How long a connection to Google is kept unused.

Less than the 4 minutes Google keeps one,
since `httplib2` fails a request sent on a connection the server has closed."""

_IDLE: LifoQueue[tuple[float, Credentials, AuthorizedHttp]] = LifoQueue()
"""The connections no request is using: when each was last used, and who it is signed in as."""


@contextmanager
def _connection() -> Generator[AuthorizedHttp]:
    """An open connection to Google for one request, which no other has until it is done.

    `httplib2`'s can't be shared by two threads at once,
    but each can be used again, by any thread, which saves opening another for every request.
    One a request failed on is not used again.
    """
    credentials = _credentials()
    connection: AuthorizedHttp | None = None
    while connection is None:
        try:
            used, whose, idle = _IDLE.get_nowait()
        except Empty:
            connection = AuthorizedHttp(credentials, http=build_http())
        else:
            if whose is credentials and monotonic() - used < IDLE_LIFETIME.total_seconds():
                connection = idle
    yield connection
    _IDLE.put((monotonic(), credentials, connection))


def _answer(request: HttpRequest) -> object:
    """What Google answers `request`."""
    with _connection() as connection:
        return request.execute(http=connection)


def fetch_document(doc_id: str, suggestions: str = "rejected") -> JsonObject:
    """The whole document, every tab included, suggestions resolved."""
    request = _documents().get(
        documentId=doc_id,
        includeTabsContent=True,
        suggestionsViewMode=SUGGESTIONS[suggestions],
    )
    try:
        return json_object(_answer(request))
    except Exception as e:
        raise FetchFailed(_explain(e)) from e


SUGGESTION_KEYS = (
    "suggestedInsertionIds",
    "suggestedDeletionIds",
    "suggestedTextStyleChanges",
    "suggestedParagraphStyleChanges",
    "suggestedBulletChanges",
    "suggestedPositionedObjectPropertiesChanges",
    "suggestedInlineObjectPropertiesChanges",
)
"""Where a suggestion leaves its id, whatever kind of change it is.

The insertion and deletion keys hold a list of ids;
the rest hold an object keyed by id.
Both are read for their ids and not for what they say,
because the question is how many suggestions are open rather than what they propose.
"""


def open_suggestions(doc_id: str, tab: str | None = None) -> int | None:
    """How many suggestions are still open on `tab`.

    A second request, because the first cannot answer it:
    the build asks for `PREVIEW_WITHOUT_SUGGESTIONS`, which resolves them away
    and leaves nothing behind to count.

    Counted by id rather than by occurrence.
    One suggestion touching a sentence marks every run in it,
    which is 240 insertion marks for a document with far fewer suggestions in it.

    Reading them needs more than reading the document does:
    an account with view access, which is what CI's service account is,
    is told it does not have permission.
    That is a question this cannot answer rather than a build that cannot run,
    so it is `None` and the caller keeps whatever the last answer was.
    """
    try:
        document = fetch_document(doc_id, suggestions="inline")
    except FetchFailed:
        return None
    return len(_suggestion_ids(select_tab(document, tab)))


def _suggestion_ids(node: object) -> set[str]:
    """Every suggestion id anywhere under `node`."""
    found: set[str] = set()
    if isinstance(node, dict):
        for key, value in node.items():
            if key not in SUGGESTION_KEYS:
                found |= _suggestion_ids(value)
            elif isinstance(value, (list, dict)):
                # A list of ids, or an object keyed by them:
                # iterating either yields the ids, which is all that is wanted.
                found.update(str(i) for i in value)
    elif isinstance(node, list):
        for item in node:
            found |= _suggestion_ids(item)
    return found


EXPORT_ATTEMPTS = 3
"""How many times to ask for a tab's text before giving up on it.

The export answers an ordinary request with a sign-in page often enough
that one failure says nothing about the next.
"""


def open_comments_on_tab(doc_id: str, tab: str | None) -> int | None:
    """How many comment threads are open on `tab`, or `None` if that cannot be read.

    Neither API carries this.
    Drive holds the comments but knows nothing about tabs,
    and its anchors are opaque ids that appear nowhere in the Docs response,
    so there is nothing to join the two on.
    The document's own text export takes a `tab` parameter and lists,
    after the text, the comments left on that tab, which is the answer.

    It is not an API, and it does not always answer:
    often enough it returns a sign-in page instead, with a 200 beside it,
    and a run that took that at its word would report a document under review
    as clean. Hence the shape check, the retries,
    and `None` rather than a zero this cannot stand behind.
    """
    session = AuthorizedSession(_credentials())
    url = f"https://docs.google.com/document/d/{doc_id}/export"
    params = {"format": "txt"}
    if bool(tab):
        params["tab"] = tab

    for _ in range(EXPORT_ATTEMPTS):
        response = session.get(url, params=params, timeout=180)
        text = response.text
        # The export writes a byte order mark and then the document.
        # Anything else is not the document, whatever the status says.
        if response.status_code == 200 and text.startswith("\ufeff"):
            # Each comment on the tab is listed after the text as `[a] what it says`.
            return len(re.findall(r"^\[[a-z]+\]", text, re.MULTILINE))
    return None


def modified_time(doc_id: str) -> str | None:
    """When Drive last saw this document edited, or `None` if it will not say.

    The cheapest question there is about a document: half a second,
    against two for the document itself and another two for its suggestions.
    Proposing, accepting, or rejecting a suggestion is editing, so a document
    that has not moved has the same text and suggestions as the last build saw.

    Comments are not editing, and do not move it. They are counted every time.

    `None` rather than a raised error: not knowing whether a document changed
    is a reason to fetch it, which is what this was trying to avoid
    and not something it may decide against.
    """
    try:
        modified = _drive_file(doc_id, "modifiedTime").get("modifiedTime")
        return modified if isinstance(modified, str) else None
    except Exception as e:
        # Broad on purpose, and building the client is inside it:
        # every way of not getting an answer is the same answer here,
        # which is that this build does not know and will fetch.
        #
        # Said on the console, not recorded into the response: it is about this
        # run, and `console.write` takes the bar's lock, so a worker thread may say it.
        # An `HttpError`'s string carries the status and the reason.
        console.write(
            console.warning(
                "could not ask Drive when {} was last edited ({}: {})",
                Shown(doc_id),
                type(e).__name__,
                str(e),
            ),
        )
        return None


def is_current(saved: JsonObject, edited: str | None, suggestions: str) -> bool:
    """Whether the response `saved` is of its document as this build wants it.

    Three questions, and a no to any of them is a fetch.
    Whether the document has been edited since: `edited` is when Drive says it last was.
    Whether it was saved with the suggestions resolved the way this run
    resolves them, which `modifiedTime` cannot see and the response itself says.
    And whether it is the shape a build writes today,
    because a response saved before a key was added is missing that key,
    and no amount of asking Drive would turn that up.

    Never one that was missing, unreadable, or written
    before a build recorded what it is of: all reasons to fetch.
    """
    return bool(
        edited
        and saved.get("modifiedTime") == edited
        and saved.get("suggestions") == suggestions
        # Otherwise written by an older version of this code, in a shape it no longer
        # writes. The document did not change; what a build makes of it did.
        and saved.get("format") == RESPONSE_FORMAT
    )


def fetch(
    ref: str,
    tab: str | None = None,
    suggestions: str = "rejected",
    cached: Path | None = None,
) -> JsonObject:
    doc_id, url_tab = parse_ref(ref)
    wanted = tab or url_tab
    ambient = _ambient_credentials() is not None
    # The questions about a document overlap, because none of them waits on
    # another's answer and each is most of a second to Google and back.
    # Two workers: the charts and the suggestions, alongside the document
    # this thread asks for itself.
    with ThreadPoolExecutor(max_workers=2) as pool:
        # Asked whether or not the document was edited: editing the sheet does not edit it.
        # Of the charts the last build saw, before knowing whether the document has others now,
        # which it seldom does.
        saved = saved_response(cached) if cached is not None else {}
        expected = chart_references(saved)
        previous = saved_charts(saved)
        reading = console.submit(pool, linked_charts, expected, previous) if expected else None
        # Read before the document, so one edited while it was being fetched
        # reads as changed next time rather than as current.
        edited = modified_time(doc_id)
        # Not asked again about a document that has not been edited:
        # proposing, accepting, or rejecting a suggestion is editing it,
        # so the count in the response being reused is still the count.
        suggesting = None
        if is_current(saved, edited, suggestions):
            document = saved
        else:
            if not ambient:
                suggesting = pool.submit(open_suggestions, doc_id, wanted)
            document = select_tab(fetch_document(doc_id, suggestions), wanted)
            # What this response is of, so the next build can tell whether it is the one it wants.
            document["suggestions"] = suggestions
            if bool(edited):
                document["modifiedTime"] = edited
        references = chart_references(document)
        charts = (
            reading.result()
            if reading is not None and references == expected
            else linked_charts(references, previous)
        )
        if charts:
            document[LINKED_CHARTS] = charts
        else:
            document.pop(LINKED_CHARTS, None)
        # Recorded into the response rather than warned about here, so a build from
        # a saved response writes the same page as the build that fetched it.
        # Only what could actually be read: a key left out is one the last answer
        # stands for, which `build_one` carries over from the saved response.
        if ambient:
            # A service account is refused the suggestions outright, and for
            # comments the export answers with a document it cannot see any in,
            # which is a confident nought no retry would catch.
            #
            # Said out loud, because `google.auth.default` finds
            # `gcloud auth application-default login` as well as a credentials file
            # named by the environment, so a machine that acquires one would otherwise stop
            # counting these silently.
            console.write(
                console.note(
                    "not asking about suggestions or comments: this is a service account, "
                    "which cannot see either; keeping the counts from the last build that could"
                ),
            )
            return document
        if suggesting is not None:
            suggested = suggesting.result()
            if suggested is not None:
                document["openSuggestions"] = suggested
    return document


def open_comments(ref: str) -> int | None:
    """How many comment threads are open on the tab `ref` names, or `None` if that cannot be read.

    Asked apart from `fetch`, since it takes longer than everything `fetch` asks,
    and nothing a build does with the document before checking it waits on the answer.

    Not asked by a service account, which `fetch` says.

    Nor of a document nobody has edited or commented on since the last count, which still stands.
    """
    if _ambient_credentials() is not None:
        return None
    doc_id, tab = parse_ref(ref)
    name = f"comments:{doc_id} {tab or ''}"
    counted = recall(name)
    began = datetime.now(UTC)
    try:
        edited = str(_drive_file(doc_id, "modifiedTime").get("modifiedTime", ""))
        stands = (
            bool(edited)
            and counted.get("edited") == edited
            and not _commented_since(doc_id, counted["began"])
        )
    except Exception:
        # Broad on purpose, as `modified_time`'s is: not knowing is a reason to count them.
        edited = ""
        stands = False
    if stands:
        return int(counted["open"])
    threads = open_comments_on_tab(doc_id, tab)
    if threads is not None and edited:
        since = (began - COMMENT_LAG).isoformat(timespec="seconds").replace("+00:00", "Z")
        remember(name, open=str(threads), edited=edited, began=since)
    return threads


COMMENT_LAG = timedelta(minutes=5)
"""How long before a count a comment may have been made and not be in it,
as the export may not have it yet."""


def _commented_since(doc_id: str, since: str) -> bool:
    """Whether a comment on the document was made, answered, resolved, or deleted after `since`.

    Each of those moves the comment's `modifiedTime`.
    """
    comments = cast(_Comments, _client("drive", "v3", "comments"))
    request = comments.list(
        fileId=doc_id,
        startModifiedTime=since,
        includeDeleted=True,
        pageSize=1,
        fields="comments(id)",
    )
    return bool(json_object(_answer(request))["comments"])


def live_document(ref: str, suggestions: str) -> JsonObject:
    """The document as it is now, for the URIs of its images and nothing else.

    None of what `fetch` asks besides: the build it is for takes its text,
    its charts, and its counts from a saved response.
    """
    doc_id, tab = parse_ref(ref)
    return select_tab(fetch_document(doc_id, suggestions), tab)


def saved_response(cached: Path) -> JsonObject:
    """The response the last build saved in `cached`, or an empty one if it cannot be read."""
    try:
        saved = json.loads(cached.read_text())
    except OSError, ValueError:
        return {}
    return saved if isinstance(saved, dict) else {}


def saved_charts(saved: JsonObject) -> JsonObject:
    """The records of linked charts in the response `saved`, by the inline object's id."""
    records = saved.get(LINKED_CHARTS)
    return records if isinstance(records, dict) else {}


type ChartReferences = dict[str, list[tuple[str, int]]]
"""The charts linked from each spreadsheet, by its id: each inline object's id, and the chart's."""


def chart_references(document: JsonObject) -> ChartReferences:
    """Every chart `document` links from Sheets."""
    wanted: ChartReferences = {}
    for object_id, inline in sorted(document.get("inlineObjects", {}).items()):
        embedded = inline.get("inlineObjectProperties", {}).get("embeddedObject", {})
        reference = chart_reference(embedded)
        if reference is not None:
            wanted.setdefault(reference[0], []).append((object_id, reference[1]))
    return wanted


def linked_charts(wanted: ChartReferences, previous: JsonObject) -> dict[str, LinkedChart]:
    """What Sheets says of each of the charts `wanted`, by the inline object's id.

    A chart that cannot be read is recorded as such, saying why,
    rather than failing the fetch: the document still has its picture of it.
    Only a failure that may pass keeps the record the last build saved, `previous`:
    a timeout, a server error, or a connection that dropped.
    Anything else, the spreadsheet or chart gone, the account refused, or an answer
    that is not shaped as Sheets shapes them, is how the chart is, and is recorded unread.
    A failure that may pass must not write "could not be read" over a good record,
    which would swap a drawn chart for Docs' picture of it until the next build that could read it.

    The spreadsheet's `.xlsx` export, which names the series, is read once for all its charts,
    and only where one of them is a kind this draws.
    Where it cannot be read in a way that may pass, each chart is matched
    to the chart in the export the last build matched it to, as `previous` saved it.
    """
    if not wanted:
        return {}
    # Each spreadsheet at once, and its export with it.
    with ThreadPoolExecutor(max_workers=2 * len(wanted)) as pool:
        reading = [
            console.submit(pool, _spreadsheet_charts, spreadsheet_id, linked, previous, pool)
            for spreadsheet_id, linked in wanted.items()
        ]
        return {object_id: chart for read in reading for object_id, chart in read.result().items()}


def _spreadsheet_charts(
    spreadsheet_id: str,
    linked: list[tuple[str, int]],
    previous: JsonObject,
    pool: ThreadPoolExecutor,
) -> dict[str, LinkedChart]:
    """`linked_charts` for the charts `linked` from one spreadsheet."""
    charts: dict[str, LinkedChart] = {}
    # Read before the charts and the export, so an edit made between them
    # reads as changed next time rather than as current.
    version = pool.submit(_version, spreadsheet_id)
    try:
        book = spreadsheet_charts(spreadsheet_id)
    except Exception as e:
        # Broad on purpose, as `modified_time`'s is: every way of not reading it
        # is the same answer, a chart drawn from nothing, which keeps its picture.
        for object_id, chart_id in linked:
            charts[object_id] = _unread(e, spreadsheet_id, chart_id, object_id, previous)
        return charts
    values = partial(formatted_values, spreadsheet_id)
    hidden = partial(hidden_dimensions, spreadsheet_id)
    export = cache(partial(_read_export, spreadsheet_id, book, version))
    for object_id, chart_id in linked:
        exported = partial(_export_for, export, spreadsheet_id, chart_id, object_id, previous)
        try:
            charts[object_id] = read_chart(spreadsheet_id, chart_id, book, values, hidden, exported)
        except Exception as e:
            charts[object_id] = _unread(e, spreadsheet_id, chart_id, object_id, previous)
    return charts


def _version(file_id: str) -> str:
    """The number Drive gives a file another of with each change to it, or nothing if it won't say.

    It moves within a minute or two of an edit to a spreadsheet,
    mostly sooner than `modifiedTime`, and not when a formula is only calculated again.
    """
    try:
        return str(_drive_file(file_id, "version").get("version", ""))
    except Exception:
        # Broad on purpose, as `modified_time`'s is: not knowing is a reason to export it.
        return ""


def _read_export(
    spreadsheet_id: str, book: object, version: Future[str]
) -> list[ExportedChart] | Exception:
    """The charts in the spreadsheet's `.xlsx` export, or why they could not be read.

    Exporting one can take Drive many seconds, so the last export stands
    while the spreadsheet is the same `version` and Sheets says the same of its charts, `book`.
    `book` is never late, as `version` is, and has every chart's ranges and colors,
    so only a series' name can be out of date, and only for those minutes.
    """
    try:
        name = f"export:{spreadsheet_id}"
        said = {
            "version": version.result(),
            "charts": hashlib.sha256(json.dumps(book, sort_keys=True).encode()).hexdigest(),
        }
        last = recall(name)
        if said["version"] and said.items() <= last.items():
            kept = kept_file(last["sha256"])
            if kept is not None:
                return exported_charts(kept)
        data = spreadsheet_export(spreadsheet_id)
        charts = exported_charts(data)
        if said["version"]:
            remember(name, sha256=keep_file(data), **said)
        return charts
    except Exception as e:
        # Broad, as the spreadsheet's own is: the chart is drawn either way, named by its cells.
        return e


def _export_for(
    export: Callable[[], list[ExportedChart] | Exception],
    spreadsheet_id: str,
    chart_id: int,
    object_id: str,
    previous: JsonObject,
) -> list[ExportedChart] | str:
    """The charts in the spreadsheet's export to match the chart `object_id` to,
    or why there are none, as the end of a sentence about the export.

    Where the export cannot be read in a way that may pass, the chart the last build matched,
    so a moment Drive cannot answer does not rename the series.
    """
    got = export()
    if not isinstance(got, Exception):
        return got
    if _may_pass(got) and object_id in previous:
        try:
            kept = saved_chart(previous[object_id])
        except ValueError:
            kept = None
        if (
            kept is not None
            and (kept["spreadsheetId"], kept["chartId"]) == (spreadsheet_id, chart_id)
            and kept["exported"] is not None
        ):
            told = console.note(
                "could not read the export of the spreadsheet the chart {} is linked from, "
                "so matching it to what the last build read of it: {}",
                Shown(object_id),
                _explain(got),
            )
            console.write(told)
            return [kept["exported"]]
    return f"could not be read: {_explain(got)}"


def _unread(
    error: Exception, spreadsheet_id: str, chart_id: int, object_id: str, previous: JsonObject
) -> LinkedChart:
    """The record of a chart that could not be read, for the reason `error`.

    The last build's record of it where the failure is one that may pass, and there is one.
    """
    if _may_pass(error) and object_id in previous:
        try:
            kept = saved_chart(previous[object_id])
        except ValueError:
            kept = None
        if kept is not None and (kept["spreadsheetId"], kept["chartId"]) == (
            spreadsheet_id,
            chart_id,
        ):
            if kept["failed"]:
                told = console.note(
                    "could not read the chart {} from Sheets, and the last build could not "
                    "either, so it stays unread: {}",
                    Shown(object_id),
                    _explain(error),
                )
            else:
                told = console.note(
                    "could not read the chart {} from Sheets, so keeping what the last build "
                    "read of it: {}",
                    Shown(object_id),
                    _explain(error),
                )
            console.write(told)
            return kept
    return failed(spreadsheet_id, chart_id, _explain(error))


def _may_pass(error: Exception) -> bool:
    """Whether `error` is a failure that may pass on its own, so a later build may read the chart.

    A timeout, a dropped connection, a rate limit, or a server error is.
    Anything else is not, and is how the chart is: a refusal, a missing sheet,
    or an answer from Sheets that is not shaped as it shapes them, a `ValueError`.
    """
    if isinstance(error, HttpError):
        status = int(error.status_code)
        return status in TRANSIENT_STATUSES or status >= 500
    return isinstance(error, OSError | HttpLib2Error | TransportError)


TRANSIENT_STATUSES = frozenset({408, 429})
"""The answers from Sheets other than a server error that a later request may not get."""


def spreadsheet_charts(spreadsheet_id: str) -> object:
    """Every sheet's title and id and every chart's spec, as `spreadsheets.get` answers.

    With `drive.readonly`, which covers reading a spreadsheet, so no new consent.
    """
    fields = "sheets(properties(sheetId,title),charts(chartId,spec))"
    request = _spreadsheets().get(spreadsheetId=spreadsheet_id, fields=fields)
    return _answer(request)


def formatted_values(spreadsheet_id: str, ranges: list[str]) -> object:
    """What each cell of `ranges` shows, as the sheet formats it, as `values.batchGet` answers.

    Formatted, so a currency and its commas reach the chart's axis as the sheet writes them.
    `batchGet` rather than `spreadsheets.get` with its grid data,
    which would carry every cell's formatting as well, for the values alone.
    """
    request = (
        _spreadsheets()
        .values()
        .batchGet(
            spreadsheetId=spreadsheet_id,
            ranges=ranges,
            valueRenderOption="FORMATTED_VALUE",
            majorDimension="ROWS",
        )
    )
    return _answer(request)


def hidden_dimensions(spreadsheet_id: str, ranges: list[str]) -> object:
    """Which rows and columns of each of `ranges` are hidden, as `spreadsheets.get` answers.

    The field mask asks for nothing but that, so no cell comes back with it.
    """
    fields = (
        "sheets(properties(sheetId),data(startRow,startColumn,"
        "rowMetadata(hiddenByUser,hiddenByFilter),columnMetadata(hiddenByUser,hiddenByFilter)))"
    )
    request = _spreadsheets().get(spreadsheetId=spreadsheet_id, ranges=ranges, fields=fields)
    return _answer(request)


XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
"""The MIME type of an `.xlsx` file, which Drive exports a spreadsheet as."""


def spreadsheet_export(spreadsheet_id: str) -> bytes:
    """The spreadsheet as an `.xlsx` file, as Drive's `files.export` makes it.

    Read for its charts, which name their series where the Sheets API does not.
    With `drive.readonly`, as the spreadsheet's own reads are.
    """
    request = _files().export(fileId=spreadsheet_id, mimeType=XLSX)
    content = _answer(request)
    if not isinstance(content, bytes):
        raise ValueError(f"expected a file's bytes, not {type(content).__name__}")
    return content


def download_drive_file(file_id: str) -> bytes:
    """The raw bytes of a Drive file, downloaded only if no build has one that hashes the same."""
    try:
        # A file uploaded long enough ago has only the MD5.
        sums = _drive_file(file_id, "sha256Checksum,md5Checksum")
        md5 = str(sums.get("md5Checksum", ""))
        digest = str(sums.get("sha256Checksum") or sha256_of_md5(md5))
        kept = kept_file(digest)
        if kept is not None:
            return kept
        request = _files().get_media(fileId=file_id)
        content = _answer(request)
        if not isinstance(content, bytes):
            raise ValueError(f"expected a file's bytes, not {type(content).__name__}")
        keep_file(content, md5=md5)
        return content
    except Exception as e:
        raise FetchFailed(_explain(e)) from e


def drive_file_type(file_id: str) -> str:
    """What kind of file a Drive file is, as its MIME type.

    A Drive link says nothing about what it links: an embed needs to know it
    is a video before it can play one.
    """
    return _drive_file_field(file_id, "mimeType")


def drive_file_name(file_id: str) -> str:
    """What a Drive file is called in Drive, which a link to it does not say either."""
    return _drive_file_field(file_id, "name")


def _drive_file_field(file_id: str, field: str) -> str:
    """One `field` of what Drive knows about a file."""
    try:
        return json_str(_drive_file(file_id, field)[field])
    except Exception as e:
        raise FetchFailed(_explain(e)) from e


def _drive_file(file_id: str, fields: str) -> dict[str, object]:
    """What Drive knows about a file, only `fields` of it."""
    request = _files().get(fileId=file_id, fields=fields)
    return json_object(_answer(request))
