from __future__ import annotations

import re
import sqlite3
import sys
import threading
from dataclasses import dataclass
from pathlib import Path

import httpx

from .models import Paper

EASYSCHOLAR_API_URL = "https://www.easyscholar.cc/open/getPublicationRank"

_PREPRINT_VENUES = (
    "arxiv",
    "biorxiv",
    "medrxiv",
    "chemrxiv",
    "ssrn",
    "research square",
    "techrxiv",
    "engrxiv",
    "preprints.org",
    "openalex",
    "pubmed",
    "zenodo",
    "osf preprints",
)


@dataclass(frozen=True)
class JournalMetrics:
    impact_factor: str = ""
    jcr_quartile: str = ""
    xr_rank: str = ""
    xr_category: str = ""

    def has_any(self) -> bool:
        return bool(self.impact_factor or self.jcr_quartile or self.xr_rank)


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


def parse_issns(raw_issn: str) -> list[str]:
    if not raw_issn:
        return []
    out: list[str] = []
    for part in re.split(r"[,;\s/|]+", raw_issn):
        norm = normalize_issn(part)
        if norm and norm not in out:
            out.append(norm)
    return out


def is_preprint_venue(venue: str) -> bool:
    v = (venue or "").strip().lower()
    if not v:
        return True
    return any(v == p or v.startswith(f"{p}:") or v.startswith(f"{p} ") for p in _PREPRINT_VENUES)


def default_journal_db_path() -> Path:
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        bundled = Path(sys._MEIPASS) / "paper_pulse" / "data" / "journal_metrics.db"  # type: ignore[attr-defined]
        if bundled.exists():
            return bundled
    return Path(__file__).resolve().parent / "data" / "journal_metrics.db"


_STOPWORDS = {
    "of", "on", "in", "the", "and", "for", "to", "a", "an", "with", "by", "at", "from",
    "de", "la", "le", "les", "des", "du", "und", "fur", "der", "die", "das", "et",
}

_PUBLISHER_PREFIXES = {"ieee", "acm", "siam", "asme", "spie", "acs", "rsc", "bmc", "plos", "nature", "lancet"}

_POPULAR_ALIASES: dict[str, str] = {
    "tmi": "ieeetransactionsonmedicalimaging",
    "ieeetmi": "ieeetransactionsonmedicalimaging",
    "tpami": "ieeetransactionsonpatternanalysisandmachineintelligence",
    "pami": "ieeetransactionsonpatternanalysisandmachineintelligence",
    "ieeetpami": "ieeetransactionsonpatternanalysisandmachineintelligence",
    "tip": "ieeetransactionsonimageprocessing",
    "tbme": "ieeetransactionsonbiomedicalengineering",
    "tuffc": "ieeetransactionsonultrasonicsferroelectricsandfrequencycontrol",
    "tnnls": "ieeetransactionsonneuralnetworksandlearningsystems",
    "tvcg": "ieeetransactionsonvisualizationandcomputergraphics",
    "tsp": "ieeetransactionsonsignalprocessing",
    "tmm": "ieeetransactionsonmultimedia",
    "tcyb": "ieeetransactionsoncybernetics",
    "tog": "acmtransactionsongraphics",
    "media": "medicalimageanalysis",
    "mia": "medicalimageanalysis",
    "jbo": "journalofbiomedicaloptics",
    "jmi": "journalofmedicalimaging",
    "boe": "biomedicalopticsexpress",
    "oe": "opticsexpress",
    "ol": "opticsletters",
    "lsa": "lightscienceandapplications",
    "nc": "naturecommunications",
    "ncomms": "naturecommunications",
    "nbe": "naturebiomedicalengineering",
    "nm": "naturemethods",
    "nmeth": "naturemethods",
    "nmi": "naturemachineintelligence",
    "nphoton": "naturephotonics",
    "sr": "scientificreports",
    "srep": "scientificreports",
    "pnas": "proceedingsofthenationalacademyofsciencesoftheunitedstatesofamerica",
    "nejm": "newenglandjournalofmedicine",
    "jama": "jamajournaloftheamericanmedicalassociation",
    "bmj": "bmjbritishmedicaljournal",
    "prl": "physicalreviewletters",
    "jacs": "journaloftheamericanchemicalsociety",
    "angew": "angewandtechemieinternationaledition",
    "ijcv": "internationaljournalofcomputervision",
    "jmlr": "journalofmachinelearningresearch",
    "cej": "chemicalengineeringjournal",
    "cibm": "computersinbiologyandmedicine",
    "cmpb": "computermethodsandprogramsinbiomedicine",
    "pmb": "physicsinmedicineandbiology",
    "ejnmmi": "europeanjournalofnuclearmedicineandmolecularimaging",
    "qims": "quantitativeimaginginmedicineandsurgery",
    "pa": "photoacoustics",
}


def _tokenize_journal(text: str) -> list[str]:
    if not text:
        return []
    cleaned = text.lower().replace("&", " and ")
    return re.findall(r"[a-z0-9]+", cleaned)


def _build_acronyms(tokens: list[str], sig_tokens: list[str]) -> set[str]:
    acrs: set[str] = set()
    if len(tokens) >= 2:
        acrs.add("".join(t[0] for t in tokens))
    if len(sig_tokens) >= 2:
        acrs.add("".join(t[0] for t in sig_tokens))
        if sig_tokens[0] in _PUBLISHER_PREFIXES and len(sig_tokens) >= 3:
            rest = "".join(t[0] for t in sig_tokens[1:])
            acrs.add(rest)
            acrs.add(sig_tokens[0] + rest)
            # e.g. IEEE Transactions on Pattern Analysis and Machine Intelligence -> pami
            if sig_tokens[1].startswith("trans") and len(sig_tokens) >= 4:
                acrs.add("".join(t[0] for t in sig_tokens[2:]))
    return acrs


def _ordered_prefix_match(query_tokens: list[str], target_tokens: list[str]) -> bool:
    if not query_tokens or len(query_tokens) > len(target_tokens):
        return False
    pos = 0
    for qt in query_tokens:
        found = False
        while pos < len(target_tokens):
            if target_tokens[pos].startswith(qt):
                pos += 1
                found = True
                break
            pos += 1
        if not found:
            return False
    return True


def _unordered_prefix_match(query_tokens: list[str], target_tokens: list[str]) -> bool:
    if not query_tokens or len(query_tokens) > len(target_tokens):
        return False
    used: set[int] = set()
    for qt in query_tokens:
        matched_idx = -1
        for i, tt in enumerate(target_tokens):
            if i not in used and tt.startswith(qt):
                matched_idx = i
                break
        if matched_idx < 0:
            return False
        used.add(matched_idx)
    return True


def _parse_if_float(val: str) -> float:
    try:
        return float(val)
    except Exception:  # noqa: BLE001
        return 0.0


class JournalMetricsService:
    """Fast local SQLite lookup for IF, JCR Q1-Q4, and 2026 XinRui partition + optional EasyScholar API."""

    def __init__(self, db_path: str | Path | None = None) -> None:
        self.db_path = Path(db_path) if db_path is not None else default_journal_db_path()
        self._lock = threading.RLock()
        self._conn: sqlite3.Connection | None = None
        self._api_cache: dict[str, JournalMetrics] = {}
        self._search_index: list[tuple[dict[str, str], str, str, list[str], list[str], set[str], float]] | None = None

    def _get_conn(self) -> sqlite3.Connection | None:
        if not self.db_path.exists():
            return None
        with self._lock:
            if self._conn is None:
                self._conn = sqlite3.connect(str(self.db_path), check_same_thread=False)
                self._conn.row_factory = sqlite3.Row
            return self._conn

    def count_journals(self) -> int:
        conn = self._get_conn()
        if conn is None:
            return 0
        with self._lock:
            row = conn.execute("SELECT COUNT(*) AS c FROM journals").fetchone()
            return int(row["c"]) if row else 0

    def _ensure_search_index(self) -> list[tuple[dict[str, str], str, str, list[str], list[str], set[str], float]]:
        with self._lock:
            if self._search_index is not None:
                return self._search_index
            conn = self._get_conn()
            if conn is None:
                return []
            rows = conn.execute(
                "SELECT name, norm_name, issn_p, issn_e, impact_factor, jcr_quartile, xr_rank, xr_category FROM journals"
            ).fetchall()
            index: list[tuple[dict[str, str], str, str, list[str], list[str], set[str], float]] = []
            for r in rows:
                name = str(r["name"] or "")
                norm_name = str(r["norm_name"] or "")
                issn_p = str(r["issn_p"] or "")
                issn_e = str(r["issn_e"] or "")
                if_str = str(r["impact_factor"] or "")
                entry = {
                    "name": name,
                    "issn": issn_p or issn_e,
                    "issn_p": issn_p,
                    "issn_e": issn_e,
                    "impact_factor": if_str,
                    "jcr_quartile": str(r["jcr_quartile"] or ""),
                    "xr_rank": str(r["xr_rank"] or ""),
                    "xr_category": str(r["xr_category"] or ""),
                }
                tokens = _tokenize_journal(name)
                sig_tokens = [t for t in tokens if t not in _STOPWORDS] or tokens
                acrs = _build_acronyms(tokens, sig_tokens)
                index.append((entry, name.lower(), norm_name, tokens, sig_tokens, acrs, _parse_if_float(if_str)))
            self._search_index = index
            return index

    def search_journals(self, keyword: str, limit: int = 30) -> list[dict[str, str]]:
        """Search offline journal database by full name, acronym/abbreviation, word-stem, or ISSN."""
        q = (keyword or "").strip()
        if not q:
            return []
        index = self._ensure_search_index()
        if not index:
            return []

        q_low = q.lower()
        q_norm = normalize_journal_name(q)
        q_issn = normalize_issn(q)
        q_tokens = _tokenize_journal(q)
        q_sig = [t for t in q_tokens if t not in _STOPWORDS] or q_tokens
        alias_target = _POPULAR_ALIASES.get(q_norm, "")

        scored: list[tuple[int, float, str, dict[str, str]]] = []
        for entry, low_name, norm_name, tokens, sig_tokens, acrs, if_val in index:
            score = 0
            if q_issn and (entry["issn_p"] == q_issn or entry["issn_e"] == q_issn):
                score = 120
            elif alias_target and norm_name == alias_target:
                score = 115
            elif q_norm and norm_name == q_norm:
                score = 110
            elif q_norm and q_norm in acrs:
                score = 95
            elif len(q_sig) >= 2 and _ordered_prefix_match(q_sig, sig_tokens):
                # Reward exact word-count match (e.g. "Opt Lett" -> "Optics Letters" over "Chinese Optics Letters")
                score = 90 if len(q_sig) == len(sig_tokens) else 84
            elif len(q_tokens) >= 2 and _ordered_prefix_match(q_tokens, tokens):
                score = 82
            elif len(q_sig) >= 2 and _unordered_prefix_match(q_sig, sig_tokens):
                score = 74
            elif q_low in low_name or (q_norm and q_norm in norm_name):
                score = 68 if low_name.startswith(q_low) else 60
            elif q_low in entry["issn_p"].lower() or q_low in entry["issn_e"].lower():
                score = 58
            elif len(q_norm) >= 3 and any(a.startswith(q_norm) for a in acrs):
                score = 50

            if score > 0:
                scored.append((score, if_val, low_name, entry))

        scored.sort(key=lambda x: (-x[0], -x[1], x[2]))
        return [item[3] for item in scored[: max(1, int(limit))]]

    def close(self) -> None:
        with self._lock:
            if self._conn is not None:
                self._conn.close()
                self._conn = None

    def lookup_local(self, venue: str, issn: str = "") -> JournalMetrics:
        conn = self._get_conn()
        if conn is None:
            return JournalMetrics()

        journal_id: int | None = None
        issns = parse_issns(issn)
        with self._lock:
            for code in issns:
                row = conn.execute("SELECT journal_id FROM issn_map WHERE issn = ?", (code,)).fetchone()
                if row is not None:
                    journal_id = int(row["journal_id"])
                    break

            if journal_id is None and venue and not is_preprint_venue(venue):
                norm = normalize_journal_name(venue)
                if norm:
                    row = conn.execute(
                        "SELECT journal_id FROM name_map WHERE norm_name = ?", (norm,)
                    ).fetchone()
                    if row is not None:
                        journal_id = int(row["journal_id"])

            if journal_id is None:
                return JournalMetrics()

            jrow = conn.execute(
                "SELECT impact_factor, jcr_quartile, xr_rank, xr_category FROM journals WHERE id = ?",
                (journal_id,),
            ).fetchone()
            if jrow is None:
                return JournalMetrics()

            return JournalMetrics(
                impact_factor=str(jrow["impact_factor"] or "").strip(),
                jcr_quartile=str(jrow["jcr_quartile"] or "").strip(),
                xr_rank=str(jrow["xr_rank"] or "").strip(),
                xr_category=str(jrow["xr_category"] or "").strip(),
            )

    def lookup_easyscholar(self, venue: str, secret_key: str) -> JournalMetrics:
        key = secret_key.strip()
        if not key or not venue or is_preprint_venue(venue):
            return JournalMetrics()

        cache_k = normalize_journal_name(venue)
        if cache_k in self._api_cache:
            return self._api_cache[cache_k]

        try:
            with httpx.Client(timeout=10.0, follow_redirects=True) as client:
                resp = client.get(
                    EASYSCHOLAR_API_URL,
                    params={"secretKey": key, "publicationName": venue.strip()},
                )
                resp.raise_for_status()
                payload = resp.json()
            if payload.get("code") != 200:
                return JournalMetrics()
            rank_data = (payload.get("data") or {}).get("officialRank") or {}
            all_rank = rank_data.get("all") or rank_data.get("select") or {}

            impact = str(all_rank.get("sciif") or "").strip()
            jcr = str(all_rank.get("sci") or "").strip().upper()
            xr_raw = str(all_rank.get("xr") or all_rank.get("sciUp") or "").strip()
            xr_warn = str(all_rank.get("xrWarn") or "").strip()
            if xr_warn:
                xr_raw = "Under Review"
            elif xr_raw in ("1", "2", "3", "4"):
                xr_raw = f"{xr_raw}区"

            result = JournalMetrics(impact_factor=impact, jcr_quartile=jcr, xr_rank=xr_raw)
            self._api_cache[cache_k] = result
            return result
        except Exception:  # noqa: BLE001
            return JournalMetrics()

    def lookup(self, venue: str, issn: str = "", *, easyscholar_key: str = "") -> JournalMetrics:
        # Pure preprints without journal ISSN should never receive journal metrics.
        if is_preprint_venue(venue) and not parse_issns(issn):
            return JournalMetrics()

        local = self.lookup_local(venue, issn)
        if easyscholar_key.strip() and (not local.impact_factor or not local.jcr_quartile or not local.xr_rank):
            remote = self.lookup_easyscholar(venue, easyscholar_key)
            return JournalMetrics(
                impact_factor=local.impact_factor or remote.impact_factor,
                jcr_quartile=local.jcr_quartile or remote.jcr_quartile,
                xr_rank=local.xr_rank or remote.xr_rank,
                xr_category=local.xr_category or remote.xr_category,
            )
        return local

    def enrich_paper(self, paper: Paper, *, easyscholar_key: str = "") -> bool:
        metrics = self.lookup(paper.venue, paper.issn, easyscholar_key=easyscholar_key)
        if not metrics.has_any():
            return False
        changed = False
        if metrics.impact_factor and paper.impact_factor != metrics.impact_factor:
            paper.impact_factor = metrics.impact_factor
            changed = True
        if metrics.jcr_quartile and paper.jcr_quartile != metrics.jcr_quartile:
            paper.jcr_quartile = metrics.jcr_quartile
            changed = True
        if metrics.xr_rank and paper.xr_rank != metrics.xr_rank:
            paper.xr_rank = metrics.xr_rank
            changed = True
        if metrics.xr_category and paper.xr_category != metrics.xr_category:
            paper.xr_category = metrics.xr_category
            changed = True
        return changed


_DEFAULT_SERVICE: JournalMetricsService | None = None


def get_journal_metrics_service() -> JournalMetricsService:
    global _DEFAULT_SERVICE
    if _DEFAULT_SERVICE is None:
        _DEFAULT_SERVICE = JournalMetricsService()
    return _DEFAULT_SERVICE
