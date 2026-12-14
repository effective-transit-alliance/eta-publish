"""`eta-publish drafts viewers`: who may sign in to the drafts site.

The commands; what they read and change in Cloudflare is `access.py`'s.
"""

from typing import Annotated

from typer import Argument, Typer, echo

from .drafts import refuse
from .preview import Refused

# Only for these commands, so no other command loads `requests` for them.
lazy from .access import ViewersFailed, added, listed

viewers = Typer(
    help='Who may sign in to the drafts site: the Cloudflare Access policy "ETA viewers".',
    no_args_is_help=True,
)

# Named before `list` below takes the builtin's name in this module.
Emails = Annotated[list[str], Argument(help="addresses to let sign in, outside `etany.org`")]


@viewers.command()
def list() -> None:
    """Print each rule of the policy that lets someone sign in, one per line.

    An address as itself, and a whole domain as `@domain`.
    Needs the local Cloudflare token, which can see Access; CI's cannot.
    """
    what = "drafts viewers list"
    try:
        rules = listed()
    except (Refused, ViewersFailed) as e:
        refuse(str(e), what)
    for rule in rules:
        echo(rule)


@viewers.command(no_args_is_help=True)
def add(emails: Emails) -> None:
    """Let each address sign in to the drafts site, by adding it to the policy.

    The policy's other rules and settings are sent back as they were.
    An address the policy already allows, in any case, is not added, and nothing is sent
    when there is none to add.
    Needs the local Cloudflare token, which can edit Access; CI's cannot.
    """
    what = "drafts viewers add"
    try:
        result = added(emails)
    except (Refused, ViewersFailed) as e:
        refuse(str(e), what)
    for email in result["added"]:
        echo(f"added {email}")
    for email in result["already"]:
        echo(f"already allowed: {email}")
    if not result["added"]:
        echo("nothing to add; the policy is unchanged")
    echo("now allowed:")
    for rule in result["now"]:
        echo(f"  {rule}")
