"""Local demo server plus opt-in OpenRouter ranking endpoint."""
from __future__ import annotations

import json
import os
import re
import secrets
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

APP_DIR = Path(__file__).resolve().parent
ROOT_DIR = APP_DIR.parent
DEFAULT_MODEL = "nvidia/nemotron-3.5-super-vl:free"
SENSITIVE = re.compile(r"(^|_)(age|gender|sex|race|ethnicity|caste|religion|disability|nationality|marital|pregnancy|sexual_orientation|socioeconomic|first_generation|income|address|postal_code|postalcode|zip_code|first_name|last_name|photo|name|birth|citizenship|passport|health|medical|phone|email|parent_education)(_|$)", re.I)


def _error(status: int, message: str) -> tuple[int, dict[str, Any]]:
    return status, {"error": message}


def _load_local_env() -> None:
    env_path = ROOT_DIR / ".env"
    if not env_path.exists():
        return
    for line in env_path.read_text(encoding="utf-8").splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#") or "=" not in stripped:
            continue
        name, value = stripped.split("=", 1)
        value = value.strip().strip("\"'")
        os.environ.setdefault(name.strip(), value)


def shortlist(payload: Any) -> tuple[int, dict[str, Any]]:
    if not isinstance(payload, dict):
        return _error(400, "Request must be a JSON object.")
    criteria = payload.get("criteria")
    candidates = payload.get("candidates")
    count = payload.get("shortlist_size")
    cutoff = payload.get("minimum_score")
    if not isinstance(criteria, list) or not 1 <= len(criteria) <= 12:
        return _error(400, "Choose between 1 and 12 scoring criteria.")
    if not isinstance(candidates, list) or len(candidates) > 120:
        return _error(400, "Submit at most 120 candidates.")
    if type(count) is not int or not 1 <= count <= 50:
        return _error(400, "Shortlist size must be between 1 and 50.")
    if not isinstance(cutoff, (int, float)) or isinstance(cutoff, bool) or not 0 <= cutoff <= 100:
        return _error(400, "Minimum score must be from 0 to 100.")

    clean_criteria: list[dict[str, Any]] = []
    seen_keys: set[str] = set()
    for item in criteria:
        if not isinstance(item, dict):
            return _error(400, "Invalid criterion entry.")
        key, label, weight = item.get("key"), item.get("label"), item.get("weight")
        if (not isinstance(key, str) or not re.fullmatch(r"[a-zA-Z0-9_-]{1,40}", key)
                or SENSITIVE.search(key) or key.casefold() in seen_keys):
            return _error(400, "A criterion is invalid or sensitive fields were included.")
        if not isinstance(label, str) or not 1 <= len(label) <= 80:
            return _error(400, "Criterion labels must be 1–80 characters.")
        if not isinstance(weight, (int, float)) or isinstance(weight, bool) or not 0 <= weight <= 100:
            return _error(400, "Criterion weights must be from 0 to 100.")
        clean_criteria.append({"key": key, "label": label, "weight": float(weight)})
        seen_keys.add(key.casefold())
    if abs(sum(item["weight"] for item in clean_criteria) - 100) > 0.01:
        return _error(400, "Criterion weights must total 100%.")

    accepted: list[dict[str, Any]] = []
    alias_to_id: dict[str, str] = {}
    seen_ids: set[str] = set()
    aliases: set[str] = set()
    for candidate in candidates:
        if not isinstance(candidate, dict) or not isinstance(candidate.get("id"), str):
            return _error(400, "Candidate record is invalid.")
        candidate_id = candidate["id"].strip()
        if not candidate_id or len(candidate_id) > 80 or candidate_id in seen_ids:
            return _error(400, "Candidate identifiers must be unique and no longer than 80 characters.")
        seen_ids.add(candidate_id)
        values = candidate.get("values")
        if not isinstance(values, dict):
            return _error(400, "Candidate scores must be an object.")
        score_total = 0.0
        for criterion in clean_criteria:
            value = values.get(criterion["key"])
            if not isinstance(value, (int, float)) or isinstance(value, bool) or not 0 <= value <= 100:
                return _error(400, "AI ranking accepts only complete numeric scores from 0 to 100.")
            score_total += value * criterion["weight"] / 100
        if score_total < cutoff:
            continue
        alias = f"C{secrets.token_hex(3).upper()}"
        while alias in aliases:
            alias = f"C{secrets.token_hex(3).upper()}"
        aliases.add(alias)
        alias_to_id[alias] = candidate_id
        accepted.append({"alias": alias, "weighted_score": round(score_total, 2),
                         "scores": {criterion["key"]: values[criterion["key"]] for criterion in clean_criteria}})

    if not accepted:
        return 200, {"pattern_summary": "No complete candidate met the current score threshold.", "shortlist": []}

    _load_local_env()
    api_key = os.getenv("OPENROUTER_API_KEY", "").strip()
    model = os.getenv("OPENROUTER_MODEL", DEFAULT_MODEL).strip() or DEFAULT_MODEL
    if not api_key:
        return _error(503, "OPENROUTER_API_KEY is not configured in the repository .env file.")

    request_data = {
        "model": model,
        "temperature": 0,
        "max_tokens": 900,
        "reasoning": {"effort": "none"},
        "response_format": {"type": "json_object"},
        "messages": [
            {"role": "system", "content": (
                "You are an explainable student-shortlisting assistant. Rank only the anonymized candidate aliases provided. "
                "Use the published rubric and scores as evidence; do not infer ability from identity or demographics. "
                "Do not invent missing evidence, change scores, or make admission/rejection decisions. Return a concise cohort pattern summary "
                "and up to shortlist_size aliases in ranked order, each with one evidence-based reason. Human reviewers make all final decisions. "
                'Return JSON only: {"pattern_summary":"...","shortlist":[{"alias":"C001","reason":"..."}]}.'
            )},
            {"role": "user", "content": json.dumps({
                "rubric": clean_criteria,
                "minimum_score": cutoff,
                "shortlist_size": count,
                "candidates": accepted,
            }, separators=(",", ":"))},
        ],
    }
    request = Request(
        "https://openrouter.ai/api/v1/chat/completions",
        data=json.dumps(request_data).encode("utf-8"),
        headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json",
                 "HTTP-Referer": "https://github.com/clanply", "X-Title": "MeritLens Student Shortlisting"},
        method="POST",
    )
    try:
        with urlopen(request, timeout=45) as response:
            result = json.loads(response.read())
    except HTTPError as exc:
        return _error(502, f"OpenRouter request failed (HTTP {exc.code}).")
    except (URLError, TimeoutError):
        return _error(502, "OpenRouter could not be reached before timeout.")
    except (json.JSONDecodeError, OSError):
        return _error(502, "OpenRouter returned an unreadable response.")

    choices = result.get("choices") or []
    message = choices[0].get("message", {}) if choices else {}
    content = message.get("content")
    if isinstance(content, list):
        content = "".join(part.get("text", "") for part in content if isinstance(part, dict))
    try:
        ai_result = json.loads(content) if isinstance(content, str) else {}
    except json.JSONDecodeError:
        return _error(502, "OpenRouter did not return valid shortlist JSON.")
    proposed = ai_result.get("shortlist", []) if isinstance(ai_result, dict) else []
    if not isinstance(proposed, list):
        return _error(502, "OpenRouter returned an invalid shortlist.")

    verified: list[dict[str, Any]] = []
    used: set[str] = set()
    for item in proposed:
        if not isinstance(item, dict):
            continue
        alias, reason = item.get("alias"), item.get("reason")
        if alias not in alias_to_id or alias in used or not isinstance(reason, str) or not reason.strip():
            continue
        verified.append({"id": alias_to_id[alias], "reason": reason.strip()[:320],
                         "weighted_score": next(row["weighted_score"] for row in accepted if row["alias"] == alias)})
        used.add(alias)
        if len(verified) >= count:
            break
    return 200, {"pattern_summary": str(ai_result.get("pattern_summary", ""))[:500],
                 "shortlist": verified, "model": result.get("model", model)}


class Handler(SimpleHTTPRequestHandler):
    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, directory=str(APP_DIR), **kwargs)

    def do_POST(self) -> None:
        if self.path != "/api/shortlist":
            self.send_error(404)
            return
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if not 0 < length <= 256_000:
                status, body = _error(413, "Request size must be below 256 KB.")
            else:
                status, body = shortlist(json.loads(self.rfile.read(length)))
        except (ValueError, json.JSONDecodeError):
            status, body = _error(400, "Request must contain valid JSON.")
        encoded = json.dumps(body).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(encoded)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(encoded)


if __name__ == "__main__":
    address = ("127.0.0.1", 8000)
    print(f"MeritLens running at http://{address[0]}:{address[1]} (Ctrl+C to stop)")
    ThreadingHTTPServer(address, Handler).serve_forever()
