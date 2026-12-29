from __future__ import annotations

import csv
import io
import re
import sqlite3
from pathlib import Path

import httpx

JCR_CSV_URL = "https://raw.githubusercontent.com/lcpmgh/journal/master/journal_jcr_2025.csv"
XR_CSV_URL = "https://raw.githubusercontent.com/lcpmgh/journal/master/journal_xr_2026.csv"
OUT_DB = Path(__file__).resolve().parent.parent / "paper_pulse" / "data" / "journal_metrics.db"

_QUARTILE_RANK = {"Q1": 1, "Q2": 2, "Q3": 3, "Q4": 4}


def normalize_journal_name(name: str) -> str:
    if not name:
        return ""
    s = name.strip().lower()
    s = s.replace("&", " and ")
    s = re.sub(r"^(the|a|an)\s+", "", s)
    s = re.sub(r"[^a-z0-9\u4e00-\u9fff]+", "", s)
    return s


def normalize_issn(issn: str) -> str:
    if not issn:
        return ""
    raw = re.sub(r"[^0-9xX]", "", issn.strip().upper())
    if len(raw) == 8:
        return f"{raw[:4]}-{raw[4:]}"
    return ""


def _parse_float(val: str) -> float:
    try:
        return float(val.strip())
    except Exception:  # noqa: BLE001
        return -1.0


def _best_quartile(q1: str, q2: str) -> str:
    r1 = _QUARTILE_RANK.get(q1, 99)
    r2 = _QUARTILE_RANK.get(q2, 99)
    return q1 if r1 <= r2 else q2


def _format_xr_rank(raw: str) -> str:
    val = (raw or "").strip()
    if not val:
        return ""
    if val in ("1", "2", "3", "4"):
        return f"{val}区"
    low = val.lower()
    if "review" in low or "warn" in low:
        return "Under Review"
    return val


def _best_xr_rank(r1: str, r2: str) -> str:
    order = {"1区": 1, "2区": 2, "3区": 3, "4区": 4, "Under Review": 5}
    if not r1:
        return r2
    if not r2:
        return r1
    if r1 == "Under Review" or r2 == "Under Review":
        return "Under Review"
    return r1 if order.get(r1, 99) <= order.get(r2, 99) else r2


def download_text(url: str) -> str:
    print(f"Downloading {url} ...")
    with httpx.Client(timeout=120.0, follow_redirects=True) as client:
        resp = client.get(url)
        resp.raise_for_status()
        return resp.content.decode("utf-8-sig", errors="replace")


def build_database(out_path: Path = OUT_DB) -> None:
    jcr_text = download_text(JCR_CSV_URL)
    xr_text = download_text(XR_CSV_URL)

    # Keyed by canonical record key (issn_p or issn_e or norm_name)
    records: dict[str, dict[str, str]] = {}
    issn_to_key: dict[str, str] = {}
    name_to_key: dict[str, str] = {}

    def find_or_create_key(name: str, issn_p: str, issn_e: str) -> str:
        norm_name = normalize_journal_name(name)
        for cand in (issn_p, issn_e):
            if cand and cand in issn_to_key:
                return issn_to_key[cand]
        if norm_name and norm_name in name_to_key:
            return name_to_key[norm_name]
        key = issn_p or issn_e or norm_name
        records[key] = {
            "name": name.strip(),
            "norm_name": norm_name,
            "issn_p": issn_p,
            "issn_e": issn_e,
            "impact_factor": "",
            "jcr_quartile": "",
            "jcr_year": "",
            "xr_rank": "",
            "xr_category": "",
        }
        if issn_p:
            issn_to_key[issn_p] = key
        if issn_e:
            issn_to_key[issn_e] = key
        if norm_name:
            name_to_key[norm_name] = key
        return key

    # 1. Parse JCR 2025 (keep latest year per journal, best quartile across categories)
    jcr_reader = csv.DictReader(io.StringIO(jcr_text))
    jcr_rows_used = 0
    for row in jcr_reader:
        year = (row.get("Year") or "").strip()
        if year and year < "2024":
            continue
        name = (row.get("Name") or "").strip()
        issn_p = normalize_issn(row.get("ISSN_P") or "")
        issn_e = normalize_issn(row.get("ISSN_E") or "")
        if not name and not issn_p and not issn_e:
            continue

        key = find_or_create_key(name, issn_p, issn_e)
        rec = records[key]
        if issn_p:
            issn_to_key[issn_p] = key
            if not rec["issn_p"]:
                rec["issn_p"] = issn_p
        if issn_e:
            issn_to_key[issn_e] = key
            if not rec["issn_e"]:
                rec["issn_e"] = issn_e

        jif_raw = (row.get("JIF") or "").strip()
        jif_q = (row.get("JIF_Q") or "").strip().upper()
        if jif_q not in _QUARTILE_RANK:
            jif_q = ""

        # Prefer newer year; within same year keep highest IF and highest quartile
        if not rec["jcr_year"] or year > rec["jcr_year"]:
            rec["jcr_year"] = year
            rec["impact_factor"] = "" if jif_raw.upper() in ("N/A", "NA", "<0.1") else jif_raw
            if jif_raw == "<0.1":
                rec["impact_factor"] = "<0.1"
            rec["jcr_quartile"] = jif_q
        elif year == rec["jcr_year"]:
            if _parse_float(jif_raw) > _parse_float(rec["impact_factor"]):
                rec["impact_factor"] = jif_raw
            if jif_q:
                rec["jcr_quartile"] = _best_quartile(rec["jcr_quartile"], jif_q)
        jcr_rows_used += 1

    # 2. Parse XinRui 2026
    xr_reader = csv.DictReader(io.StringIO(xr_text))
    xr_rows_used = 0
    for row in xr_reader:
        name = (row.get("Name") or "").strip()
        issn_p = normalize_issn(row.get("ISSN_P") or "")
        issn_e = normalize_issn(row.get("ISSN_E") or "")
        if not name and not issn_p and not issn_e:
            continue

        key = find_or_create_key(name, issn_p, issn_e)
        rec = records[key]
        if name and not rec["name"]:
            rec["name"] = name
        norm_name = normalize_journal_name(name)
        if norm_name and norm_name not in name_to_key:
            name_to_key[norm_name] = key
        if issn_p:
            issn_to_key[issn_p] = key
            if not rec["issn_p"]:
                rec["issn_p"] = issn_p
        if issn_e:
            issn_to_key[issn_e] = key
            if not rec["issn_e"]:
                rec["issn_e"] = issn_e

        rank = _format_xr_rank(row.get("Journal_ranking") or "")
        cat = (row.get("Category") or "").strip()
        rec["xr_rank"] = _best_xr_rank(rec["xr_rank"], rank)
        if cat and not rec["xr_category"]:
            rec["xr_category"] = cat
        xr_rows_used += 1

    out_path.parent.mkdir(parents=True, exist_ok=True)
    if out_path.exists():
        out_path.unlink()

    conn = sqlite3.connect(str(out_path))
    with conn:
        conn.executescript(
            """
            CREATE TABLE journals (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                norm_name TEXT NOT NULL,
                issn_p TEXT NOT NULL,
                issn_e TEXT NOT NULL,
                impact_factor TEXT NOT NULL,
                jcr_quartile TEXT NOT NULL,
                jcr_year TEXT NOT NULL,
                xr_rank TEXT NOT NULL,
                xr_category TEXT NOT NULL
            );
            CREATE TABLE issn_map (
                issn TEXT PRIMARY KEY,
                journal_id INTEGER NOT NULL
            );
            CREATE TABLE name_map (
                norm_name TEXT PRIMARY KEY,
                journal_id INTEGER NOT NULL
            );
            """
        )

        key_to_id: dict[str, int] = {}
        for key, rec in records.items():
            cur = conn.execute(
                """
                INSERT INTO journals
                    (name, norm_name, issn_p, issn_e, impact_factor, jcr_quartile, jcr_year, xr_rank, xr_category)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    rec["name"],
                    rec["norm_name"],
                    rec["issn_p"],
                    rec["issn_e"],
                    rec["impact_factor"],
                    rec["jcr_quartile"],
                    rec["jcr_year"],
                    rec["xr_rank"],
                    rec["xr_category"],
                ),
            )
            key_to_id[key] = int(cur.lastrowid)

        for issn, key in issn_to_key.items():
            jid = key_to_id.get(key)
            if issn and jid is not None:
                conn.execute("INSERT OR IGNORE INTO issn_map (issn, journal_id) VALUES (?, ?)", (issn, jid))

        for nname, key in name_to_key.items():
            jid = key_to_id.get(key)
            if nname and jid is not None:
                conn.execute("INSERT OR IGNORE INTO name_map (norm_name, journal_id) VALUES (?, ?)", (nname, jid))

    conn.execute("VACUUM")
    conn.close()

    size_mb = out_path.stat().st_size / (1024 * 1024)
    print(
        f"Built {out_path} ({size_mb:.2f} MB) | "
        f"journals={len(records)} | issns={len(issn_to_key)} | names={len(name_to_key)} | "
        f"jcr_rows={jcr_rows_used} | xr_rows={xr_rows_used}"
    )


if __name__ == "__main__":
    build_database()
