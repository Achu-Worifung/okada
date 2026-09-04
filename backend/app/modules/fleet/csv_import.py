"""Bulk job intake from a spreadsheet.

A Ghanaian fleet's dispatch today is a WhatsApp list or a spreadsheet somebody
retypes into a phone. Meeting that where it is worth more than the Partner API,
because the fleets who need this most are exactly the ones with nobody to write
an integration.

**All-or-nothing, and that is the whole design.** A file with a bad row imports
nothing and names the row. A half-import is worse than a rejection: the
dispatcher cannot tell which half went in, and the only safe recovery is to
check every row by hand or risk booking a delivery twice — which is a real rider
sent to a real address for a package that is already gone.
"""
from __future__ import annotations

import csv
import io

from pydantic import BaseModel, ValidationError

from app.modules.deliveries.schemas import DeliveryCreate
from app.modules.enums import PackageSize, PaymentMethod, VerificationMethod

#: What a fleet must supply per row. Everything else on ``DeliveryCreate`` has a
#: sensible default, and a fifteen-column template is a template nobody fills in.
REQUIRED_COLUMNS = (
    "pickup_address",
    "pickup_lat",
    "pickup_lng",
    "dropoff_address",
    "dropoff_lat",
    "dropoff_lng",
    "recipient_name",
    "recipient_phone",
)

OPTIONAL_COLUMNS = (
    "package_size",
    "package_description",
    "verification_method",
)

#: One import is one dispatcher's morning, not a data migration. A cap here is
#: also the first defence on provider spend — see the plan's §3.4 point 7.
MAX_ROWS = 500


class ImportRowError(BaseModel):
    """One reason one row was refused, in the words the dispatcher needs.

    ``row`` counts the way a spreadsheet does — the header is row 1, so the
    number here is the one they can actually click on.
    """

    row: int
    field: str | None = None
    message: str


class RowFieldError(ValueError):
    """A refusal that knows which column it is about.

    A plain ``ValueError`` loses that: the message names the column in prose,
    but ``ImportRowError.field`` comes back null, so the console can tell the
    dispatcher *which row* is wrong and not *which cell*. On a twelve-column
    file that is the difference between a fix and a hunt.
    """

    def __init__(self, field: str, message: str) -> None:
        self.field = field
        super().__init__(message)


class CsvImportError(Exception):
    """The file was refused. Carries every reason, not just the first.

    Reporting one error at a time turns a ten-mistake file into ten upload
    cycles, which is how a fleet decides the feature does not work.
    """

    def __init__(self, errors: list[ImportRowError]) -> None:
        self.errors = errors
        super().__init__("The file was not imported.")


def _clean(row: dict[str, str | None]) -> dict[str, str]:
    return {
        (k or "").strip().lower(): (v or "").strip()
        for k, v in row.items()
        if k is not None
    }


def parse_jobs(content: str) -> list[DeliveryCreate]:
    """Validate an entire CSV into bookable jobs, or raise with every reason.

    Nothing is created here — the caller books the returned list. Parsing and
    booking are separate so the all-or-nothing promise is structural: there is
    no point in the flow where some rows exist and others have not been checked.
    """
    reader = csv.DictReader(io.StringIO(content))
    if reader.fieldnames is None:
        raise CsvImportError(
            [ImportRowError(row=1, message="The file is empty.")]
        )

    header = {(name or "").strip().lower() for name in reader.fieldnames}
    missing = [c for c in REQUIRED_COLUMNS if c not in header]
    if missing:
        raise CsvImportError(
            [
                ImportRowError(
                    row=1,
                    field=column,
                    message=f"The file has no '{column}' column.",
                )
                for column in missing
            ]
        )

    jobs: list[DeliveryCreate] = []
    errors: list[ImportRowError] = []
    for index, raw in enumerate(reader, start=2):  # row 1 is the header
        if len(jobs) + len(errors) >= MAX_ROWS:
            errors.append(
                ImportRowError(
                    row=index,
                    message=f"Import at most {MAX_ROWS} jobs at a time.",
                )
            )
            break
        values = _clean(raw)
        if not any(values.values()):
            continue  # a trailing blank line is not a mistake
        try:
            jobs.append(_to_job(values))
        except ValidationError as caught:
            errors.extend(
                ImportRowError(
                    row=index,
                    field=str(detail["loc"][0]) if detail["loc"] else None,
                    message=detail["msg"],
                )
                for detail in caught.errors()
            )
        except RowFieldError as caught:
            errors.append(
                ImportRowError(row=index, field=caught.field, message=str(caught))
            )
        except ValueError as caught:
            errors.append(ImportRowError(row=index, message=str(caught)))

    if errors:
        raise CsvImportError(errors)
    if not jobs:
        raise CsvImportError(
            [ImportRowError(row=1, message="The file has no jobs in it.")]
        )
    return jobs


def _to_job(values: dict[str, str]) -> DeliveryCreate:
    return DeliveryCreate(
        pickup_address=values["pickup_address"],
        pickup_lat=_coordinate(values, "pickup_lat"),
        pickup_lng=_coordinate(values, "pickup_lng"),
        dropoff_address=values["dropoff_address"],
        dropoff_lat=_coordinate(values, "dropoff_lat"),
        dropoff_lng=_coordinate(values, "dropoff_lng"),
        recipient_name=values["recipient_name"],
        recipient_phone=values["recipient_phone"],
        package_size=_choice(values, "package_size", PackageSize, PackageSize.SMALL),
        package_description=values.get("package_description") or None,
        verification_method=_choice(
            values, "verification_method", VerificationMethod, VerificationMethod.NONE
        ),
        # The fleet collects from its own customer however it already does.
        # Nothing about this import puts money through us.
        payment_method=PaymentMethod.CASH,
    )


def _coordinate(values: dict[str, str], field: str) -> float:
    raw = values.get(field, "")
    try:
        return float(raw)
    except ValueError:
        raise RowFieldError(
            field, f"'{raw}' is not a coordinate — {field} needs a number like 5.6037."
        ) from None


def _choice(values: dict[str, str], field: str, enum, default):  # noqa: ANN001, ANN202
    raw = values.get(field, "")
    if not raw:
        return default
    try:
        return enum(raw.lower())
    except ValueError:
        allowed = ", ".join(member.value for member in enum)
        raise RowFieldError(
            field, f"'{raw}' is not a valid {field} — use one of: {allowed}."
        ) from None
