"""OPS ROOM Admin API -- Billing page backend.

Shows sales and expenses for the current UTC month, each with month-to-date
and a run-rate projection to the end of the month.

Sales come from Stripe balance transactions (``/v1/balance_transactions``).
Live and test mode use separate keys and every transaction is filtered on its
own ``livemode`` flag, so test payments can never join live totals. Stripe fees
come from the real ``fee`` field of each balance transaction; no fee percentage
is hardcoded. Refunds are included as negative amounts.

Manual costs (Cerebras, AssemblyAI, Azure, ElevenLabs, OCI) are month-to-date
amounts saved server-side in a private JSON file, each with its own currency.
A blank value is stored as null and shown as "not set". Changing a currency
never converts or relabels another item. Stripe fees are never entered by hand.

Yearly fixed costs (Domain) live in the same JSON file under ``yearly``. They
are recurring yearly charges with an amount, a currency, a next charge date and
the auto-renew flag. They are shown with their own yearly total and are not
included in the monthly expense totals.

Secrets are never returned by the API or written to logs. Key state is only
"set / not set" plus the masked last four characters.

Environment:
  STRIPE_SECRET_KEY       live key (or a test key in a test environment)
  STRIPE_TEST_SECRET_KEY  optional test-mode key for the test sales card
  BILLING_DATA_FILE       manual costs JSON (default /opt/opsroom-backups/billing-costs.json)
"""

from __future__ import annotations

import json
import logging
import math
import os
import shutil
import sqlite3
import tempfile
import threading
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

import httpx
from fastapi import APIRouter, Depends, Request
from fastapi.responses import JSONResponse

import server_admin as sa
import usage_meter
from auth import verify_session

_log = logging.getLogger(__name__)
router = APIRouter(prefix="/api/billing", tags=["billing"])

STRIPE_API_BASE = "https://api.stripe.com/v1"
STRIPE_TIMEOUT_SECONDS = 10.0
PAGE_LIMIT = 100
MAX_PAGES = 20

DEFAULT_DATA_FILE = "/opt/opsroom-backups/billing-costs.json"
MAX_AMOUNT = 1_000_000.0
MAX_BODY_BYTES = 8192
CURRENCIES: tuple[str, ...] = ("EUR", "USD", "GBP")
MANUAL_ITEMS: tuple[tuple[str, str], ...] = (
    ("cerebras", "Cerebras"),
    ("assemblyai", "AssemblyAI"),
    ("azure", "Azure (Speech)"),
    ("elevenlabs", "ElevenLabs"),
    ("oci", "OCI"),
)
MANUAL_IDS: tuple[str, ...] = tuple(item_id for item_id, _label in MANUAL_ITEMS)
ITEM_LABELS: dict[str, str] = dict(MANUAL_ITEMS)

YEARLY_ITEMS: tuple[tuple[str, str], ...] = (
    ("domain", "Domain"),
)
YEARLY_IDS: tuple[str, ...] = tuple(item_id for item_id, _label in YEARLY_ITEMS)
DEFAULT_YEARLY: dict[str, dict[str, Any]] = {
    "domain": {
        "name": "opsroom.live",
        "amount": 53.08,
        "currency": "EUR",
        "next_charge": "2027-07-25",
        "auto_renew": False,
    },
}

_lock = threading.Lock()


class StripeError(RuntimeError):
    """A safe error code; never contains a key or raw response body."""


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _err(status: int, code: str, detail: str = "") -> JSONResponse:
    body: dict[str, Any] = {"ok": False, "error": code}
    if detail:
        body["detail"] = detail
    return JSONResponse(status_code=status, content=body, headers={"Cache-Control": "no-store"})


# --------------------------------------------------------------------------- manual costs store


def _data_path() -> Path:
    return Path(os.environ.get("BILLING_DATA_FILE") or DEFAULT_DATA_FILE)


def _default_yearly() -> dict[str, dict[str, Any]]:
    return {item_id: dict(entry) for item_id, entry in DEFAULT_YEARLY.items()}


def _default_settings() -> dict[str, Any]:
    return {
        "currency": "EUR",
        "items": {item_id: None for item_id in MANUAL_IDS},
        "yearly": _default_yearly(),
        "updated_at": "",
        "updated_by": "",
    }


def _read_settings() -> dict[str, Any]:
    settings = _default_settings()
    try:
        path = _data_path()
        if not path.is_file():
            return settings
        raw = json.loads(path.read_text(encoding="utf-8"))
    except Exception as exc:  # noqa: BLE001
        _log.warning("billing: could not read manual costs file: %s", type(exc).__name__)
        return settings
    if not isinstance(raw, dict):
        return settings
    currency = str(raw.get("currency") or "EUR").upper()
    if currency in CURRENCIES:
        settings["currency"] = currency
    items = raw.get("items") if isinstance(raw.get("items"), dict) else {}
    for item_id in MANUAL_IDS:
        value = items.get(item_id)
        if value is None:
            continue
        if isinstance(value, dict):
            amount = value.get("amount")
            item_currency = str(value.get("currency") or settings["currency"]).upper()
            if item_currency not in CURRENCIES:
                item_currency = settings["currency"]
        else:
            # Older files stored a plain number in the default currency.
            amount = value
            item_currency = settings["currency"]
        if isinstance(amount, bool) or not isinstance(amount, (int, float)):
            continue
        number = float(amount)
        if math.isfinite(number) and 0 <= number <= MAX_AMOUNT:
            settings["items"][item_id] = {"amount": round(number, 2), "currency": item_currency}
    yearly = _default_yearly()
    raw_yearly = raw.get("yearly") if isinstance(raw.get("yearly"), dict) else {}
    for item_id in YEARLY_IDS:
        value = raw_yearly.get(item_id)
        if not isinstance(value, dict):
            continue
        base = yearly[item_id]
        amount = value.get("amount")
        if not isinstance(amount, bool) and isinstance(amount, (int, float)):
            number = float(amount)
            if math.isfinite(number) and 0 <= number <= MAX_AMOUNT:
                base["amount"] = round(number, 2)
        item_currency = str(value.get("currency") or base["currency"]).upper()
        if item_currency in CURRENCIES:
            base["currency"] = item_currency
        name = value.get("name")
        if isinstance(name, str) and name.strip():
            base["name"] = name.strip()
        next_charge = value.get("next_charge")
        if isinstance(next_charge, str):
            try:
                datetime.strptime(next_charge.strip(), "%Y-%m-%d")
                base["next_charge"] = next_charge.strip()
            except ValueError:
                pass
        auto_renew = value.get("auto_renew")
        if isinstance(auto_renew, bool):
            base["auto_renew"] = auto_renew
    settings["yearly"] = yearly
    settings["updated_at"] = str(raw.get("updated_at") or "")
    settings["updated_by"] = str(raw.get("updated_by") or "")
    return settings


def _write_settings(settings: dict[str, Any]) -> None:
    path = _data_path()
    sa._ensure_private_dir(path.parent)
    tmp = path.with_name(path.name + ".tmp")
    body = json.dumps(settings, ensure_ascii=False, indent=2) + "\n"
    tmp.write_text(body, encoding="utf-8")
    try:
        os.chmod(tmp, 0o600)
    except OSError:
        pass
    os.replace(tmp, path)
    try:
        os.chmod(path, 0o600)
    except OSError:
        pass


# --------------------------------------------------------------------------- maths


def _cents_to_money(cents: int) -> float:
    return round(cents / 100.0, 2)


def _safe_cents(value: Any) -> int:
    try:
        if isinstance(value, bool):
            return 0
        return int(float(value or 0))
    except (TypeError, ValueError):
        return 0


def _project(value: Optional[float], day: int, days_in_month: int) -> Optional[float]:
    if value is None:
        return None
    return round(float(value) * days_in_month / day, 2)


def _project_count(count: int, day: int, days_in_month: int) -> int:
    return int(round(count * days_in_month / day))


def _month_window(now: datetime) -> tuple[datetime, datetime, int]:
    start = datetime(now.year, now.month, 1, tzinfo=timezone.utc)
    if now.month == 12:
        end = datetime(now.year + 1, 1, 1, tzinfo=timezone.utc)
    else:
        end = datetime(now.year, now.month + 1, 1, tzinfo=timezone.utc)
    return start, end, (end - start).days


def _formula(day: int, days_in_month: int) -> str:
    return f"Projection = month to date divided by day {day} and multiplied by {days_in_month} days in the month."


# --------------------------------------------------------------------------- Stripe


def _http_get(secret: str, path: str, params: dict[str, Any]) -> dict[str, Any]:
    """GET a Stripe resource. Seam: tests replace this function."""
    headers = {"Authorization": "Bearer " + secret, "Accept": "application/json"}
    try:
        reply = httpx.get(STRIPE_API_BASE + path, params=params, headers=headers, timeout=STRIPE_TIMEOUT_SECONDS)
    except httpx.HTTPError as exc:
        raise StripeError("stripe_unreachable") from exc
    if reply.status_code >= 400:
        raise StripeError(f"stripe_http_{reply.status_code}")
    try:
        data = reply.json()
    except ValueError as exc:
        raise StripeError("stripe_bad_response") from exc
    if not isinstance(data, dict):
        raise StripeError("stripe_bad_response")
    return data


def _fetch_transactions(secret: str, start_ts: int, end_ts: int) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    starting_after = ""
    for _ in range(MAX_PAGES):
        params: dict[str, Any] = {
            "created[gte]": start_ts,
            "created[lt]": end_ts,
            "limit": PAGE_LIMIT,
        }
        if starting_after:
            params["starting_after"] = starting_after
        data = _http_get(secret, "/balance_transactions", params)
        page = data.get("data")
        if not isinstance(page, list):
            raise StripeError("stripe_bad_response")
        for item in page:
            if isinstance(item, dict):
                rows.append(item)
        if not data.get("has_more") or not page:
            break
        last = page[-1] if isinstance(page[-1], dict) else {}
        starting_after = str(last.get("id") or "")
        if not starting_after:
            break
    return rows


def _is_live_key(key: str) -> bool:
    return key.startswith(("sk_live_", "rk_live_"))


def _is_test_key(key: str) -> bool:
    return key.startswith(("sk_test_", "rk_test_"))


def _stripe_key_for(mode: str) -> tuple[str, str]:
    """Return (secret, env_name) for a mode. Never exposes the value."""
    main = (os.environ.get("STRIPE_SECRET_KEY") or "").strip()
    test = (os.environ.get("STRIPE_TEST_SECRET_KEY") or "").strip()
    if mode == "live":
        if _is_live_key(main):
            return main, "STRIPE_SECRET_KEY"
        return "", "STRIPE_SECRET_KEY"
    if _is_test_key(test):
        return test, "STRIPE_TEST_SECRET_KEY"
    if _is_test_key(main):
        return main, "STRIPE_SECRET_KEY"
    return "", "STRIPE_TEST_SECRET_KEY"


def _key_payload(secret: str, env_name: str, mode: str) -> dict[str, Any]:
    masked, last4 = sa._mask(secret)
    return {
        "name": env_name,
        "mode": mode,
        "present": bool(secret),
        "masked": masked,
        "last4": last4,
    }


def _sales_mode(mode: str, start_ts: int, end_ts: int, day: int, days_in_month: int) -> dict[str, Any]:
    secret, env_name = _stripe_key_for(mode)
    payload: dict[str, Any] = {
        "mode": mode,
        "is_test": mode == "test",
        "label": "Test sales" if mode == "test" else "Live sales",
        "key": _key_payload(secret, env_name, mode),
        "available": False,
        "reason": "",
        "by_currency": [],
    }
    if not secret:
        payload["reason"] = "stripe_key_not_set"
        return payload
    try:
        transactions = _fetch_transactions(secret, start_ts, end_ts)
    except StripeError as exc:
        payload["reason"] = str(exc)
        return payload

    want_live = mode == "live"
    groups: dict[str, dict[str, int]] = {}
    for txn in transactions:
        # Hard separation: the transaction's own livemode flag decides the side.
        if txn.get("livemode") is not want_live:
            continue
        kind = str(txn.get("type") or "")
        if kind not in ("charge", "refund"):
            continue
        currency = str(txn.get("currency") or "eur").lower()
        group = groups.setdefault(currency, {"gross": 0, "fee": 0, "net": 0, "count": 0, "refunds": 0})
        group["gross"] += _safe_cents(txn.get("amount"))
        group["fee"] += _safe_cents(txn.get("fee"))
        group["net"] += _safe_cents(txn.get("net"))
        if kind == "charge":
            group["count"] += 1
        else:
            group["refunds"] += 1

    blocks: list[dict[str, Any]] = []
    for currency in sorted(groups, key=lambda cur: (-groups[cur]["gross"], cur)):
        group = groups[currency]
        gross = _cents_to_money(group["gross"])
        fees = _cents_to_money(group["fee"])
        net = _cents_to_money(group["net"])
        blocks.append({
            "currency": currency,
            "gross": gross,
            "fees": fees,
            "net": net,
            "count": group["count"],
            "refunds": group["refunds"],
            "projected": {
                "gross": _project(gross, day, days_in_month),
                "fees": _project(fees, day, days_in_month),
                "net": _project(net, day, days_in_month),
                "count": _project_count(group["count"], day, days_in_month),
            },
        })
    payload["available"] = True
    payload["by_currency"] = blocks
    return payload


# --------------------------------------------------------------------------- expenses / summary


def _stripe_fee_items(live_sales: dict[str, Any], settings: dict[str, Any], day: int, days_in_month: int) -> list[dict[str, Any]]:
    if not live_sales.get("available"):
        reason = str(live_sales.get("reason") or "")
        note = "Stripe live key is not set." if reason == "stripe_key_not_set" else "Stripe data is not available."
        return [{
            "id": "stripe_fees",
            "label": "Stripe fees",
            "kind": "auto",
            "currency": settings["currency"],
            "live": None,
            "projected": None,
            "set": False,
            "note": note,
        }]
    blocks = live_sales.get("by_currency") or []
    if not blocks:
        return [{
            "id": "stripe_fees",
            "label": "Stripe fees",
            "kind": "auto",
            "currency": settings["currency"],
            "live": 0.0,
            "projected": 0.0,
            "set": True,
            "note": "No live charges this month.",
        }]
    return [{
        "id": "stripe_fees",
        "label": "Stripe fees",
        "kind": "auto",
        "currency": str(block["currency"]).upper(),
        "live": block["fees"],
        "projected": block["projected"]["fees"],
        "set": True,
        "note": "",
    } for block in blocks]


def _manual_items(settings: dict[str, Any], day: int, days_in_month: int) -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = []
    for item_id, label in MANUAL_ITEMS:
        entry = settings["items"].get(item_id)
        amount = entry["amount"] if entry else None
        currency = entry["currency"] if entry else settings["currency"]
        items.append({
            "id": item_id,
            "label": label,
            "kind": "manual",
            "currency": currency,
            "live": amount,
            "projected": _project(amount, day, days_in_month) if amount is not None else None,
            "set": amount is not None,
            "note": "",
        })
    return items


def _yearly_items(settings: dict[str, Any], now: datetime) -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = []
    for item_id, label in YEARLY_ITEMS:
        entry = settings["yearly"].get(item_id) or {}
        amount = entry.get("amount")
        currency = entry.get("currency") or settings["currency"]
        name = str(entry.get("name") or label)
        next_charge = str(entry.get("next_charge") or "")
        days_until: Optional[int] = None
        if next_charge:
            try:
                target = datetime.strptime(next_charge, "%Y-%m-%d").replace(tzinfo=timezone.utc)
                days_until = (target.date() - now.date()).days
            except ValueError:
                next_charge = ""
        auto_renew = bool(entry.get("auto_renew", False))
        note = ""
        if not auto_renew:
            if next_charge:
                note = f"Automatic renewal is off. {name} lapses on {next_charge} unless it is renewed."
            else:
                note = f"Automatic renewal is off. {name} lapses unless it is renewed."
        items.append({
            "id": item_id,
            "label": label,
            "name": name,
            "kind": "yearly",
            "currency": currency,
            "amount": amount,
            "period": "year",
            "next_charge": next_charge,
            "days_until": days_until,
            "auto_renew": auto_renew,
            "set": amount is not None,
            "note": note,
        })
    return items


def _yearly_totals(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    groups: dict[str, dict[str, Any]] = {}
    for item in items:
        value = item.get("amount")
        if value is None:
            continue
        currency = str(item.get("currency") or "EUR").upper()
        group = groups.setdefault(currency, {"currency": currency, "yearly": 0.0, "items_set": 0})
        group["yearly"] += float(value)
        group["items_set"] += 1
    out: list[dict[str, Any]] = []
    for currency in sorted(groups):
        group = groups[currency]
        group["yearly"] = round(group["yearly"], 2)
        out.append(group)
    return out


def _expense_totals(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    groups: dict[str, dict[str, Any]] = {}
    for item in items:
        value = item.get("live")
        if value is None:
            continue
        currency = str(item.get("currency") or "EUR").upper()
        group = groups.setdefault(currency, {"currency": currency, "live": 0.0, "projected": 0.0, "items_set": 0})
        group["live"] += float(value)
        group["projected"] += float(item.get("projected") or 0.0)
        group["items_set"] += 1
    out: list[dict[str, Any]] = []
    for currency in sorted(groups):
        group = groups[currency]
        group["live"] = round(group["live"], 2)
        group["projected"] = round(group["projected"], 2)
        out.append(group)
    return out


# --------------------------------------------------------------------------- usage metering, rates, Azure feed

# Published list prices (USD). Editable without a rebuild: put any subset in the
# JSON file at BILLING_RATES_FILE (default /opt/opsroom-backups/billing-rates.json)
# or set BILLING_RATE_<KEY> in the server env, e.g. BILLING_RATE_CEREBRAS_INPUT_USD_PER_MTOK.
# Defaults read 2026-12-28: Cerebras gpt-oss-120b $0.35/M in, $0.75/M out;
# Azure Speech Neural TTS $15 per 1M characters; AssemblyAI STT-3.7 streaming
# $0.30/session hour and STT-3.7 files $0.21/audio hour.
# ElevenLabs (read 2026-12-30 from the ElevenLabs pricing page FAQ): Creator plan
# $22 per month with 131,000 credits; API credit cost per character: Eleven v4,
# v3 and Multilingual v2 = 1 credit; Turbo, Flash and v3 Conversational = 0.5 credit.
# Those rates are an estimate until the first real invoice; edit them in the rates
# file or with BILLING_RATE_ELEVENLABS_* env values.
DEFAULT_RATES: dict[str, float] = {
    "cerebras_input_usd_per_mtok": 0.35,
    "cerebras_output_usd_per_mtok": 0.75,
    "azure_speech_usd_per_mchars": 15.0,
    "azure_speech_usd_per_hour": 0.0,
    "assemblyai_stream_usd_per_hour": 0.30,
    "assemblyai_file_usd_per_hour": 0.21,
    "elevenlabs_usd_per_month": 22.0,
    "elevenlabs_credits_per_month": 131000.0,
    "elevenlabs_credits_per_char_flash": 0.5,
    "elevenlabs_credits_per_char_turbo": 0.5,
    "elevenlabs_credits_per_char_conversational": 0.5,
    "elevenlabs_credits_per_char_multilingual": 1.0,
    "elevenlabs_credits_per_char_v3": 1.0,
    "elevenlabs_credits_per_char_v4": 1.0,
    "elevenlabs_credits_per_char_default": 1.0,
}
DEFAULT_RATES_FILE = "/opt/opsroom-backups/billing-rates.json"
DEFAULT_STT_RELAY_DB = "/opt/opsroom-stt-relay/relay.db"
USAGE_LABELS: dict[str, str] = {"cerebras": "Cerebras", "azure": "Azure (Speech)", "elevenlabs": "ElevenLabs", "assemblyai": "AssemblyAI"}


def _rates() -> dict[str, float]:
    rates = dict(DEFAULT_RATES)
    path = Path(os.environ.get("BILLING_RATES_FILE") or DEFAULT_RATES_FILE)
    try:
        if path.is_file():
            raw = json.loads(path.read_text(encoding="utf-8"))
            if isinstance(raw, dict):
                for key in rates:
                    value = raw.get(key)
                    if isinstance(value, bool) or not isinstance(value, (int, float)):
                        continue
                    number = float(value)
                    if math.isfinite(number) and 0 <= number <= MAX_AMOUNT:
                        rates[key] = number
    except Exception as exc:  # noqa: BLE001
        _log.warning("billing: could not read rates file: %s", type(exc).__name__)
    for key in list(rates):
        raw_env = (os.environ.get("BILLING_RATE_" + key.upper()) or "").strip()
        if not raw_env:
            continue
        try:
            number = float(raw_env)
        except ValueError:
            continue
        if math.isfinite(number) and 0 <= number <= MAX_AMOUNT:
            rates[key] = number
    return rates


def _relay_assembly_usage(start_ts: int, end_ts: int) -> Optional[dict[str, Any]]:
    """Read AssemblyAI usage from the STT relay SQLite store (copied read-only).

    Returns None when the relay store is missing or unreadable. Streaming is
    billed on session_duration_seconds, files on the audio seconds (``seconds``);
    customer_id is the relay token name.
    """
    path = Path(os.environ.get("STT_RELAY_DB") or DEFAULT_STT_RELAY_DB)
    if not path.is_file():
        return None
    tmpdir = tempfile.mkdtemp(prefix="billing-relay-")
    try:
        for suffix in ("", "-wal", "-shm"):
            src = Path(str(path) + suffix)
            if src.is_file():
                shutil.copy2(src, os.path.join(tmpdir, "relay.db" + suffix))
        conn = sqlite3.connect(os.path.join(tmpdir, "relay.db"), timeout=5)
        try:
            cols = {row[1] for row in conn.execute("PRAGMA table_info(usage_log)")}
            if not cols:
                return None
            if "session_duration_seconds" in cols:
                stream_secs = "COALESCE(session_duration_seconds, ended_at - started_at)"
            else:
                stream_secs = "(ended_at - started_at)"
            rows = conn.execute(
                "SELECT mode, COUNT(*) AS sessions, "
                "COALESCE(SUM(CASE WHEN mode = 'stream' THEN " + stream_secs + " ELSE seconds END), 0) AS secs "
                "FROM usage_log WHERE ok = 1 AND started_at >= ? AND started_at < ? GROUP BY mode",
                (int(start_ts), int(end_ts)),
            ).fetchall()
            out: dict[str, Any] = {"minutes_stream": 0.0, "minutes_file": 0.0, "sessions": 0, "customers": 0}
            for mode, sessions, secs in rows:
                out["sessions"] += int(sessions or 0)
                if mode == "stream":
                    out["minutes_stream"] = round(float(secs or 0.0) / 60.0, 4)
                elif mode == "file":
                    out["minutes_file"] = round(float(secs or 0.0) / 60.0, 4)
            if "customer_id" in cols:
                row = conn.execute(
                    "SELECT COUNT(DISTINCT customer_id) FROM usage_log "
                    "WHERE ok = 1 AND started_at >= ? AND started_at < ? AND customer_id <> ''",
                    (int(start_ts), int(end_ts)),
                ).fetchone()
                out["customers"] = int(row[0] or 0) if row else 0
            return out
        finally:
            conn.close()
    except Exception as exc:  # noqa: BLE001
        _log.warning("billing: could not read STT relay usage: %s", type(exc).__name__)
        return None
    finally:
        shutil.rmtree(tmpdir, ignore_errors=True)


def _elevenlabs_credit_rate(model_id: str, rates: dict[str, float]) -> float:
    """Credits per character for one ElevenLabs model id from the configurable rates.

    Flash and Turbo cost 0.5 credit per character; v3, v4 and Multilingual cost 1.0;
    v3 Conversational costs 0.5 (ElevenLabs pricing FAQ, 2026-12-30). Unknown models
    use elevenlabs_credits_per_char_default. Every value can be changed in
    BILLING_RATES_FILE or with BILLING_RATE_ELEVENLABS_CREDITS_PER_CHAR_* env values.
    """
    name = str(model_id or "").strip().lower()
    suffix = "default"
    if "conversational" in name:
        suffix = "conversational"
    elif "flash" in name:
        suffix = "flash"
    elif "turbo" in name:
        suffix = "turbo"
    elif "multilingual" in name:
        suffix = "multilingual"
    elif "v4" in name:
        suffix = "v4"
    elif "v3" in name:
        suffix = "v3"
    return float(rates.get("elevenlabs_credits_per_char_" + suffix, rates["elevenlabs_credits_per_char_default"]))


def _usage_items(
    month: str,
    rates: dict[str, float],
    raw: dict[str, dict[str, float]],
    relay: Optional[dict[str, Any]],
    day: int,
    days_in_month: int,
) -> list[dict[str, Any]]:
    def val(provider: str, metric: str) -> float:
        try:
            return float((raw.get(provider) or {}).get(metric) or 0.0)
        except (TypeError, ValueError):
            return 0.0

    items: list[dict[str, Any]] = []

    def add(pid: str, metrics: dict[str, Any], cost: float, has_usage: bool, note: str = "") -> None:
        items.append({
            "id": pid,
            "label": USAGE_LABELS[pid],
            "currency": "USD",
            "metrics": metrics,
            "cost_mtd": round(cost, 4) if has_usage else 0.0,
            "projected_cost": round(cost * days_in_month / day, 2) if has_usage else 0.0,
            "has_usage": bool(has_usage),
            "metered": bool(has_usage),
            "note": note,
        })

    calls = val("cerebras", "calls")
    prompt = val("cerebras", "prompt_tokens")
    completion = val("cerebras", "completion_tokens")
    cost = prompt / 1_000_000 * rates["cerebras_input_usd_per_mtok"] + completion / 1_000_000 * rates["cerebras_output_usd_per_mtok"]
    add("cerebras", {"calls": int(round(calls)), "prompt_tokens": int(round(prompt)),
                      "completion_tokens": int(round(completion)), "total_tokens": int(round(prompt + completion))},
        cost, calls > 0 or prompt > 0 or completion > 0,
        "Tokens are counted by the FO chat relay; estimated at 4 characters per token unless the upstream sends usage.")

    a_calls = val("azure_speech", "calls")
    chars = val("azure_speech", "characters")
    seconds = val("azure_speech", "seconds")
    cost = chars / 1_000_000 * rates["azure_speech_usd_per_mchars"] + seconds / 3600.0 * rates["azure_speech_usd_per_hour"]
    add("azure", {"calls": int(round(a_calls)), "characters": int(round(chars)), "seconds": round(seconds, 1)},
        cost, a_calls > 0 or chars > 0 or seconds > 0,
        "Counts Azure Speech synthesis calls only (cache hits are free).")

    # ElevenLabs: characters are recorded per model id, so each model gets its own credit rate.
    e_metrics = raw.get("elevenlabs") or {}
    e_calls = val("elevenlabs", "calls")
    e_chars = val("elevenlabs", "characters")
    e_by_model: dict[str, int] = {}
    e_credits = 0.0
    e_model_chars = 0.0
    for metric, raw_value in sorted(e_metrics.items()):
        key = str(metric)
        if not key.startswith("model:"):
            continue
        model_id = key[6:].strip()
        try:
            number = float(raw_value or 0.0)
        except (TypeError, ValueError):
            number = 0.0
        if not model_id or number <= 0:
            continue
        e_by_model[model_id] = int(round(number))
        e_model_chars += number
        e_credits += number * _elevenlabs_credit_rate(model_id, rates)
    e_unlabelled = max(0.0, e_chars - e_model_chars)
    if e_unlabelled > 0:
        e_credits += e_unlabelled * float(rates["elevenlabs_credits_per_char_default"])
    e_plan_credits = max(1.0, float(rates["elevenlabs_credits_per_month"]))
    e_cost = e_credits / e_plan_credits * float(rates["elevenlabs_usd_per_month"])
    add("elevenlabs", {
            "calls": int(round(e_calls)),
            "characters": int(round(e_chars)),
            "credits": round(e_credits, 2),
            "by_model": e_by_model,
            "credits_per_month": int(round(e_plan_credits)),
        },
        e_cost, e_calls > 0 or e_chars > 0 or e_credits > 0,
        "Characters are counted per request and per model (cache hits and failed calls are not counted). "
        "Cost is the share of the plan: credits used / credits per month x monthly price. API credit rates: "
        "Flash and Turbo 0.5 per character; v3, v4 and Multilingual 1.0. Rates are estimates until the first "
        "real invoice; change them in billing-rates.json or BILLING_RATE_ELEVENLABS_* env values.")

    if relay is None:
        add("assemblyai", {"minutes_stream": 0.0, "minutes_file": 0.0, "sessions": 0, "customers": 0}, 0.0, False,
            "STT relay usage store is not readable. Enter a value in Monthly costs to set it by hand.")
    else:
        stream_min = float(relay.get("minutes_stream") or 0.0)
        file_min = float(relay.get("minutes_file") or 0.0)
        cost = stream_min / 60.0 * rates["assemblyai_stream_usd_per_hour"] + file_min / 60.0 * rates["assemblyai_file_usd_per_hour"]
        add("assemblyai", {"minutes_stream": round(stream_min, 2), "minutes_file": round(file_min, 2),
                           "sessions": int(relay.get("sessions") or 0), "customers": int(relay.get("customers") or 0)},
            cost, int(relay.get("sessions") or 0) > 0,
            "Streaming minutes use session duration; file minutes use audio length. Customers are relay tokens.")
    return items


def _apply_usage_to_expenses(
    expense_items: list[dict[str, Any]], usage_items: list[dict[str, Any]]
) -> list[dict[str, Any]]:
    """Attach metered usage to the provider rows; a hand-entered cost overrides it."""
    usage_by_id = {item["id"]: item for item in usage_items}
    out: list[dict[str, Any]] = []
    for item in expense_items:
        usage = usage_by_id.get(item["id"])
        if usage is None:
            out.append(item)
            continue
        item = dict(item)
        item["usage"] = usage
        if item["set"]:
            item["override"] = True
            item["note"] = "Hand override from Monthly costs."
        elif usage["has_usage"] and usage["cost_mtd"] is not None:
            item.update({
                "kind": "usage",
                "currency": "USD",
                "live": round(float(usage["cost_mtd"]), 2),
                "projected": round(float(usage["projected_cost"]), 2),
                "set": True,
                "note": "Metered by our own server. Enter a value in Monthly costs to override.",
            })
        out.append(item)
    return out


# ---- optional Azure Cost Management feed -----------------------------------

AZURE_FEED_ENV = ("AZURE_TENANT_ID", "AZURE_CLIENT_ID", "AZURE_CLIENT_SECRET", "AZURE_SUBSCRIPTION_ID")
AZURE_LOGIN_API = "https://login.microsoftonline.com"
AZURE_MGMT_API = "https://management.azure.com"
AZURE_FEED_TIMEOUT_SECONDS = 6.0
AZURE_FEED_CACHE_TTL_SECONDS = 600.0
AZURE_FEED_CACHE: dict[str, tuple[float, dict[str, Any]]] = {}


def _reset_azure_feed_cache() -> None:
    AZURE_FEED_CACHE.clear()


def _mounted_env_value(name: str) -> str:
    path = os.environ.get("SERVER_ENV_FILE") or "/host-opsroom/.env"
    try:
        with open(path, "r", encoding="utf-8") as handle:
            for raw in handle:
                line = raw.strip()
                if not line or line.startswith("#"):
                    continue
                if line.startswith("export "):
                    line = line[7:].strip()
                if "=" not in line:
                    continue
                key, value = line.split("=", 1)
                if key.strip() != name:
                    continue
                value = value.strip()
                if len(value) >= 2 and value[0] == value[-1] and value[0] in ("'", '"'):
                    value = value[1:-1]
                return value
    except OSError:
        return ""
    return ""


def _azure_value(name: str) -> str:
    env = (os.environ.get(name) or "").strip()
    if env:
        return env
    return _mounted_env_value(name).strip()


def _http_post(url: str, *, data: Optional[dict[str, str]] = None, json_body: Optional[dict[str, Any]] = None,
               headers: Optional[dict[str, str]] = None, timeout: float = AZURE_FEED_TIMEOUT_SECONDS) -> tuple[int, Any]:
    """POST seam for the Azure feed (tests replace this function)."""
    reply = httpx.post(url, data=data, json=json_body, headers=headers, timeout=timeout)
    try:
        body = reply.json()
    except ValueError:
        body = None
    return reply.status_code, body


def _azure_cost_feed(month: str, start: datetime, end: datetime) -> dict[str, Any]:
    """Optional month-to-date Azure actual cost. Never blocks or breaks the page."""
    values = {name: _azure_value(name) for name in AZURE_FEED_ENV}
    payload: dict[str, Any] = {
        "configured": all(values.values()),
        "available": False,
        "reason": "",
        "month": month,
        "currency": "",
        "amount": None,
        "by_service": [],
        "note": "Optional. Set a service principal on the Server page to read Azure Cost Management.",
    }
    missing = [name for name, value in values.items() if not value]
    if missing:
        payload["reason"] = "not_set"
        payload["missing"] = missing
        return payload
    key = month + "|" + values["AZURE_SUBSCRIPTION_ID"]
    cached = AZURE_FEED_CACHE.get(key)
    now_mono = time.monotonic()
    if cached and now_mono - cached[0] < AZURE_FEED_CACHE_TTL_SECONDS:
        return dict(cached[1])
    token_url = f"{AZURE_LOGIN_API}/{values['AZURE_TENANT_ID']}/oauth2/v2.0/token"
    query_url = (
        f"{AZURE_MGMT_API}/subscriptions/{values['AZURE_SUBSCRIPTION_ID']}"
        "/providers/Microsoft.CostManagement/query?api-version=2023-11-01"
    )
    body = {
        "type": "ActualCost",
        "timeframe": "Custom",
        "timePeriod": {
            "from": start.strftime("%Y-%m-%dT00:00:00Z"),
            "to": end.strftime("%Y-%m-%dT00:00:00Z"),
        },
        "dataset": {
            "granularity": "None",
            "aggregation": {"totalCost": {"name": "Cost", "function": "Sum"}},
            "grouping": [{"type": "Dimension", "name": "ServiceName"}],
        },
    }
    try:
        status, token_body = _http_post(
            token_url,
            data={
                "grant_type": "client_credentials",
                "client_id": values["AZURE_CLIENT_ID"],
                "client_secret": values["AZURE_CLIENT_SECRET"],
                "scope": "https://management.azure.com/.default",
            },
            headers={"Content-Type": "application/x-www-form-urlencoded"},
            timeout=AZURE_FEED_TIMEOUT_SECONDS,
        )
        token = str((token_body or {}).get("access_token") or "") if isinstance(token_body, dict) else ""
        if status >= 400 or not token:
            payload["reason"] = f"azure_token_http_{status}"
        else:
            status, reply = _http_post(
                query_url,
                json_body=body,
                headers={"Authorization": "Bearer " + token, "Content-Type": "application/json"},
                timeout=AZURE_FEED_TIMEOUT_SECONDS,
            )
            if status >= 400 or not isinstance(reply, dict):
                payload["reason"] = f"azure_cost_http_{status}"
            else:
                props = reply.get("properties") if isinstance(reply.get("properties"), dict) else {}
                columns = props.get("columns") if isinstance(props.get("columns"), list) else []
                rows = props.get("rows") if isinstance(props.get("rows"), list) else []
                names = [str((col or {}).get("name") or "").lower() for col in columns]
                cost_idx = next((i for i, n in enumerate(names) if n in ("cost", "pre tax cost", "pretaxcost")), None)
                cur_idx = next((i for i, n in enumerate(names) if n == "currency"), None)
                svc_idx = next((i for i, n in enumerate(names) if n == "servicename"), None)
                if cost_idx is None:
                    payload["reason"] = "azure_cost_bad_response"
                else:
                    total = 0.0
                    currency = ""
                    services: dict[str, float] = {}
                    for row in rows:
                        if not isinstance(row, list) or len(row) <= cost_idx:
                            continue
                        try:
                            value = float(row[cost_idx] or 0.0)
                        except (TypeError, ValueError):
                            continue
                        if not math.isfinite(value):
                            continue
                        total += value
                        if cur_idx is not None and len(row) > cur_idx and not currency:
                            currency = str(row[cur_idx] or "")
                        if svc_idx is not None and len(row) > svc_idx:
                            svc = str(row[svc_idx] or "Other")
                            services[svc] = services.get(svc, 0.0) + value
                    payload.update({
                        "available": True,
                        "reason": "",
                        "currency": currency.upper() or "USD",
                        "amount": round(total, 2),
                        "by_service": [
                            {"service": name, "amount": round(amount, 2)}
                            for name, amount in sorted(services.items(), key=lambda pair: -pair[1])[:10]
                        ],
                    })
                    payload["note"] = "Month-to-date actual cost from Azure Cost Management."
    except Exception as exc:  # noqa: BLE001
        payload["reason"] = "azure_feed_unreachable"
        _log.warning("billing: Azure cost feed failed: %s", type(exc).__name__)
    AZURE_FEED_CACHE[key] = (now_mono, dict(payload))
    return payload


def _usage_totals(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    used = [item for item in items if item.get("has_usage")]
    if not used:
        return []
    return [{
        "currency": "USD",
        "cost_mtd": round(sum(float(item["cost_mtd"]) for item in used), 2),
        "projected": round(sum(float(item["projected_cost"]) for item in used), 2),
        "providers_metered": len(used),
    }]


def _licence_usage(month: str) -> dict[str, Any]:
    """Per-licence month summary: cloud STT minutes (relay) plus cloud TTS characters (voice DB).

    Imports both modules lazily and never fails the Billing page: a missing module, relay store
    or voice store simply leaves the matching columns at zero.
    """
    stt_rows: list[dict[str, Any]] = []
    relay_store = False
    try:
        import stt_relay_link  # local import: optional module, created in the same round

        report = stt_relay_link.licence_usage_report(month)
        if isinstance(report, dict):
            relay_store = bool(report.get("relay_store"))
            stt_rows = [row for row in (report.get("licences") or []) if isinstance(row, dict)]
    except Exception as exc:  # noqa: BLE001
        _log.warning("billing: STT licence usage unavailable: %s", type(exc).__name__)
    tts_rows: list[dict[str, Any]] = []
    try:
        import app_voice

        tts_rows = [row for row in (app_voice.monthly_licence_tts(month) or []) if isinstance(row, dict)]
    except Exception as exc:  # noqa: BLE001
        _log.warning("billing: TTS licence usage unavailable: %s", type(exc).__name__)
    merged: dict[str, dict[str, Any]] = {}
    order: list[str] = []

    def entry(licence_id: str) -> dict[str, Any]:
        if licence_id not in merged:
            order.append(licence_id)
            merged[licence_id] = {
                "licence_id": licence_id,
                "label": "",
                "key_masked": "",
                "plan": "",
                "status": "",
                "stt_used_minutes": 0.0,
                "stt_cap_minutes": 0,
                "stt_remaining_minutes": 0.0,
                "tts_characters": 0,
                "tts_requests": 0,
            }
        return merged[licence_id]

    for row in stt_rows:
        licence_id = str(row.get("licence_id") or "").strip()
        if not licence_id:
            continue
        item = entry(licence_id)
        item["label"] = str(row.get("label") or row.get("key_masked") or licence_id)
        item["key_masked"] = str(row.get("key_masked") or "")
        item["plan"] = str(row.get("plan") or "")
        item["status"] = str(row.get("status") or "")
        try:
            item["stt_used_minutes"] = round(float(row.get("used_minutes") or 0.0), 2)
            item["stt_cap_minutes"] = int(row.get("monthly_minutes") or 0)
            item["stt_remaining_minutes"] = round(float(row.get("remaining_minutes") or 0.0), 2)
        except (TypeError, ValueError):
            pass
    for row in tts_rows:
        licence_id = str(row.get("licence_id") or "").strip()
        if not licence_id:
            continue
        item = entry(licence_id)
        if not item["label"]:
            item["label"] = str(row.get("label") or licence_id)
        if not item["plan"]:
            item["plan"] = str(row.get("plan") or "")
        if not item["status"]:
            item["status"] = str(row.get("status") or "")
        try:
            item["tts_characters"] = int(round(float(row.get("characters") or 0.0)))
            item["tts_requests"] = int(round(float(row.get("requests") or 0.0)))
        except (TypeError, ValueError):
            pass
    items = [merged[licence_id] for licence_id in order]
    items.sort(key=lambda it: (-float(it["stt_used_minutes"]), -int(it["tts_characters"]), str(it["label"]).lower()))
    return {
        "month": month,
        "relay_store": relay_store,
        "items": items,
        "totals": {
            "licences": len(items),
            "stt_minutes": round(sum(float(it["stt_used_minutes"]) for it in items), 2),
            "tts_characters": sum(int(it["tts_characters"]) for it in items),
            "tts_requests": sum(int(it["tts_requests"]) for it in items),
        },
    }


def build_summary(now: Optional[datetime] = None) -> dict[str, Any]:
    now = now or _now()
    start, end, days_in_month = _month_window(now)
    day = now.day
    start_ts = int(start.timestamp())
    end_ts = int(end.timestamp())
    month = now.strftime("%Y-%m")
    settings = _read_settings()
    rates = _rates()
    try:
        raw_usage = usage_meter.get_month(month)
    except Exception as exc:  # noqa: BLE001
        _log.warning("billing: usage meter read failed: %s", type(exc).__name__)
        raw_usage = {}
    relay_usage = _relay_assembly_usage(start_ts, end_ts)
    usage_items = _usage_items(month, rates, raw_usage, relay_usage, day, days_in_month)

    live_sales = _sales_mode("live", start_ts, end_ts, day, days_in_month)
    test_sales = _sales_mode("test", start_ts, end_ts, day, days_in_month)
    expense_items = _stripe_fee_items(live_sales, settings, day, days_in_month) + _manual_items(settings, day, days_in_month)
    expense_items = _apply_usage_to_expenses(expense_items, usage_items)
    azure_feed = _azure_cost_feed(month, start, end)
    yearly_items = _yearly_items(settings, now)

    return {
        "ok": True,
        "month": month,
        "generated_at": now.replace(microsecond=0).isoformat(),
        "as_of": {
            "day": day,
            "days_in_month": days_in_month,
            "days_left": days_in_month - day,
        },
        "formula": _formula(day, days_in_month),
        "settings": settings,
        "sales": {"live": live_sales, "test": test_sales},
        "expenses": {
            "items": expense_items,
            "totals": _expense_totals(expense_items),
            "yearly": {
                "items": yearly_items,
                "totals": _yearly_totals(yearly_items),
            },
        },
        "usage": {
            "month": month,
            "providers": usage_items,
            "totals": _usage_totals(usage_items),
            "rates": rates,
            "assemblyai_store": relay_usage is not None,
            "licences": _licence_usage(month),
            "note": "Usage is metered by our own servers. Enter a monthly cost above to override any provider by hand.",
        },
        "azure_feed": azure_feed,
    }


# --------------------------------------------------------------------------- routes


@router.get("/summary")
def billing_summary(_session: dict[str, Any] = Depends(verify_session)) -> JSONResponse:
    # Sync route: FastAPI runs it in the threadpool, so Stripe HTTP calls never block the event loop.
    payload = build_summary()
    return JSONResponse(
        content=payload,
        headers={"Cache-Control": "no-store", "X-Content-Type-Options": "nosniff"},
    )


@router.put("/costs")
async def billing_save_costs(request: Request, session: dict[str, Any] = Depends(verify_session)) -> Any:
    try:
        raw = await request.body()
    except Exception:  # noqa: BLE001
        return _err(400, "invalid_body", "The request body must be JSON.")
    if len(raw) > MAX_BODY_BYTES:
        return _err(413, "request_too_large", "The request body is too large.")
    try:
        payload = json.loads(raw.decode("utf-8"))
    except Exception:  # noqa: BLE001
        return _err(400, "invalid_json", "The request body must be valid JSON.")
    if not isinstance(payload, dict):
        return _err(400, "invalid_json", "The request body must be a JSON object.")

    current = _read_settings()
    currency = current["currency"]
    if "currency" in payload:
        raw_currency = payload.get("currency")
        if not isinstance(raw_currency, str) or raw_currency.strip().upper() not in CURRENCIES:
            return _err(400, "invalid_currency", "Currency must be EUR, USD or GBP.")
        currency = raw_currency.strip().upper()

    items = dict(current["items"])
    if "items" in payload:
        raw_items = payload.get("items")
        if not isinstance(raw_items, dict):
            return _err(400, "invalid_items", "items must be a JSON object.")
        for item_id, value in raw_items.items():
            if item_id not in MANUAL_IDS:
                return _err(400, "unknown_item", "That cost item is not editable here.")
            if value is None:
                items[item_id] = None
                continue
            if not isinstance(value, dict):
                return _err(400, "invalid_amount", "Each cost must be an amount with a currency, or blank.")
            amount = value.get("amount")
            if isinstance(amount, bool) or not isinstance(amount, (int, float)):
                return _err(400, "invalid_amount", "Each cost must be a number or blank.")
            number = float(amount)
            if not math.isfinite(number) or number < 0 or number > MAX_AMOUNT:
                return _err(400, "invalid_amount", "Each cost must be between 0 and 1,000,000.")
            raw_item_currency = value.get("currency", currency)
            if not isinstance(raw_item_currency, str) or raw_item_currency.strip().upper() not in CURRENCIES:
                return _err(400, "invalid_currency", "Currency must be EUR, USD or GBP.")
            items[item_id] = {"amount": round(number, 2), "currency": raw_item_currency.strip().upper()}

    user = str(session.get("sub") or "unknown")
    updated_at = _now().replace(microsecond=0).isoformat()
    settings = {
        "currency": currency,
        "items": items,
        "yearly": current["yearly"],
        "updated_at": updated_at,
        "updated_by": user,
    }
    try:
        with _lock:
            _write_settings(settings)
    except Exception as exc:  # noqa: BLE001
        _log.warning("billing: could not write manual costs file: %s", type(exc).__name__)
        return _err(503, "write_failed", "The costs could not be saved on the server.")
    sa._audit({
        "action": "BILLING_COSTS_EDIT",
        "user": user,
        "currency": currency,
        "set_items": [item_id for item_id in MANUAL_IDS if items.get(item_id) is not None],
    })
    _log.info("billing: %s saved manual costs", user)
    return JSONResponse(
        content={"ok": True, "settings": settings},
        headers={"Cache-Control": "no-store"},
    )
