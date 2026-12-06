"""JSON values read as the type they should have, checked rather than assumed.

`json.loads`, a response's `.json()`, and the Docs JSON all give `Any`,
which a precise type takes without a word even when the value is something else.
Each of these checks the value at the point it becomes typed,
and raises `ValueError` where it is not that type,
the same error a reply that is not JSON at all raises.
"""


def json_str(value: object) -> str:
    """`value`, which must be a JSON string."""
    if not isinstance(value, str):
        raise ValueError(f"expected a JSON string, not {type(value).__name__}")
    return value


def json_number(value: object) -> int | float:
    """`value`, which must be a JSON number."""
    if isinstance(value, bool) or not isinstance(value, int | float):
        raise ValueError(f"expected a JSON number, not {type(value).__name__}")
    return value


def json_int(value: object) -> int:
    """`value`, which must be a JSON number with no fraction, as a count or an id is."""
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError(f"expected a JSON integer, not {type(value).__name__}")
    return value


def json_list(value: object) -> list[object]:
    """`value`, which must be a JSON array, as a new list."""
    if not isinstance(value, list):
        raise ValueError(f"expected a JSON array, not {type(value).__name__}")
    # Not `list(value)`, which keeps the items' type unknown rather than `object`.
    return [item for item in value]


def json_object(value: object) -> dict[str, object]:
    """`value`, which must be a JSON object, as a new dict."""
    if not isinstance(value, dict):
        raise ValueError(f"expected a JSON object, not {type(value).__name__}")
    checked: dict[str, object] = {}
    for key, item in value.items():
        if not isinstance(key, str):
            raise ValueError(f"expected a JSON object's key, not {type(key).__name__}")
        checked[key] = item
    return checked
