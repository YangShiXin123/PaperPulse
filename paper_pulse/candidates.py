"""Academic English candidate-term recommender (offline glossary + Wikidata + OpenAlex)."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
import re

from .fetchers.base import FallbackHttpClient
from .models import clean_whitespace
from .translator import (
    has_chinese,
    split_query_terms,
    translate_queries_to_en,
    try_expand_search_queries_offline,
)

WIKIDATA_API_URL = "https://www.wikidata.org/w/api.php"
OPENALEX_KEYWORDS_URL = "https://api.openalex.org/keywords"
OPENALEX_TOPICS_URL = "https://api.openalex.org/topics"
_USER_AGENT = "PaperPulse/1.2 (+https://github.com/YangShiXin123/PaperPulse)"


@dataclass(slots=True)
class CandidateTerm:
    term: str
    source: str  # "词库" | "Wikidata" | "OpenAlex" | "翻译"
    note: str = ""


# Curated high-precision synonym & sub-concept groups (matched by Chinese or English seed)
_CURATED_GROUPS: tuple[tuple[tuple[str, ...], tuple[str, ...]], ...] = (
    (
        ("磁粒子成像", "磁纳米粒子成像", "magnetic particle imaging", "mpi"),
        (
            "magnetic particle imaging",
            "magnetic particle tomography",
            "magnetic particle imager",
            "MPI reconstruction",
            "magnetic particle spectroscopy",
            "superparamagnetic iron oxide tracer",
        ),
    ),
    (
        ("三级淋巴结构", "tertiary lymphoid structures", "tertiary lymphoid structure", "tls"),
        (
            "tertiary lymphoid structures",
            "tertiary lymphoid organs",
            "ectopic lymphoid structures",
            "intratumoral TLS",
            "TLS",
        ),
    ),
    (
        (
            "多重免疫组织化学",
            "多重免疫组化",
            "多重免疫荧光",
            "multiplex immunohistochemistry",
            "multiplex immunofluorescence",
            "mihc",
            "mif",
        ),
        (
            "multiplex immunohistochemistry",
            "mIHC",
            "multiplex immunofluorescence",
            "mIF",
            "spatial proteomics",
            "multiplexed tissue imaging",
        ),
    ),
    (
        ("虚拟染色", "免疫标志物虚拟染色", "virtual staining", "digital staining"),
        (
            "virtual staining",
            "digital staining",
            "stain-free histology",
            "virtual immunohistochemistry",
            "label-free histopathology",
        ),
    ),
    (
        ("光声成像", "光声断层成像", "photoacoustic imaging", "optoacoustic imaging"),
        (
            "photoacoustic imaging",
            "optoacoustic imaging",
            "photoacoustic tomography",
            "photoacoustic microscopy",
            "multispectral optoacoustic tomography",
        ),
    ),
    (
        ("超声成像", "超声造影", "ultrasound imaging", "ultrasonography"),
        (
            "ultrasound imaging",
            "ultrasonography",
            "contrast-enhanced ultrasound",
            "ultrasound localization microscopy",
            "photoacoustic ultrasound",
        ),
    ),
    (
        ("磁共振成像", "磁共振", "magnetic resonance imaging", "mri"),
        (
            "magnetic resonance imaging",
            "MRI",
            "quantitative MRI",
            "diffusion MRI",
            "functional MRI",
        ),
    ),
    (
        ("光学相干断层扫描", "光学相干层析", "optical coherence tomography", "oct"),
        (
            "optical coherence tomography",
            "OCT",
            "OCT angiography",
            "optical coherence elastography",
        ),
    ),
    (
        ("荧光成像", "近红外荧光", "fluorescence imaging"),
        (
            "fluorescence imaging",
            "NIR-II fluorescence imaging",
            "fluorescence-guided surgery",
            "fluorescence lifetime imaging",
        ),
    ),
    (
        ("正电子发射断层扫描", "positron emission tomography", "pet imaging"),
        (
            "positron emission tomography",
            "PET/CT",
            "PET/MRI",
            "molecular imaging",
        ),
    ),
    (
        ("计算机断层扫描", "computed tomography", "ct imaging"),
        (
            "computed tomography",
            "spectral CT",
            "photon-counting CT",
            "low-dose CT reconstruction",
        ),
    ),
    (
        ("计算病理", "计算病理学", "数字病理", "数字病理学", "全切片图像", "computational pathology", "digital pathology"),
        (
            "computational pathology",
            "digital pathology",
            "whole slide image",
            "histopathology",
            "pathology foundation model",
        ),
    ),
    (
        ("肿瘤微环境", "免疫微环境", "tumor microenvironment", "tme"),
        (
            "tumor microenvironment",
            "tumor immune microenvironment",
            "spatial tumor microenvironment",
            "TME",
        ),
    ),
    (
        ("空间转录组", "空间转录组学", "spatial transcriptomics"),
        (
            "spatial transcriptomics",
            "spatially resolved transcriptomics",
            "spatial multi-omics",
            "single-cell spatial transcriptomics",
        ),
    ),
    (
        ("单细胞测序", "单细胞转录组", "single-cell rna sequencing", "scrna-seq"),
        (
            "single-cell RNA sequencing",
            "scRNA-seq",
            "single-cell multi-omics",
            "single-nucleus RNA-seq",
        ),
    ),
    (
        ("医学影像", "医学图像", "medical imaging", "biomedical imaging"),
        (
            "medical imaging",
            "biomedical imaging",
            "radiomics",
            "clinical imaging",
        ),
    ),
    (
        ("医学图像分割", "图像分割", "medical image segmentation"),
        (
            "medical image segmentation",
            "3D medical segmentation",
            "universal medical segmentation",
            "nnU-Net",
        ),
    ),
    (
        ("基础模型", "视觉语言模型", "foundation model"),
        (
            "foundation model",
            "vision-language foundation model",
            "medical foundation model",
            "generalist medical AI",
        ),
    ),
    (
        ("扩散模型", "diffusion model"),
        (
            "diffusion model",
            "denoising diffusion",
            "latent diffusion model",
            "score-based generative model",
        ),
    ),
    (
        ("大语言模型", "大模型", "large language model", "llm"),
        (
            "large language model",
            "multimodal large language model",
            "vision-language model",
            "clinical LLM",
        ),
    ),
    (
        ("免疫治疗", "免疫检查点", "immunotherapy"),
        (
            "immunotherapy",
            "immune checkpoint blockade",
            "anti-PD-1",
            "cancer immunotherapy",
        ),
    ),
    (
        ("深度学习", "deep learning"),
        (
            "deep learning",
            "self-supervised learning",
            "representation learning",
            "deep neural network",
        ),
    ),
)

_GENERIC_SINGLE_WORDS = frozenset(
    {
        "imaging",
        "image",
        "model",
        "models",
        "learning",
        "method",
        "methods",
        "system",
        "systems",
        "science",
        "technology",
        "medicine",
        "medical",
        "research",
        "analysis",
        "data",
        "paper",
        "study",
        "review",
        "application",
        "applications",
        "technique",
        "techniques",
        "physics",
        "biology",
        "chemistry",
        "engineering",
        "computer",
        "algorithm",
        "algorithms",
        "network",
        "networks",
        "processing",
        "detection",
        "classification",
        "prediction",
        "segmentation",
    }
)

_PAPER_TITLE_PREFIXES = (
    "recent ",
    "a review",
    "review of ",
    "advances in ",
    "progress in ",
    "novel ",
    "towards ",
    "toward ",
    "study of ",
    "studies on ",
    "analysis of ",
    "using ",
    "based on ",
    "application of ",
    "applications of ",
    "development of ",
    "evaluation of ",
    "comparison of ",
    "effect of ",
    "effects of ",
    "role of ",
)

_BAD_WIKIDATA_DESC = (
    "wikimedia disambiguation",
    "disambiguation page",
    "scientific article",
    "journal article",
    "scholarly article",
    "film",
    "album",
    "song",
    "television",
    "video game",
    "family name",
    "given name",
    "municipality",
    "village in",
    "railway station",
)

_ONLINE_CANDIDATE_CACHE: dict[tuple[str, str], tuple[list[CandidateTerm], list[str]]] = {}


def is_clean_candidate(term: str) -> bool:
    """Return True if term is a concise, scholarly English search phrase (not a paper title or noise)."""
    clean = clean_whitespace(term).strip(" .,;:\"'()[]{}")
    if not clean or has_chinese(clean):
        return False
    if len(clean) < 2 or len(clean) > 54:
        return False
    # Reject numeric-only or symbol-heavy junk
    if not re.search(r"[A-Za-z]{2,}", clean):
        return False
    if any(ch in clean for ch in (":", ";", "?", "!", "\n", "\t", "http")):
        return False

    words = clean.split()
    if len(words) > 6:
        return False

    low = clean.lower()
    if any(low.startswith(prefix) for prefix in _PAPER_TITLE_PREFIXES):
        return False
    if len(words) == 1 and low in _GENERIC_SINGLE_WORDS:
        return False
    # Avoid overly vague 2-char abbreviations unless all-caps acronym
    if len(clean) == 2 and not clean.isupper():
        return False
    return True


def _norm_candidate_key(term: str) -> str:
    """Case-insensitive & simple singular/plural normalization key for dedup."""
    low = clean_whitespace(term).lower().strip(" .,;")
    if len(low) > 4 and low.endswith("s") and not low.endswith(("ss", "us", "is", "cs")):
        return low[:-1]
    return low


def _dedup_candidates(items: list[CandidateTerm], *, max_items: int = 12) -> list[CandidateTerm]:
    seen: set[str] = set()
    out: list[CandidateTerm] = []
    for item in items:
        clean = clean_whitespace(item.term).strip(" .,;")
        if not is_clean_candidate(clean):
            continue
        key = _norm_candidate_key(clean)
        if key in seen:
            continue
        seen.add(key)
        out.append(CandidateTerm(term=clean, source=item.source, note=item.note))
        if len(out) >= max_items:
            break
    return out


def get_offline_candidates(
    raw_query: str,
    query_en: str = "",
    *,
    max_items: int = 10,
) -> list[CandidateTerm]:
    """Return instant offline academic English candidate terms from curated synonyms + current query."""
    candidates: list[CandidateTerm] = []
    raw_terms = split_query_terms(raw_query)
    en_terms = split_query_terms(query_en)

    # 1. Include existing terms in query_en first so checked items stay visible & toggleable
    for term in en_terms:
        if is_clean_candidate(term):
            candidates.append(CandidateTerm(term=term, source="已选"))

    # 2. Resolve offline glossary translations
    resolved, _ = try_expand_search_queries_offline(raw_query)
    for term in resolved:
        if is_clean_candidate(term):
            candidates.append(CandidateTerm(term=term, source="词库"))

    # 3. Match curated academic synonym groups (exact or substring match on Chinese/English seeds)
    seeds = [t.strip().lower() for t in (raw_terms + en_terms + resolved) if t.strip()]
    for triggers, synonyms in _CURATED_GROUPS:
        matched = False
        for seed in seeds:
            for trig in triggers:
                tl = trig.lower()
                if seed == tl or (len(tl) >= 3 and (tl in seed or (len(seed) >= 3 and seed in tl))):
                    matched = True
                    break
            if matched:
                break
        if matched:
            for syn in synonyms:
                candidates.append(CandidateTerm(term=syn, source="词库"))

    return _dedup_candidates(candidates, max_items=max_items)


def _fetch_wikidata_candidates(
    client: FallbackHttpClient,
    term: str,
    *,
    limit: int = 4,
) -> list[CandidateTerm]:
    """Query Wikidata search + entity labels/aliases for authoritative English terminology."""
    lang = "zh" if has_chinese(term) else "en"
    resp = client.get(
        WIKIDATA_API_URL,
        params={
            "action": "wbsearchentities",
            "search": term,
            "language": lang,
            "uselang": "en",
            "type": "item",
            "limit": str(limit),
            "format": "json",
        },
        headers={"User-Agent": _USER_AGENT, "Accept": "application/json"},
    )
    resp.raise_for_status()
    hits = resp.json().get("search") or []

    entity_ids: list[str] = []
    for h in hits:
        desc = (h.get("description") or "").lower()
        if any(bad in desc for bad in _BAD_WIKIDATA_DESC):
            continue
        eid = h.get("id")
        if eid and eid not in entity_ids:
            entity_ids.append(eid)
        if len(entity_ids) >= 2:
            break

    if not entity_ids:
        return []

    ent_resp = client.get(
        WIKIDATA_API_URL,
        params={
            "action": "wbgetentities",
            "ids": "|".join(entity_ids),
            "props": "labels|aliases|descriptions",
            "languages": "en",
            "format": "json",
        },
        headers={"User-Agent": _USER_AGENT, "Accept": "application/json"},
    )
    ent_resp.raise_for_status()
    entities = ent_resp.json().get("entities") or {}

    out: list[CandidateTerm] = []
    for eid in entity_ids:
        ent = entities.get(eid) or {}
        desc = clean_whitespace(((ent.get("descriptions") or {}).get("en") or {}).get("value") or "")
        if any(bad in desc.lower() for bad in _BAD_WIKIDATA_DESC):
            continue
        label = clean_whitespace(((ent.get("labels") or {}).get("en") or {}).get("value") or "")
        if is_clean_candidate(label):
            out.append(CandidateTerm(term=label, source="Wikidata", note=desc))
        for alias_obj in (ent.get("aliases") or {}).get("en") or []:
            val = clean_whitespace(alias_obj.get("value") or "")
            if is_clean_candidate(val):
                out.append(CandidateTerm(term=val, source="Wikidata", note=desc))
    return out


def _fetch_openalex_candidates(
    client: FallbackHttpClient,
    en_seed: str,
) -> list[CandidateTerm]:
    """Query OpenAlex Keywords (primary) and Topic keywords (fallback) for scholarly English terms."""
    out: list[CandidateTerm] = []
    seed_tokens = {w.lower() for w in re.findall(r"[A-Za-z0-9]+", en_seed) if len(w) >= 3}

    # 1. OpenAlex /keywords — ultra-clean scholarly keyword synonyms & variants
    kw_queries = [en_seed]
    seed_words = en_seed.split()
    if len(seed_words) >= 3:
        kw_queries.append(" ".join(seed_words[-2:]))

    for kw_q in kw_queries:
        if len(out) >= 5:
            break
        try:
            resp = client.get(
                OPENALEX_KEYWORDS_URL,
                params={"search": kw_q, "per-page": "8"},
                headers={"User-Agent": _USER_AGENT, "Accept": "application/json"},
            )
            resp.raise_for_status()
            for item in resp.json().get("results") or []:
                kw = clean_whitespace(item.get("display_name") or "")
                if is_clean_candidate(kw):
                    works = int(item.get("works_count") or 0)
                    note = f"OpenAlex 学术关键词（约 {works:,} 篇论文）" if works > 0 else "OpenAlex 学术关键词"
                    out.append(CandidateTerm(term=kw, source="OpenAlex", note=note))
        except Exception:  # noqa: BLE001
            continue

    # 2. Supplement from OpenAlex /topics curated keyword arrays when /keywords returned few hits
    if len(out) < 4:
        try:
            resp = client.get(
                OPENALEX_TOPICS_URL,
                params={"search": en_seed, "per-page": "4"},
                headers={"User-Agent": _USER_AGENT, "Accept": "application/json"},
            )
            resp.raise_for_status()
            for topic in resp.json().get("results") or []:
                field_name = clean_whitespace((topic.get("subfield") or {}).get("display_name") or "")
                for kw in topic.get("keywords") or []:
                    kw_clean = clean_whitespace(str(kw))
                    if not is_clean_candidate(kw_clean):
                        continue
                    kw_tokens = {w.lower() for w in re.findall(r"[A-Za-z0-9]+", kw_clean) if len(w) >= 3}
                    if not seed_tokens or (seed_tokens & kw_tokens):
                        out.append(CandidateTerm(term=kw_clean, source="OpenAlex", note=field_name))
        except Exception:  # noqa: BLE001
            pass

    return out


def fetch_online_candidates(
    raw_query: str,
    query_en: str = "",
    *,
    timeout: float = 6.0,
    max_items: int = 12,
    use_cache: bool = True,
) -> tuple[list[CandidateTerm], list[str]]:
    """Fetch enriched English candidate terms from offline glossary + Wikidata + OpenAlex."""
    cache_key = (clean_whitespace(raw_query).lower(), clean_whitespace(query_en).lower())
    if use_cache and cache_key in _ONLINE_CANDIDATE_CACHE:
        cached_terms, cached_srcs = _ONLINE_CANDIDATE_CACHE[cache_key]
        return list(cached_terms), list(cached_srcs)

    offline = get_offline_candidates(raw_query, query_en, max_items=max_items)
    combined: list[CandidateTerm] = list(offline)

    raw_terms = split_query_terms(raw_query)[:3]
    en_seeds = [t for t in split_query_terms(query_en) if is_clean_candidate(t)]
    # Reuse offline resolved English terms as OpenAlex seeds before spending time on MT
    for c in offline:
        if c.term.lower() not in {s.lower() for s in en_seeds}:
            en_seeds.append(c.term)
            if len(en_seeds) >= 2:
                break

    need_trans = [t for t in raw_terms if has_chinese(t)]
    if need_trans and not en_seeds:
        try:
            trans_map = translate_queries_to_en(need_trans, timeout=min(5.0, timeout))
            for src in need_trans:
                dst = clean_whitespace(trans_map.get(src, ""))
                if is_clean_candidate(dst):
                    en_seeds.append(dst)
                    combined.append(CandidateTerm(term=dst, source="翻译"))
        except Exception:  # noqa: BLE001
            pass

    if not en_seeds:
        en_seeds = [t for t in raw_terms if is_clean_candidate(t)]

    def _run_wd() -> list[CandidateTerm]:
        hits: list[CandidateTerm] = []
        with FallbackHttpClient(timeout=timeout) as wd_client:
            for term in (raw_terms or en_seeds[:2])[:2]:
                try:
                    hits.extend(_fetch_wikidata_candidates(wd_client, term))
                except Exception:  # noqa: BLE001
                    continue
        return hits

    def _run_oa(seeds: list[str]) -> list[CandidateTerm]:
        hits: list[CandidateTerm] = []
        with FallbackHttpClient(timeout=timeout) as oa_client:
            for seed in seeds[:2]:
                hits.extend(_fetch_openalex_candidates(oa_client, seed))
        return hits

    with ThreadPoolExecutor(max_workers=2) as pool:
        wd_fut = pool.submit(_run_wd)
        oa_fut = pool.submit(_run_oa, en_seeds) if en_seeds else None
        wd_hits = wd_fut.result()
        oa_hits = oa_fut.result() if oa_fut is not None else []

    if wd_hits:
        combined.extend(wd_hits)
        # If we had no English seeds earlier (e.g. MT failed), run OpenAlex with Wikidata's top English label
        if not en_seeds:
            extra_seeds = [h.term for h in wd_hits[:2] if is_clean_candidate(h.term)]
            if extra_seeds:
                oa_hits.extend(_run_oa(extra_seeds))
    if oa_hits:
        combined.extend(oa_hits)

    deduped = _dedup_candidates(combined, max_items=max_items)
    sources_used = list(dict.fromkeys(c.source for c in deduped if c.source != "已选"))
    if use_cache:
        _ONLINE_CANDIDATE_CACHE[cache_key] = (list(deduped), list(sources_used))
    return deduped, sources_used
