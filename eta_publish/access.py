"""Who may sign in to the drafts site: the Cloudflare Access policy "ETA viewers".

The policy's `include` rules allow everyone at `etany.org`, and a few addresses outside it,
which are kept out of this public repository,
so they are read from the policy and never written here.
Only `include` is changed: Cloudflare's update replaces the whole policy,
so every other field the policy holds is sent back exactly as it was read.
"""

from typing import TypedDict

lazy from requests import RequestException, Session

from .json_values import json_list, json_object, json_str
from .preview import ACCOUNT_ID, token

POLICY_ID = "bb6907a2-b660-4d4a-b76b-659b536877c7"
"""The Access policy "ETA viewers", which the `eta-drafts` application uses.

Named here for the reason `ACCOUNT_ID` is: it is in every dashboard URL, and is not a credential.
"""

POLICY_URL = (
    f"https://api.cloudflare.com/client/v4/accounts/{ACCOUNT_ID}/access/policies/{POLICY_ID}"
)

READ_ONLY = ("id", "uid", "created_at", "updated_at", "reusable", "app_count", "account_id")
"""What a policy is read with and the update does not take.

The API reference names all but `uid`, which the live policy has too, equal to its `id`.
"""

TIMEOUT = 30


class EmailInner(TypedDict):
    email: str


class EmailRule(TypedDict):
    """An `include` rule that allows one address."""

    email: EmailInner


Rule = dict[str, object]
"""An `include` rule as Cloudflare sends it: an `email`, an `email_domain`, or anything else."""

Policy = dict[str, object]
"""The policy as read, every field of it, since the update replaces all of them."""


class ViewersFailed(Exception):
    """Cloudflare could not be reached, refused, or answered with something else than a policy."""


def _fetch(http: Session, headers: dict[str, str]) -> Policy:
    response = http.get(POLICY_URL, headers=headers, timeout=TIMEOUT)
    response.raise_for_status()
    return json_object(json_object(response.json())["result"])


def rule_label(rule: Rule) -> str:
    """One `include` rule in a line: an address, `@domain` for a domain, or the rule's kind."""
    for kind, inner in rule.items():
        if kind == "email":
            return json_str(json_object(inner)["email"])
        if kind == "email_domain":
            return "@" + json_str(json_object(inner)["domain"])
        return kind
    return "(empty rule)"


def _include(policy: Policy) -> list[Rule]:
    return [json_object(rule) for rule in json_list(policy["include"])]


def listed(http: Session | None = None) -> list[str]:
    """Every `include` rule of the policy, one label each."""
    try:
        policy = _fetch(http or Session(), _headers())
        return [rule_label(rule) for rule in _include(policy)]
    except (RequestException, ValueError, KeyError) as e:
        raise ViewersFailed(str(e)) from e


class Added(TypedDict):
    added: list[str]
    already: list[str]
    now: list[str]


def added(emails: list[str], http: Session | None = None) -> Added:
    """Allow each of `emails`, which the policy does not allow already.

    Emails are compared without regard to case, which Cloudflare's documentation does not settle,
    so an address that differs from one in the policy only in case is not added again,
    and nor is one at a domain the policy allows whole.
    Nothing is sent when every one is there already.
    """
    http = http or Session()
    headers = _headers()
    try:
        policy = _fetch(http, headers)
        include = _include(policy)
        have = {rule_label(rule).casefold() for rule in include}
        new: list[str] = []
        already: list[str] = []
        for email in emails:
            domain = "@" + email.rpartition("@")[2]
            if email.casefold() in have or domain.casefold() in have:
                already.append(email)
            else:
                have.add(email.casefold())
                new.append(email)
        if new:
            body = {key: value for key, value in policy.items() if key not in READ_ONLY}
            rules: list[Rule] = [*include]
            for email in new:
                rule: EmailRule = {"email": {"email": email}}
                rules.append(json_object(rule))
            body["include"] = rules
            response = http.put(POLICY_URL, headers=headers, json=body, timeout=TIMEOUT)
            response.raise_for_status()
            include = rules
        return {"added": new, "already": already, "now": [rule_label(rule) for rule in include]}
    except (RequestException, ValueError, KeyError) as e:
        raise ViewersFailed(str(e)) from e


def _headers() -> dict[str, str]:
    return {"Authorization": f"Bearer {token()}"}
