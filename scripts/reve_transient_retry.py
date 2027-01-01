"""Plan the few bounded REVE recoveries from independently verified receipts and reports."""
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from typing import NamedTuple


# After a server outage: one page asked again once the hour is over, then three hours and twelve hours later, then a person looks.
PAUSES = (timedelta(0), timedelta(hours=3), timedelta(hours=12))
HOPS = 60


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
    A retry attempt must record retryOf and retries on the next immutable
    receipt: a page that keeps failing gets PAUSES, then nothing more.
    """
    try:
        if now.tzinfo is None or receipt["runId"] != run["id"] or receipt["published"] is not False:
            return Decision("blocked")
        tries = receipt.get("retries", 0)
        if (receipt["state"] != "supplier_error" or type(tries) is not int or not 0 <= tries < len(PAUSES)
                or (type(receipt.get("retryOf")) is int) != (tries > 0)):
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
        limits = [created + timedelta(hours=1), quota, generated + PAUSES[tries]]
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


def admission(run: dict, receipt: dict, fetch, now: datetime):
    """(decision, the run that really failed): later runs only copied its receipt, without asking REVE.

    fetch(run id) gives the verified run, receipt and report of one earlier execution.
    """
    seen = set()
    while receipt.get("state") == "supplier_error" and len(seen) < HOPS:
        if run["id"] in seen or run.get("conclusion") != "failure":
            break
        seen.add(run["id"])
        if receipt["generation"] == receipt["parentGeneration"]:
            generation = receipt["generation"]
            run, receipt, _ = fetch(receipt["parentRunId"])
            if receipt["generation"] != generation:
                break
            continue
        found, receipt, report = fetch(run["id"])
        return plan(receipt, report, found, now), {"run": found["id"], "retries": receipt.get("retries", 0)}
    return Decision("blocked"), None
