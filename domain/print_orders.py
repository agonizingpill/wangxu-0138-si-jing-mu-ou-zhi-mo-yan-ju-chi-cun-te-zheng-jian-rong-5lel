"""Alias module: season print orders (付印单) are implemented in season_print."""
from domain.season_print import (  # noqa: F401
    BROWSE_COMMANDS,
    GET_COMMANDS,
    REVISIONS_COMMANDS,
    SUBMIT_COMMANDS,
    browse,
    current,
    revisions,
    submit,
)

issue_print_order = submit
get_print_order = current
browse_print_orders = browse
