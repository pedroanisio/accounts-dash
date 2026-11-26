"""Errors that are meant for the person using the tool."""


class UserError(Exception):
    """A problem the person can fix; the message is shown to them."""


class NotFound(UserError):
    """The request names something that is not there (any more)."""


class Conflict(UserError):
    """The request arrived too late: something else already dealt with it."""
