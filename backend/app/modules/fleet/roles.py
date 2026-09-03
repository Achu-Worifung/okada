"""Who may do what inside a fleet's console.

Three roles rather than a permission matrix, because a twenty-rider fleet in
Accra has an owner, the people who work the board, and whoever needs to look
without being able to break something. Anything finer would be configuration
nobody sets.

The ladder is strict: an owner can do everything a dispatcher can, and a
dispatcher everything a viewer can. Expressing it as a rank rather than a set of
grants is what makes ``require_role(FleetRole.DISPATCHER)`` readable at a route
— "this needs at least a dispatcher" — and stops a role being accidentally
granted a power its senior lacks.
"""
from __future__ import annotations

from collections.abc import Callable

from app.core.exceptions import ForbiddenError
from app.modules.enums import FleetRole
from app.modules.fleet.deps import CurrentFleetUser
from app.modules.fleet.models import FleetUser

_RANK: dict[FleetRole, int] = {
    FleetRole.VIEWER: 0,
    FleetRole.DISPATCHER: 1,
    FleetRole.OWNER: 2,
}


def require_role(minimum: FleetRole) -> Callable[[FleetUser], FleetUser]:
    """A dependency that refuses anyone below ``minimum``.

    Returns 403 rather than 404, deliberately, and this is the one place in the
    console where that is right: the caller is inside the correct fleet and the
    resource plainly exists — what is missing is their authority over it, and
    saying so is how they know to ask their owner rather than file a bug.
    Everywhere else, a row belonging to another tenant answers 404, because
    there confirming existence is itself the leak.
    """

    def dependency(user: CurrentFleetUser) -> FleetUser:
        if _RANK[user.role] < _RANK[minimum]:
            raise ForbiddenError(
                f"This needs {minimum.value} access. Ask an owner of your fleet.",
                details={"required": minimum.value, "held": user.role.value},
            )
        return user

    return dependency
