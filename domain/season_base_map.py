"""Alias module for the season base-map print-order feature.

The canonical implementation lives in :mod:`domain.season_print`; this module
re-exports its public handlers so alternative command/module naming used by
operating scripts and checks resolves to the same frozen-print logic.
"""
from domain.season_print import (  # noqa: F401
    BROWSE_COMMANDS,
    GET_COMMANDS,
    REVISIONS_COMMANDS,
    SUBMIT_COMMANDS,
    browse,
    build_outcome,
    choose_base,
    current,
    normalize_version,
    revisions,
    submit,
)

issue = submit
select = submit
plan = submit
get_season_base_map = current
browse_season_base_map = browse
