"""Strict construction of a component's Params dataclass from TOML values."""
import dataclasses
import difflib
import typing

_SIMPLE = (int, float, str, bool, list, dict)


def _type_ok(value, hint) -> bool:
    origin = typing.get_origin(hint) or hint
    if origin not in _SIMPLE:
        return True  # complex hints: left to the component's __post_init__
    if origin is float:
        return isinstance(value, (int, float)) and not isinstance(value, bool)
    if origin is int:
        return isinstance(value, int) and not isinstance(value, bool)
    return isinstance(value, origin)


def build_params(params_cls, raw: dict, where: str):
    """Returns (params_or_None, problems). Reports unknown/missing/mistyped keys together."""
    problems = []
    fields = {f.name: f for f in dataclasses.fields(params_cls)}
    hints = typing.get_type_hints(params_cls)

    for key in raw:
        if key not in fields:
            close = difflib.get_close_matches(key, fields, n=1)
            hint = f" (did you mean '{close[0]}'?)" if close else ""
            problems.append(f"{where}.{key}: unknown parameter{hint}")
    for name, f in fields.items():
        has_default = f.default is not dataclasses.MISSING or f.default_factory is not dataclasses.MISSING #it allows None as a default value
        if name not in raw:
            if not has_default:
                problems.append(f"{where}.{name}: required parameter is missing")
        elif not _type_ok(raw[name], hints.get(name)):
            problems.append(f"{where}.{name}: expected {hints[name]}, got {type(raw[name]).__name__} {raw[name]!r}")
    if problems:
        return None, problems

    try:
        return params_cls(**raw), []
    except (ValueError, TypeError) as exc:  # range checks from __post_init__
        return None, [f"{where}: {exc}"]


def params_to_dict(params) -> dict:
    return dataclasses.asdict(params)
