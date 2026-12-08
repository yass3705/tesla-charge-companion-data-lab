"""Plan one bounded REVE recovery from an independently verified receipt and report."""
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from typing import NamedTuple


class Decision(NamedTuple):
    kind: str
    retry_at: datetime | None = None
    cursor: tuple[str, int] | None = None


def timestamp(value: str) -> datetime:
    date = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if date.tzinfo is None:
        raise ValueError("REVE timestamp without timezone")
    return date


def retry_after(value: str, generated_at: datetime) -> datetime:
    if isinstance(value, str) and value.isascii() and value.isdecimal():
        return generated_at + timedelta(seconds=int(value))
    dt = parsedate_to_datetime(value)
    if dt.tzinfo is None:
        raise ValueError("REVE Retry-After without timezone")
    return dt


def plan(receipt: dict, report: dict, run: dict, now: datetime) -> Decision:
    """Never infer transport trouble from an unverified, old or malformed receipt.

    The caller must establish run provenance and verify the whole checkpoint ZIP.
    A retry attempt must record retryOf on the next immutable receipt; an
    unresolved second failure must not grant an additional automatic retry.
    """
    try:
        if now.tzinfo is None or receipt["runId"] != run["id"] or receipt["published"] is not False:
            return Decision("blocked")
        if receipt["state"] != "supplier_error" or receipt.get("retryOf") is not None:
            return Decision("blocked")
        if (report["mode"] != "collect" or report["integrationStatus"] != "PRE_INTEGRATION_ONLY"
                or report.get("stoppedAfterError") is not True):
            return Decision("blocked")
        requests, state = report["requests"], report["stateAfter"]
        if (state["complete"] is not False or report["hardRequestLimit"] != 5
                or not 1 <= len(requests) == report["requestsAttempted"] <= 5
                or report["requestsSucceeded"] != len(requests)-1
                or any(row["status"] != 200 or "error" in row for row in requests[:-1])):
            return Decision("blocked")
        last = requests[-1]
        transport = last["error"]["transportExitCode"]
        code = last["status"]
        if type(code) is not int or type(transport) is not int:
            return Decision("blocked")
        if not (code in (502, 503, 504) and transport == 0 or code == 0 and transport == 28):
            return Decision("blocked")
        stream, page = last["stream"], last["page"]
        path, cursor_key = {"tariffs": ("/connectors/tariffs", "nextTariffPage"),
                            "status": ("/evses/operational_status", "nextStatusPage")}[stream]
        if (last["endpoint"] != path or type(page) is not int or page < 1
                or state[cursor_key] != page):
            return Decision("blocked")
        generated = timestamp(report["generatedAt"])
        created = timestamp(run["created_at"])
        quota = timestamp(state["quotaUntil"])
        if not created <= generated < quota or generated > now:
            return Decision("blocked")
        limits = [created + timedelta(hours=1), quota]
        if state.get("cooldownUntil"):
            limits.append(timestamp(state["cooldownUntil"]))
        if "retry-after" in last["headers"]:
            # The report time marks the batch start and may precede the response.
            # The collector writes quotaUntil at response completion plus one hour.
            observed_no_earlier_than = max(generated, quota - timedelta(hours=1))
            limits.append(retry_after(last["headers"]["retry-after"], observed_no_earlier_than))
        bound = max(limits).astimezone(timezone.utc)
        return Decision("retry" if now >= bound else "wait", bound, (stream,page))
    except (AttributeError, IndexError, KeyError, TypeError, ValueError, OverflowError):
        return Decision("blocked")
