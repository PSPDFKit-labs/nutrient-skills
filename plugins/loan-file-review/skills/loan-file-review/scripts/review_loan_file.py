#!/usr/bin/env python3
# /// script
# requires-python = ">=3.10"
# dependencies = ["httpx>=0.27,<1", "pypdf>=7.1.1,<8"]
# ///
"""Review a loan file with the Nutrient Data Extraction API.

Pipeline for one PDF packet (a loan file):
  1. split      POST /extraction/split    where each document starts and ends
  2. classify   POST /extraction/classify label each document (pay stub, bank statement, ...)
  3. extract    POST /extraction/extract  the fields for that type, each with its source page,
                                          position, and a groundedness score
  4. check      local                     every expected field is present and has a source;
                                          checkbox fields always go to a person
  5. cross-check local                    consistency between documents (names, payroll
                                          deposits, balance arithmetic)

Document review support only: it never judges eligibility, qualifying income, authenticity,
or creditworthiness, and it is not a verification of employment or deposit.

Groundedness says how well a value is backed by text on the page, not whether it is right: in
testing, a misread checkbox scored 0.995. Checkbox fields always go to a person.

Exit codes: 0 = report written; 1 = error; 2 = stopped at the cost gate (ask the user, then
re-run with --yes); 3 = report written but incomplete (the split failed or was malformed, or
no document returned extracted values); 4 = api.nutrient.io unreachable from this environment (use the connector path in
SKILL.md).
"""

import argparse
import hashlib
import io
import json
import math
import os
import re
import stat
import sys
import time
from datetime import datetime
from pathlib import Path

API = "https://api.nutrient.io/extraction"
REPORT_VERSION = "1"  # format of the JSON report; separate from the plugin version
MAX_BYTES = 50 * 1024 * 1024
MAX_RESPONSE_BYTES = 10 * 1024 * 1024
DEFAULT_CONFIRM_OVER = 10  # pages
DEFAULT_MIN_GROUNDEDNESS = 0.9
MIN_TYPE_SCORE = 0.6
MIN_BOUNDARY = 0.9
DEPOSIT_WINDOW_DAYS = 3
MAX_RETRY_AFTER = 30
RETRY_DELAYS = (2, 5)  # seconds; only for requests that were never accepted (see call())
KEY_VARS = ("NUTRIENT_EXTRACT_API_KEY", "NUTRIENT_API_KEY")
KEY_FILE_VAR = "NUTRIENT_EXTRACT_API_KEY_FILE"
DEFAULT_KEY_FILE = ".config/nutrient/data-extraction-api-key"
SCHEMA_DIR = Path(__file__).resolve().parent / "schemas"
MANIFEST = "manifest.json"
SAFE_TOKEN = re.compile(r"^[A-Za-z0-9_.:-]{1,64}$")

# Per-page price for split + classify + extract, by parse mode, from
# https://www.nutrient.io/guides/dws-data-extraction/pricing.md (checked 2026-12-01).
PRICE_PER_PAGE = {"auto": (0.0115, 0.028), "understand": (0.019, 0.019),
                  "agentic": (0.028, 0.028)}

EXIT_ERROR, EXIT_COST_GATE, EXIT_INCOMPLETE, EXIT_UNREACHABLE = 1, 2, 3, 4
LOADED_KEY = None  # the key actually in use, for redaction
O_NOFOLLOW = getattr(os, "O_NOFOLLOW", 0)  # POSIX; Windows has no symlink-following flag

# Document types: label sent to /classify, its description, the schema used for extraction,
# checkbox or yes/no fields (always checked by a person), and whether the type has been tested
# on a live document. Experimental types flag every field.
DOC_TYPES = {
    "pay_stub": {"description": "Employee earnings statement for a pay period",
                 "schema": "pay_stub.json", "always_review": [], "experimental": False},
    "bank_statement": {"description": "Bank or credit union account statement",
                       "schema": "bank_statement.json", "always_review": [],
                       "experimental": False},
    "appraisal": {"description": "Residential property appraisal report",
                  "schema": "appraisal.json",
                  "always_review": ["occupant", "appraisal_made", "in_flood_hazard_area"],
                  "experimental": False},
    "w2": {"description": "W-2 wage and tax statement", "schema": "w2.json",
           "always_review": [], "experimental": True},
    "other": {"description": "Any other document, such as a photo ID, tax return, or letter",
              "schema": None, "always_review": [], "experimental": False},
}


# --------------------------------------------------------------------------------------------
# Pure helpers (no network / key) — unit-tested.
# --------------------------------------------------------------------------------------------
def classify_labels() -> list[dict]:
    """Labels for /extraction/classify, in the object form the API requires."""
    return [{"label": k, "description": v["description"]} for k, v in DOC_TYPES.items()]


def extract_instructions(doc_type, mode):
    schema = load_schema(doc_type)
    if not schema:
        return None
    return {"schema": schema, "parseConfig": {"mode": mode}, "options": {"includeCitations": True}}


def load_schema(doc_type):
    name = DOC_TYPES.get(doc_type or "", {}).get("schema")
    return json.loads((SCHEMA_DIR / name).read_text()) if name else None


def is_score(x) -> bool:
    """A real number between 0 and 1 (not a bool, NaN, or string)."""
    return isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x) \
        and 0 <= x <= 1


def safe_text(value, limit=80) -> str:
    """Untrusted text made safe for one terminal line: no control characters or newlines."""
    return re.sub(r"[^\w .,:/()\[\]#&'-]", "?", str(value))[:limit]


def cost_range(pages, mode):
    lo, hi = PRICE_PER_PAGE[mode]
    return pages * lo, pages * hi


def normalize_key(raw):
    """Strip surrounding whitespace; None when empty; ValueError when it can't be a header."""
    if raw is None:
        return None
    key = raw.strip()
    if not key:
        return None
    if not all(33 <= ord(c) < 127 for c in key):
        raise ValueError("contains spaces or characters an API key can't have")
    return key


def redact(text: str, *secrets) -> str:
    for s in secrets:
        if s and s in text:
            text = text.replace(s, "[REDACTED]")
    return text


def api_error_summary(status: int, body_text: str) -> str:
    """A safe one-line error: status, plus the error code and request id only when they look
    like identifiers. The body is never echoed, because it can quote document contents."""
    code = request_id = None
    try:
        body = json.loads(body_text)
        details = body.get("errorDetails") or body.get("error") or {}
        if isinstance(details, dict):
            code, request_id = details.get("code"), details.get("requestId")
        request_id = body.get("requestId") or request_id
    except (ValueError, AttributeError):
        pass
    code = code if isinstance(code, str) and SAFE_TOKEN.match(code) else None
    request_id = request_id if isinstance(request_id, str) and SAFE_TOKEN.match(request_id) else None
    hint = {401: "The API key is missing or invalid, or has no Data Extraction access.",
            402: "The account's usage is used up.",
            403: "Access was refused; a network allowlist may be blocking api.nutrient.io.",
            413: "The file is too large."}.get(status, "")
    parts = [f"HTTP {status}", f"code {code}" if code else "",
             f"request {request_id}" if request_id else "", hint]
    return ". ".join(p for p in parts if p)


def usage_cost(body):
    """(amount, unit) from a response's usage block: unit "usd" for plans billed in US dollars,
    "credits" for accounts still on a credits plan (data_extraction_credits). None when the
    response reports no cost, which is not the same as a zero charge."""
    usage = body.get("usage") if isinstance(body, dict) else None
    if not isinstance(usage, dict):
        return None
    for key, unit in (("global_usd", "usd"), ("global", "usd"), ("data_extraction_credits", "credits")):
        block = usage.get(key)
        if isinstance(block, dict) and "cost" in block:
            try:
                amount = float(block["cost"])
            except (TypeError, ValueError):
                return None
            return (amount, unit) if math.isfinite(amount) else None
    return None


def validate_segments(segments, page_count):
    """Check the split covers every page once, in order. Returns (segments, problems). On any
    structural problem, falls back to one segment for the whole file."""
    problems, clean = [], []
    for s in segments or []:
        try:
            start, end = s["startPage"], s["endPage"]
            if isinstance(start, bool) or isinstance(end, bool):
                raise TypeError
            start, end = int(start), int(end)
        except (KeyError, TypeError, ValueError):
            problems.append("split returned a segment without valid page numbers")
            continue
        if not 1 <= start <= end <= page_count:
            problems.append(f"split segment {start}-{end} is outside pages 1-{page_count}")
            continue
        clean.append({"startPage": start, "endPage": end,
                      "boundaryConfidence": s.get("boundaryConfidence")})
    clean.sort(key=lambda s: s["startPage"])
    expected = 1
    for s in clean:
        if s["startPage"] > expected:
            problems.append(f"pages {expected}-{s['startPage'] - 1} are in no document")
        elif s["startPage"] < expected:
            problems.append(f"split segments overlap at page {s['startPage']}")
        expected = max(expected, s["endPage"] + 1)
    if clean and expected <= page_count:
        problems.append(f"pages {expected}-{page_count} are in no document")
    if not clean:
        problems.append("split returned no segments")
    if problems:
        return [{"startPage": 1, "endPage": page_count, "boundaryConfidence": None,
                 "fallback": True}], problems
    return clean, problems


# Match labels of the flat citation format in the public citations guide, as citation statuses.
MATCH_STATUS = {"id_match": "cited", "id_match_multiblock": "cited",
                "id_match_partial": "cited-approx", "fuzzy_match": "cited-approx",
                "not_found": "uncited"}


def read_citation(meta):
    """(format, status, raw regions, groundedness) for one value. Reads both citation formats:
    "nested", which this skill was tested on (metadata.<field>.citation with status, regions,
    and confidence.groundedness), and "flat", from the public citations guide (match, bbox,
    pageNumber, and source_bboxes on metadata.<field>; its composite confidence is a different
    measure from groundedness, so it isn't used as one). None for a value with no citation."""
    if not isinstance(meta, dict):
        return None, None, [], None
    citation = meta.get("citation")
    if isinstance(citation, dict):
        conf = citation.get("confidence")
        return ("nested", citation.get("status"), citation.get("regions") or [],
                conf.get("groundedness") if isinstance(conf, dict) else None)
    if "match" in meta or "source_bboxes" in meta:
        regions = meta.get("source_bboxes") or \
            ([{"pageNumber": meta.get("pageNumber"), "bbox": meta.get("bbox")}] if meta.get("bbox") else [])
        return "flat", MATCH_STATUS.get(meta.get("match")), regions, None
    return None, None, [], None


def citation_regions(meta, start_page, seg_pages):
    """Source regions for one value, with pages mapped to the original packet. A region whose
    page isn't within the segment is dropped."""
    regions = []
    raw = read_citation(meta)[2]
    for r in raw if isinstance(raw, list) else []:
        if not isinstance(r, dict):
            continue
        page, bbox = r.get("pageNumber"), r.get("bbox")
        if isinstance(page, int) and not isinstance(page, bool) and 1 <= page <= seg_pages \
                and isinstance(bbox, dict):
            regions.append({"page": page + start_page - 1, "bbox": bbox})
    return regions


def expected_fields(schema, prefix=""):
    """Field paths the schema asks for (nested objects expanded, arrays not)."""
    paths = []
    for name, sub in ((schema or {}).get("properties") or {}).items():
        path = f"{prefix}.{name}" if prefix else name
        if sub.get("type") == "object" and sub.get("properties"):
            paths.extend(expected_fields(sub, path))
        else:
            paths.append(path)
    return paths


def walk_values(data, meta, prefix=""):
    """Yield (path, value, metadata) for every leaf, walking data and metadata in parallel."""
    if isinstance(data, dict):
        for k, v in data.items():
            sub = meta.get(k) if isinstance(meta, dict) else None
            yield from walk_values(v, sub, f"{prefix}.{k}" if prefix else str(k))
    elif isinstance(data, list):
        for i, v in enumerate(data):
            sub = meta[i] if isinstance(meta, list) and i < len(meta) else None
            yield from walk_values(v, sub, f"{prefix}[{i}]")
    else:
        yield prefix, data, meta if isinstance(meta, dict) else {}


def review_reason(path, value, meta, regions, cfg, min_groundedness):
    """Why a person should check this value, or None when nothing flags it."""
    top = path.split(".")[0].split("[")[0]
    if cfg.get("experimental"):
        return "experimental document type: check every value"
    if top in cfg.get("always_review", []):
        return "checkbox or yes/no field: always checked by a person"
    if value is None or value == "":
        return "not found in the document"
    fmt, status, _, score = read_citation(meta)
    if status == "cited-approx" and regions:
        return "approximate match: the value isn't exactly the text at its source; compare them"
    if status != "cited" or not regions:
        return "no source location"
    if fmt == "flat":
        return None  # this format has no groundedness; its match label is the signal
    if not is_score(score):
        return "groundedness missing or invalid"
    if score < min_groundedness:
        return f"groundedness {score:.2f} below {min_groundedness}"
    return None


def runner_up(classification):
    """The best-scoring label other than the chosen one, as (label, score), or (None, None).
    Classify scores are per label, not shares of 1, so "other" can score close behind."""
    if not isinstance(classification, dict):
        return None, None
    chosen = classification.get("label")
    preds = classification.get("predictions")
    rest = [p for p in preds if isinstance(p, dict) and p.get("label") != chosen
            and is_score(p.get("score"))] if isinstance(preds, list) else []
    if not rest:
        return None, None
    best = max(rest, key=lambda p: p["score"])
    return safe_text(best.get("label"), 40), best["score"]


def build_document_report(segment, classification, extraction, min_groundedness, error=None,
                          min_type_margin=0.0):
    """One document's entry in the report, from the API responses for that segment."""
    start, end = segment["startPage"], segment["endPage"]
    label = classification.get("label") if isinstance(classification, dict) else None
    score = classification.get("score") if isinstance(classification, dict) else None
    if label not in DOC_TYPES:
        label = None
    cfg = DOC_TYPES.get(label or "", {})
    second, second_score = runner_up(classification)
    margin = round(score - second_score, 4) if is_score(score) and second_score is not None \
        else None
    doc = {"pages": [start, end], "type": label, "type_score": score if is_score(score) else None,
           "runner_up": {"type": second, "score": second_score} if second else None,
           "type_margin": margin,
           "boundary_confidence": segment.get("boundaryConfidence"),
           "experimental": cfg.get("experimental", False), "status": "extracted",
           "page_sizes": [], "fields": {}, "review": []}

    def flag(field, reason, page=None):
        doc["review"].append({"field": field, "page": page, "reason": reason})

    bc = segment.get("boundaryConfidence")
    if segment.get("fallback"):
        flag("(document boundary)", "the split failed, so the whole file is treated as one "
             "document; check which documents it contains", start)
    elif not is_score(bc):
        flag("(document boundary)", "boundary confidence missing or invalid", start)
    elif bc < MIN_BOUNDARY:
        flag("(document boundary)", f"boundary confidence {bc:.2f} below {MIN_BOUNDARY}", start)
    if error:
        doc["status"] = "failed"
        flag("(document)", f"processing failed: {error}", start)
        return doc
    if label is None or not is_score(score) or score < MIN_TYPE_SCORE:
        doc["status"] = "type_unclear"
        flag("(document type)", "document type unclear", start)
        return doc
    if margin is not None and margin < min_type_margin:
        flag("(document type)", f"type score only {margin:.2f} ahead of '{second}'; confirm "
             "the document type before trusting its fields", start)
    if not cfg.get("schema"):
        doc["status"] = "no_schema"
        flag("(document)", "no schema for this type; read it by hand", start)
        return doc
    out = extraction.get("output") if isinstance(extraction, dict) else None
    data = out.get("data") if isinstance(out, dict) else None
    if not isinstance(data, dict) or not data:
        doc["status"] = "no_data"
        flag("(all fields)", "extraction returned no data", start)
        return doc
    meta = out.get("metadata") if isinstance(out.get("metadata"), dict) else {}
    pages = out.get("pages")
    doc["page_sizes"] = pages if isinstance(pages, list) else []

    for path, value, m in walk_values(data, meta):
        regions = citation_regions(m, start, end - start + 1)
        reason = review_reason(path, value, m, regions, cfg, min_groundedness)
        g = read_citation(m)[3]
        doc["fields"][path] = {"value": value, "page": regions[0]["page"] if regions else None,
                               "regions": regions, "groundedness": g if is_score(g) else None,
                               "flag": reason}
        if reason:
            flag(path, reason, doc["fields"][path]["page"])
    # An empty list is an answer ("none found"), not a missing field.
    returned = {p.split("[")[0] for p in doc["fields"]} | \
        {k for k, v in data.items() if isinstance(v, list)}
    for path in expected_fields(load_schema(label)):
        if path not in returned:
            doc["fields"][path] = {"value": None, "page": None, "regions": [],
                                   "groundedness": None, "flag": "not returned by extraction"}
            flag(path, "not returned by extraction")
    if not any(f["value"] not in (None, "") for f in doc["fields"].values()):
        doc["status"] = "no_data"
        flag("(all fields)", "extraction returned no values", start)
    return doc


# --- cross-document checks -------------------------------------------------------------------
DATE_FORMATS = ("%m/%d/%Y", "%Y-%m-%d", "%m-%d-%Y", "%B %d, %Y", "%b %d, %Y", "%d %B %Y")


def parse_date(value):
    if not isinstance(value, str):
        return None
    for fmt in DATE_FORMATS:
        try:
            return datetime.strptime(value.strip(), fmt).date()
        except ValueError:
            continue
    return None


def name_tokens(value):
    """Name words, lowercased, without punctuation or single-letter initials, in any order."""
    if not isinstance(value, str):
        return None
    words = re.sub(r"[^\w\s]", " ", value.lower()).split()
    tokens = frozenset(w for w in words if len(w) > 1)
    return tokens or None


def compare_names(a, b):
    """match (same words, any order, initials ignored), partial (one name's words are all in the
    other, such as a missing middle name), or differs."""
    if a == b:
        return "match"
    if a <= b or b <= a:
        return "partial"
    return "differs"


def money_equal(a, b):
    num = (int, float)
    return isinstance(a, num) and isinstance(b, num) and not isinstance(a, bool) \
        and not isinstance(b, bool) and abs(a - b) < 0.005


def value_of(doc, path):
    f = doc["fields"].get(path)
    return f["value"] if f else None


def page_of(doc, path):
    f = doc["fields"].get(path)
    return f["page"] if f else None


def result(name, outcome, detail, pages):
    return {"check": name, "result": outcome, "detail": detail,
            "pages": sorted({p for p in pages if p})}


def doc_names(doc):
    """(tokens, page) for every person name on a document; joint holders give several."""
    t = doc["type"]
    if t == "bank_statement":
        holders = [(k, v["value"]) for k, v in doc["fields"].items()
                   if re.fullmatch(r"account_holders\[\d+\]", k)]
        if not holders and value_of(doc, "account_holder"):
            holders = [("account_holder", value_of(doc, "account_holder"))]
        return [(name_tokens(v), page_of(doc, k)) for k, v in holders if name_tokens(v)]
    path = {"pay_stub": "employee_name", "w2": "employee_name",
            "appraisal": "borrower_name"}.get(t)
    tokens = name_tokens(value_of(doc, path)) if path else None
    return [(tokens, page_of(doc, path))] if tokens else []


def payroll_deposits(bank):
    """(amount, date, page) for each extracted payroll deposit."""
    out = []
    for path in bank["fields"]:
        m = re.fullmatch(r"payroll_deposits\[(\d+)\]\.amount", path)
        if m:
            i = m.group(1)
            out.append((value_of(bank, path),
                        parse_date(value_of(bank, f"payroll_deposits[{i}].date")),
                        page_of(bank, path)))
    return out


def reconcile(documents):
    """Consistency checks between documents: match, partial, differs, or cannot_check. A
    difference is a prompt for a person to look, often a timing or formatting difference, and
    never a fraud, authenticity, or negative credit signal. A match doesn't verify income,
    employment, deposits, or identity."""
    named = [d for d in documents if d["fields"] and doc_names(d)]
    checks = []
    if len(named) < 2:
        checks.append(result("borrower name", "cannot_check",
                             "fewer than two documents with a name",
                             [p for d in named for _, p in doc_names(d)]))
    else:
        ref = named[0]
        for other in named[1:]:
            outcomes = [(compare_names(rt, t), rp, p)
                        for rt, rp in doc_names(ref) for t, p in doc_names(other)]
            best = min(outcomes, key=lambda o: ["match", "partial", "differs"].index(o[0]))
            detail = {"match": "same name", "partial": "one name has extra words, such as a "
                      "middle name; check it's the same person",
                      "differs": "names differ; check whether this is a co-borrower or a "
                      "formatting difference"}[best[0]]
            checks.append(result(f"borrower name: {ref['type']} vs {other['type']}", best[0],
                                 detail, [best[1], best[2]]))

    by_type = {}
    for d in documents:
        if d["fields"]:
            by_type.setdefault(d["type"], []).append(d)
    name = "pay stub net pay vs payroll deposit"
    for stub in by_type.get("pay_stub", []):
        net, pay_date = value_of(stub, "net_pay_current"), parse_date(value_of(stub, "pay_date"))
        pages = [page_of(stub, "net_pay_current"), page_of(stub, "pay_date")]
        if not isinstance(net, (int, float)) or isinstance(net, bool) or pay_date is None:
            checks.append(result(name, "cannot_check",
                                 "net pay or pay date not extracted from the pay stub", pages))
            continue
        covering = []
        for bank in by_type.get("bank_statement", []):
            p0 = parse_date(value_of(bank, "statement_period_start"))
            p1 = parse_date(value_of(bank, "statement_period_end"))
            if p0 and p1 and p0 <= pay_date <= p1:
                covering.append(bank)
        if not covering:
            checks.append(result(name, "cannot_check",
                                 "no bank statement covers the pay date", pages))
            continue
        for bank in covering:
            deposits = payroll_deposits(bank)
            same = [(d, p) for a, d, p in deposits if money_equal(a, net)]
            dated = [(abs((d - pay_date).days), p) for d, p in same if d]
            near = [(n, p) for n, p in dated if n <= DEPOSIT_WINDOW_DAYS]
            if not deposits:
                checks.append(result(name, "cannot_check",
                                     "no payroll deposits extracted from the bank statement", pages))
            elif near:
                days, page = min(near, key=lambda x: x[0])
                when = "on the pay date" if days == 0 else f"{days} day(s) from the pay date"
                checks.append(result(name, "match", f"a payroll deposit has the net pay amount, "
                                     f"posted {when}", pages + [page]))
            elif dated:
                checks.append(result(name, "differs", "a deposit has the net pay amount but posted "
                                     f"more than {DEPOSIT_WINDOW_DAYS} days from the pay date",
                                     pages + [p for _, p in dated]))
            elif same:
                checks.append(result(name, "cannot_check", "a deposit has the net pay amount, but "
                                     "its date is missing or unreadable",
                                     pages + [p for _, p in same]))
            else:
                checks.append(result(name, "differs", "no payroll deposit has the net pay amount; "
                                     "split deposits are a common reason", pages))

    for bank in by_type.get("bank_statement", []):
        vals = [value_of(bank, k) for k in
                ("beginning_balance", "total_deposits", "total_withdrawals", "ending_balance")]
        pages = [page_of(bank, "ending_balance")]
        if not all(isinstance(v, (int, float)) and not isinstance(v, bool) for v in vals):
            checks.append(result("bank balance arithmetic", "cannot_check",
                                 "a balance or total was not extracted", pages))
        elif money_equal(vals[0] + vals[1] - vals[2], vals[3]):
            checks.append(result("bank balance arithmetic", "match",
                                 "beginning + deposits - withdrawals = ending balance", pages))
        else:
            checks.append(result("bank balance arithmetic", "differs",
                                 "beginning + deposits - withdrawals doesn't equal the ending "
                                 "balance; check the extracted totals", pages))
    return checks


def incomplete_reasons(report) -> list[str]:
    """Why the review didn't complete, from the recorded outcomes (not from message text)."""
    reasons = []
    if not report.get("split_ok", True):
        reasons.append("the split failed or was malformed, so the document boundaries are a guess")
    docs = report["documents"]
    if not any(d.get("status") == "extracted" for d in docs):
        reasons.append("no document returned extracted values")
    return reasons


def is_incomplete(report) -> bool:
    return bool(incomplete_reasons(report))


def summarize(report, show_values=False) -> str:
    """Summary for the terminal. Values are left out unless show_values: terminal and agent
    logs are often kept. Field names and labels from responses are sanitized."""
    docs = report["documents"]
    flags = sum(len(d["review"]) for d in docs) + len(report.get("split_problems", []))
    diffs = [c for c in report.get("cross_checks", []) if c["result"] in ("differs", "partial")]
    lines = []
    if report.get("incomplete"):
        why = "; ".join(report.get("incomplete_reasons") or incomplete_reasons(report))
        lines.append(f"REVIEW INCOMPLETE: {why}. Don't treat this as a review result.")
    lines.append(f"{report['file']} ({report['source']}): {len(docs)} document(s), "
                 f"{sum(len(d['fields']) for d in docs)} field(s), {flags} to check by hand, "
                 f"{len(diffs)} cross-document difference(s).")
    billed = []
    if report.get("cost_usd") is not None:
        billed.append(f"${report['cost_usd']:.4f}")
    if report.get("cost_credits") is not None:
        billed.append(f"{report['cost_credits']:g} credits")
    if report.get("cost_unreported_calls"):
        billed.append(f"cost not reported for {report['cost_unreported_calls']} call(s)")
    if billed:
        lines.append("Billed: " + ", ".join(billed))
    for p in report.get("split_problems", []):
        lines.append(f"! split: {safe_text(p, 200)}")
    for d in docs:
        p0, p1 = d["pages"]
        pages = f"page {p0}" if p0 == p1 else f"pages {p0}-{p1}"
        score = f"{d['type_score']:.2f}" if is_score(d["type_score"]) else "?"
        ru = d.get("runner_up")
        nxt = f", next: {ru['type']} {ru['score']:.2f}" if ru else ""
        lines.append(f"- {d['type'] or 'unknown'} ({pages}, type score {score}{nxt})")
        for path, f in d["fields"].items():
            mark = "CHECK  " if f["flag"] else "no flag"
            where = f"p.{f['page']}" if f["page"] else "no source"
            value = f" = {safe_text(json.dumps(f['value']))}" if show_values else ""
            lines.append(f"    {mark} {safe_text(path)}{value} ({where})")
        for r in d["review"]:
            if r["field"].startswith("("):
                lines.append(f"    CHECK   {r['field']}: {safe_text(r['reason'], 200)}")
    for c in report.get("cross_checks", []):
        pages = ", ".join(f"p.{p}" for p in c["pages"]) or "no pages"
        lines.append(f"* {c['check']}: {c['result']} ({c['detail']}; {pages})")
    lines.append("CHECK = a person should look at it; the report says why. No flag doesn't mean "
                 "verified. A difference is a prompt to look, not a fraud or credit signal. "
                 "Document review support, not a lending decision.")
    return "\n".join(lines)


def check_output_path(out: Path, inp: Path, overwrite: bool) -> None:
    if out.is_symlink() or out.is_dir():
        raise ValueError(f"--out must be a regular file path: {out}")
    if out.resolve() == inp.resolve():
        raise ValueError("--out would overwrite the input file")
    if out.exists() and not overwrite:
        raise ValueError(f"--out already exists: {out} (pass --overwrite to replace it)")
    out.parent.mkdir(parents=True, exist_ok=True)
    if not os.access(out.parent, os.W_OK):
        raise ValueError(f"output directory is not writable: {out.parent}")


def write_private(path: Path, data: bytes, overwrite: bool) -> None:
    """Write at 0600 without following a symlink or writing through a hard link. Without
    overwrite, an existing file is refused."""
    if overwrite and path.exists() and path.lstat().st_nlink > 1:
        raise ValueError(f"{path} has other hard links; refusing to overwrite it")
    flags = os.O_WRONLY | os.O_CREAT | O_NOFOLLOW | (os.O_TRUNC if overwrite else os.O_EXCL)
    fd = os.open(path, flags, 0o600)
    with os.fdopen(fd, "wb") as f:
        if hasattr(os, "fchmod"):
            os.fchmod(f.fileno(), 0o600)
        f.write(data)


def file_sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


# --------------------------------------------------------------------------------------------
# Keys
# --------------------------------------------------------------------------------------------
def key_file_path() -> Path:
    """Saved-key location used when no environment variable is set: NUTRIENT_EXTRACT_API_KEY_FILE,
    else ~/.config/nutrient/data-extraction-api-key. Lets apps that don't inherit a terminal's
    environment, such as desktop apps, find the key."""
    custom = os.environ.get(KEY_FILE_VAR)
    return Path(custom).expanduser() if custom else Path.home() / DEFAULT_KEY_FILE


def read_key_file(path: Path):
    """The key from a saved file, or None when there is no file. The file is opened without
    following a symlink and must be a regular file you own, with one link, readable only by you
    (0600 or 0400). Raises ValueError otherwise."""
    try:
        fd = os.open(path, os.O_RDONLY | O_NOFOLLOW)
    except FileNotFoundError:
        return None
    except OSError:
        raise ValueError(f"{path} can't be opened; it must be a regular file, not a link")
    with os.fdopen(fd, "rb") as f:
        st = os.fstat(f.fileno())
        if not stat.S_ISREG(st.st_mode):
            raise ValueError(f"{path} must be a regular file")
        if hasattr(os, "getuid") and st.st_uid != os.getuid():
            raise ValueError(f"{path} must be owned by you")
        if st.st_nlink != 1:
            raise ValueError(f"{path} must not have other hard links")
        if os.name == "posix" and st.st_mode & 0o077:
            raise ValueError(f"{path} can be read by other users; run: chmod 600 {path}")
        return normalize_key(f.read(4096).decode("utf-8", "replace"))


def require_key() -> str:
    global LOADED_KEY
    for var in KEY_VARS:
        if var not in os.environ:
            continue
        try:
            key = normalize_key(os.environ[var])
        except ValueError as e:
            print(f"Error: {var} {e}. Check the value you exported.", file=sys.stderr)
            sys.exit(EXIT_ERROR)
        if not key:
            print(f"Error: {var} is set but empty. Unset it or export the key.", file=sys.stderr)
            sys.exit(EXIT_ERROR)
        LOADED_KEY = key
        return key
    path = key_file_path()
    try:
        key = read_key_file(path)
    except ValueError as e:
        print(f"Error: saved key file: {e}", file=sys.stderr)
        sys.exit(EXIT_ERROR)
    if key:
        LOADED_KEY = key
        return key
    print("NUTRIENT_EXTRACT_API_KEY is not set and no saved key was found. Export a Nutrient API "
          f"key with Data Extraction access, or save it to {path} with permissions 600.",
          file=sys.stderr)
    sys.exit(EXIT_ERROR)


# --------------------------------------------------------------------------------------------
# Fetching responses: live API or saved files
# --------------------------------------------------------------------------------------------
class ApiError(RuntimeError):
    def __init__(self, message, unreachable=False):
        super().__init__(message)
        self.unreachable = unreachable


def call(client, key, endpoint, name, pdf_bytes, instructions, sleep=time.sleep):
    """POST one Data Extraction request. Every request is billed once the server accepts it, so
    only requests that never reached the server (a connection error) and 429 rate limits are
    retried; timeouts and 5xx errors are not, so a page is never billed twice."""
    import httpx

    for attempt in range(len(RETRY_DELAYS) + 1):
        last = attempt == len(RETRY_DELAYS)
        try:
            r = client.post(f"{API}/{endpoint}", headers={"Authorization": f"Bearer {key}"},
                            files={"file": (name, pdf_bytes, "application/pdf")},
                            data={"instructions": json.dumps(instructions)})
        except (httpx.ConnectError, httpx.ConnectTimeout) as e:
            if not last:
                sleep(RETRY_DELAYS[attempt])
                continue
            raise ApiError(f"{endpoint}: can't connect to api.nutrient.io ({type(e).__name__})",
                           unreachable=True) from None
        except httpx.HTTPError as e:
            raise ApiError(f"{endpoint}: request failed ({type(e).__name__}); not retried, "
                           "because the server may already have billed it") from None
        if r.status_code == 429 and not last:
            try:
                wait = min(float(r.headers.get("retry-after", RETRY_DELAYS[attempt])), MAX_RETRY_AFTER)
            except ValueError:
                wait = RETRY_DELAYS[attempt]
            sleep(max(wait, 0))
            continue
        if r.status_code // 100 != 2:
            raise ApiError(f"{endpoint}: {api_error_summary(r.status_code, r.text)}",
                           unreachable=r.status_code == 403)
        try:
            body = r.json()
        except ValueError:
            raise ApiError(f"{endpoint}: the API returned a non-JSON response") from None
        if not isinstance(body, dict):
            raise ApiError(f"{endpoint}: the API returned an unexpected response")
        return body
    raise ApiError(f"{endpoint}: still rate-limited after retries")


class LiveApi:
    """Calls the Data Extraction API, adds up the cost, and optionally saves each response."""

    def __init__(self, client, key, save_dir=None, overwrite=False):
        self.client, self.key, self.save_dir, self.overwrite = client, key, save_dir, overwrite
        self.cost = {"usd": None, "credits": None}
        self.unreported = 0  # responses that reported no cost

    def __call__(self, endpoint, name, pdf_bytes, instructions):
        body = call(self.client, self.key, endpoint, name, pdf_bytes, instructions)
        cost = usage_cost(body)
        if cost is None:
            self.unreported += 1
        else:
            amount, unit = cost
            self.cost[unit] = (self.cost[unit] or 0.0) + amount
        if self.save_dir:
            saved = {k: v for k, v in body.items() if k not in ("usage", "requestId")}
            write_private(Path(self.save_dir) / f"{endpoint}-{Path(name).stem}.json",
                          (json.dumps(saved, indent=1) + "\n").encode(), self.overwrite)
        return body


class SavedResponses:
    """Reads responses saved earlier by --save-responses, or by an agent that ran the same
    requests through the Nutrient connector. File names: split-<stem>.json,
    classify-<stem>-p<start>-<end>.json, extract-<stem>-p<start>-<end>.json."""

    cost = None

    def __init__(self, directory: Path):
        self.directory = directory

    def __call__(self, endpoint, name, pdf_bytes, instructions):
        return load_saved_response(self.directory, endpoint, name)


def load_saved_response(directory: Path, endpoint: str, name: str) -> dict:
    """One saved response. A body without the "output" wrapper (as some connectors return it) is
    wrapped, and a connector tool result that nests the native body under "result" is unwrapped.
    A compact tool result with only a "result_summary" is refused: it has no citations. Files over
    10 MB or that aren't a JSON object are refused."""
    path = directory / f"{endpoint}-{Path(name).stem}.json"
    if not path.is_file() or path.is_symlink():
        raise ApiError(f"{endpoint}: no saved response {path.name}")
    if path.stat().st_size > MAX_RESPONSE_BYTES:
        raise ApiError(f"{endpoint}: {path.name} is over 10 MB")
    try:
        body = json.loads(path.read_text())
    except (ValueError, UnicodeDecodeError):
        raise ApiError(f"{endpoint}: {path.name} is not valid JSON") from None
    if not isinstance(body, dict):
        raise ApiError(f"{endpoint}: {path.name} is not a JSON object")
    if "output" not in body and isinstance(body.get("result"), dict) \
            and isinstance(body["result"].get("output"), dict):
        body = body["result"]
    if "output" not in body and "result_summary" in body:
        raise ApiError(f"{endpoint}: {path.name} is a compact connector summary without "
                       "citations; save the downloaded native result instead")
    if "output" not in body and any(k in body for k in ("segments", "classification", "data")):
        body = {"output": body}
    return body


def make_manifest(inp: Path, pages: int, mode: str) -> dict:
    return {"input_sha256": file_sha256(inp), "pages": pages, "mode": mode,
            "report_version": REPORT_VERSION}


def check_manifest(directory: Path, inp: Path, pages: int):
    """Returns a warning string, or raises ValueError when the responses belong to another file."""
    path = directory / MANIFEST
    if not path.is_file():
        return "no manifest.json: the saved responses aren't tied to this PDF"
    try:
        m = json.loads(path.read_text())
    except ValueError:
        raise ValueError(f"{MANIFEST} is not valid JSON") from None
    if m.get("input_sha256") != file_sha256(inp) or m.get("pages") != pages:
        raise ValueError(f"the saved responses in {directory} belong to a different PDF")
    return None


def check_response_dir(directory: Path, inp: Path, pages: int) -> None:
    """Raises ValueError when the folder already holds saved responses that aren't tied to this
    PDF. Response names depend only on the file name and page ranges, so a reused folder could
    put one borrower's response into another borrower's report when a download is missed."""
    if not directory.is_dir():
        return
    if not any(p.suffix == ".json" and p.name.startswith(("split-", "classify-", "extract-"))
               for p in directory.iterdir()):
        return
    try:
        if check_manifest(directory, inp, pages) is None:
            return  # the same PDF: running it again is safe
    except ValueError:
        pass
    raise ValueError(f"{directory} already holds saved responses for another PDF, or responses "
                     "not tied to any PDF. Use a new, empty folder for each loan file.")


def segment_bytes(reader, start, end) -> bytes:
    from pypdf import PdfWriter

    w = PdfWriter()
    for i in range(start - 1, end):
        w.add_page(reader.pages[i])
    buf = io.BytesIO()
    w.write(buf)
    return buf.getvalue()


def run_pipeline(inp, reader, pages, args, fetch):
    """Split, classify, and extract through `fetch`, then build each document's report.
    Returns (documents, split_problems, split_ok). Raises ApiError(unreachable) when the first call can't
    reach the API."""
    documents, split_problems = [], []
    try:
        split = fetch("split", inp.name, inp.read_bytes(), {})
        raw_segments = (split.get("output") or {}).get("segments") \
            if isinstance(split.get("output"), dict) else None
    except ApiError as e:
        if e.unreachable:
            raise
        raw_segments, split_problems = None, [f"split failed ({e})"]
    segments, problems = validate_segments(raw_segments, pages)
    split_problems += problems
    split_ok = not segments[0].get("fallback")
    for seg in segments:
        name = f"{inp.stem}-p{seg['startPage']}-{seg['endPage']}.pdf"
        classification = extraction = error = None
        try:
            part = segment_bytes(reader, seg["startPage"], seg["endPage"])
            cls = fetch("classify", name, part, {"labels": classify_labels()})
            out = cls.get("output") if isinstance(cls.get("output"), dict) else {}
            classification = out.get("classification")
            label = classification.get("label") if isinstance(classification, dict) else None
            score = classification.get("score") if isinstance(classification, dict) else None
            instructions = extract_instructions(label, args.mode) \
                if label in DOC_TYPES and is_score(score) and score >= MIN_TYPE_SCORE else None
            if instructions:
                extraction = fetch("extract", name, part, instructions)
        except ApiError as e:
            error = str(e)
        except Exception as e:  # noqa: BLE001 - one bad document must not stop the run
            error = f"could not process this document ({type(e).__name__})"
        try:
            doc = build_document_report(seg, classification, extraction,
                                        args.min_groundedness, error=error,
                                        min_type_margin=args.min_type_margin)
        except Exception as e:  # noqa: BLE001
            doc = build_document_report(seg, None, None, args.min_groundedness,
                                        error=f"unexpected response shape ({type(e).__name__})")
        documents.append(doc)
    return documents, split_problems, split_ok


# --------------------------------------------------------------------------------------------
# CLI
# --------------------------------------------------------------------------------------------
def groundedness_arg(value):
    try:
        x = float(value)
    except ValueError:
        raise argparse.ArgumentTypeError("must be a number") from None
    if not math.isfinite(x) or not 0 < x <= 1:
        raise argparse.ArgumentTypeError("must be greater than 0 and at most 1")
    return x


def margin_arg(value):
    try:
        x = float(value)
    except ValueError:
        raise argparse.ArgumentTypeError("must be a number") from None
    if not math.isfinite(x) or not 0 <= x <= 1:
        raise argparse.ArgumentTypeError("must be between 0 and 1")
    return x


def build_parser():
    p = argparse.ArgumentParser(description="Review a loan file with the Nutrient Data "
                                "Extraction API: split, classify, extract, cross-check, and "
                                "list what a person should check. Not a lending decision.")
    p.add_argument("--input", required=True, help="Loan file: one PDF with one or more documents.")
    p.add_argument("--out", help="JSON report path. Default: <input-stem>-review.json.")
    p.add_argument("--overwrite", action="store_true",
                   help="Replace --out (and files in --save-responses) if they exist.")
    p.add_argument("--mode", default="auto", choices=sorted(PRICE_PER_PAGE),
                   help="Parse mode before extraction (default: auto, which reads checkboxes).")
    p.add_argument("--min-groundedness", type=groundedness_arg, default=DEFAULT_MIN_GROUNDEDNESS)
    p.add_argument("--min-type-margin", type=margin_arg, default=0.0,
                   help="Flag a document type for review when its score leads the runner-up "
                        "label by less than this. Default 0 (off): set it from your own "
                        "representative packets.")
    p.add_argument("--confirm-over", type=int, default=DEFAULT_CONFIRM_OVER,
                   help=f"Stop above this many pages unless --yes (default {DEFAULT_CONFIRM_OVER}).")
    p.add_argument("--yes", action="store_true",
                   help="Proceed past the cost gate. Only after the user has confirmed.")
    p.add_argument("--show-values", action="store_true",
                   help="Print extracted values in the summary (they are always in the report).")
    p.add_argument("--save-responses", metavar="DIR",
                   help="Save each raw API response to DIR (0700). They hold full borrower data: "
                        "use only with fictional or authorized test files.")
    p.add_argument("--from-responses", metavar="DIR",
                   help="Make no API calls: read saved responses from DIR, such as ones an agent "
                        "got through the Nutrient connector where api.nutrient.io is blocked.")
    p.add_argument("--init-responses", metavar="DIR",
                   help="Connector path, step 0: check the page count and cost gate, write "
                        "DIR/manifest.json for this PDF, print the labels and extract settings "
                        "to use, then exit. No API calls.")
    return p


def open_pdf(inp: Path):
    from pypdf import PdfReader
    from pypdf.errors import PdfReadError

    try:
        reader = PdfReader(str(inp))
        if reader.is_encrypted:
            print("Error: the PDF is password-protected; remove the password first.",
                  file=sys.stderr)
            sys.exit(EXIT_ERROR)
        return reader, len(reader.pages)
    except PdfReadError:
        print("Error: the file could not be read as a PDF.", file=sys.stderr)
        sys.exit(EXIT_ERROR)


def cost_gate(pages, args):
    if pages > args.confirm_over and not args.yes:
        lo, hi = cost_range(pages, args.mode)
        price = f"${lo:.2f}" if lo == hi else f"${lo:.2f}-${hi:.2f}"
        print(f"Preflight: {pages} pages exceeds --confirm-over {args.confirm_over}. Split, "
              f"classify, and extract in {args.mode} mode cost about {price} for this file "
              "(https://www.nutrient.io/guides/dws-data-extraction/pricing.md), from the plan's "
              "monthly usage first, then the wallet. Ask the user, then re-run with --yes. If you "
              "can't ask, stop here.", file=sys.stderr)
        sys.exit(EXIT_COST_GATE)


def main() -> None:
    args = build_parser().parse_args()
    modes = [m for m in (args.from_responses, args.save_responses, args.init_responses) if m]
    if len(modes) > 1:
        print("Error: use only one of --from-responses, --save-responses, --init-responses.",
              file=sys.stderr)
        sys.exit(EXIT_ERROR)
    inp = Path(args.input)
    if not inp.is_file() or inp.suffix.lower() != ".pdf":
        print(f"Error: --input must be an existing .pdf file: {inp}", file=sys.stderr)
        sys.exit(EXIT_ERROR)
    if inp.stat().st_size > MAX_BYTES:
        print("Error: the file is over 50 MiB; split it first.", file=sys.stderr)
        sys.exit(EXIT_ERROR)
    reader, pages = open_pdf(inp)

    if args.init_responses:
        cost_gate(pages, args)
        d = Path(args.init_responses)
        try:
            check_response_dir(d, inp, pages)
        except ValueError as e:
            print(f"Error: {e}", file=sys.stderr)
            sys.exit(EXIT_ERROR)
        d.mkdir(mode=0o700, parents=True, exist_ok=True)
        write_private(d / MANIFEST, (json.dumps(make_manifest(inp, pages, args.mode), indent=1)
                                     + "\n").encode(), overwrite=True)
        print(f"Wrote {d / MANIFEST} for {inp.name} ({pages} pages). Save responses in {d} as:")
        print(f"  split-{inp.stem}.json, classify-{inp.stem}-p<start>-<end>.json, "
              f"extract-{inp.stem}-p<start>-<end>.json (pages 1-based, inclusive)")
        print("Classify labels: " + json.dumps(classify_labels()))
        for t in DOC_TYPES:
            ins = extract_instructions(t, args.mode)
            if ins:
                print(f"Extract settings for {t}: parseConfig {json.dumps(ins['parseConfig'])}, "
                      f"options {json.dumps(ins['options'])}, schema scripts/schemas/{DOC_TYPES[t]['schema']}")
        return

    if args.from_responses and not Path(args.from_responses).is_dir():
        print(f"Error: --from-responses must be a folder: {args.from_responses}", file=sys.stderr)
        sys.exit(EXIT_ERROR)
    out = Path(args.out) if args.out else inp.with_name(f"{inp.stem}-review.json")
    try:
        check_output_path(out, inp, args.overwrite)
        if args.save_responses:
            check_response_dir(Path(args.save_responses), inp, pages)
            Path(args.save_responses).mkdir(mode=0o700, parents=True, exist_ok=True)
    except (ValueError, OSError) as e:
        print(f"Error: {e}", file=sys.stderr)
        sys.exit(EXIT_ERROR)

    manifest_warning = None
    if args.from_responses:
        try:
            manifest_warning = check_manifest(Path(args.from_responses), inp, pages)
        except ValueError as e:
            print(f"Error: {e}", file=sys.stderr)
            sys.exit(EXIT_ERROR)
        fetch = SavedResponses(Path(args.from_responses))
        documents, split_problems, split_ok = run_pipeline(inp, reader, pages, args, fetch)
        cost = {"usd": None, "credits": None}
        unreported = None
    else:
        key = require_key()
        cost_gate(pages, args)
        import httpx

        with httpx.Client(timeout=300, follow_redirects=False) as client:
            fetch = LiveApi(client, key, args.save_responses, args.overwrite)
            try:
                documents, split_problems, split_ok = run_pipeline(inp, reader, pages, args, fetch)
            except ApiError as e:
                print(f"Error: {e}\napi.nutrient.io isn't reachable from this environment. If the "
                      "Nutrient connector is available, use the connector path in SKILL.md "
                      "(--init-responses, then --from-responses).", file=sys.stderr)
                sys.exit(EXIT_UNREACHABLE)
            if args.save_responses:
                write_private(Path(args.save_responses) / MANIFEST,
                              (json.dumps(make_manifest(inp, pages, args.mode), indent=1)
                               + "\n").encode(), overwrite=True)
        cost = {u: None if v is None else round(v, 6) for u, v in fetch.cost.items()}
        unreported = fetch.unreported

    if manifest_warning:
        split_problems.insert(0, manifest_warning)
    report = {"report_version": REPORT_VERSION, "file": inp.name, "pages": pages,
              "source": "saved responses" if args.from_responses else "live API",
              "mode": args.mode, "min_groundedness": args.min_groundedness,
              "min_type_margin": args.min_type_margin,
              "cost_usd": cost["usd"], "cost_credits": cost["credits"],
              "cost_unreported_calls": unreported,
              "split_ok": split_ok, "split_problems": split_problems, "documents": documents,
              "cross_checks": reconcile(documents),
              "note": "Document review support only. No flag doesn't mean verified. A difference "
                      "is a prompt to look, not a fraud or credit signal. Not a lending, "
                      "eligibility, income, employment, deposit, or authenticity decision."}
    report["incomplete_reasons"] = incomplete_reasons(report)
    report["incomplete"] = bool(report["incomplete_reasons"])
    write_private(out, json.dumps(report, indent=2).encode("utf-8"), args.overwrite)
    print(f"Wrote {out}")
    print(summarize(report, args.show_values))
    if report["incomplete"]:
        sys.exit(EXIT_INCOMPLETE)


if __name__ == "__main__":
    try:
        main()
    except SystemExit:
        raise
    except Exception as e:  # noqa: BLE001
        secrets = [LOADED_KEY] + [os.environ.get(v, "").strip() for v in KEY_VARS]
        print(f"Error: {redact(type(e).__name__ + ': ' + str(e), *secrets)}", file=sys.stderr)
        sys.exit(EXIT_ERROR)
