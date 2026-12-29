from __future__ import annotations

import re

import httpx

from .models import Paper, clean_whitespace

GOOGLE_GTX_URL = "https://translate.googleapis.com/translate_a/single"
MYMEMORY_URL = "https://api.mymemory.translated.net/get"
_CJK_RE = re.compile(r"[\u4e00-\u9fff]")
_ZH_TO_EN_CACHE: dict[str, str] = {}

# Standard domain terminology where literal MT often drifts from PubMed/arXiv terms
_ACADEMIC_ZH_EN: dict[str, str] = {
    "三级淋巴结构": "tertiary lymphoid structures",
    "多重免疫组织化学": "multiplex immunohistochemistry",
    "多重免疫组化": "multiplex immunohistochemistry",
    "多重免疫荧光": "multiplex immunofluorescence",
    "空间转录组": "spatial transcriptomics",
    "空间转录组学": "spatial transcriptomics",
    "单细胞测序": "single-cell RNA sequencing",
    "肿瘤微环境": "tumor microenvironment",
    "数字病理": "digital pathology",
    "数字病理学": "digital pathology",
    "计算病理": "computational pathology",
    "计算病理学": "computational pathology",
    "全切片图像": "whole slide image",
    "光声成像": "photoacoustic imaging",
    "超声成像": "ultrasound imaging",
    "医学影像": "medical imaging",
    "医学图像分割": "medical image segmentation",
    "深度学习": "deep learning",
    "大模型": "large language model",
    "大语言模型": "large language model",
    "基础模型": "foundation model",
    "扩散模型": "diffusion model",
    "免疫治疗": "immunotherapy",
    "免疫检查点": "immune checkpoint",
}


def has_chinese(text: str) -> bool:
    return bool(_CJK_RE.search(text or ""))


def split_query_terms(raw_query: str) -> list[str]:
    """Split a multi-topic query on 、 ， , ； ; or newline (ignoring delimiters inside quotes)."""
    text = (raw_query or "").strip()
    if not text:
        return []
    terms: list[str] = []
    buf: list[str] = []
    in_quotes = False
    for ch in text:
        if ch == '"':
            in_quotes = not in_quotes
            buf.append(ch)
        elif not in_quotes and ch in ("、", "，", ",", "；", ";", "\n", "|"):
            item = clean_whitespace("".join(buf))
            if item and item not in terms:
                terms.append(item)
            buf = []
        else:
            buf.append(ch)
    tail = clean_whitespace("".join(buf))
    if tail and tail not in terms:
        terms.append(tail)
    return terms


def extract_zh_title_from_summary(summary_md: str) -> str:
    """Pull the Chinese title line out of a cached AI summary markdown block if present."""
    if not summary_md:
        return ""
    m = re.search(r"###\s*中文标题\s*\n+([^\n#]+)", summary_md)
    if not m:
        return ""
    return clean_whitespace(m.group(1).strip(" -*`\"'《》"))


def _google_translate_text(
    client: httpx.Client,
    text: str,
    *,
    sl: str = "en",
    tl: str = "zh-CN",
) -> str:
    resp = client.get(
        GOOGLE_GTX_URL,
        params={
            "client": "gtx",
            "sl": sl,
            "tl": tl,
            "dt": "t",
            "q": text,
        },
    )
    resp.raise_for_status()
    data = resp.json()
    segments = data[0] if isinstance(data, list) and data else []
    parts = [seg[0] for seg in segments if isinstance(seg, list) and seg and seg[0]]
    return "".join(parts)


def _mymemory_translate_single(
    client: httpx.Client,
    text: str,
    *,
    langpair: str = "en|zh-CN",
) -> str:
    resp = client.get(
        MYMEMORY_URL,
        params={"q": text[:480], "langpair": langpair},
    )
    resp.raise_for_status()
    data = resp.json()
    translated = clean_whitespace((data.get("responseData") or {}).get("translatedText") or "")
    if translated and "MYMEMORY WARNING" not in translated.upper():
        return translated
    return ""


def _lookup_token_offline(token: str) -> str | None:
    clean = clean_whitespace(token)
    if not clean:
        return ""
    if not has_chinese(clean):
        return clean
    if clean in _ACADEMIC_ZH_EN:
        return _ACADEMIC_ZH_EN[clean]
    if clean in _ZH_TO_EN_CACHE:
        return _ZH_TO_EN_CACHE[clean]
    return None


def _split_and_tokens(term: str) -> list[str]:
    """Split a Chinese AND-compound term on whitespace so glossary terms stay intact."""
    clean = clean_whitespace(term)
    if has_chinese(clean) and " " in clean:
        return [tok for tok in clean.split(" ") if tok]
    return [clean] if clean else []


def try_expand_search_queries_offline(raw_query: str) -> tuple[list[str], bool]:
    """Resolve terms purely from glossary/cache. Returns (terms, all_resolved)."""
    terms = split_query_terms(raw_query)
    if not terms:
        return [], True

    out: list[str] = []
    all_resolved = True
    for term in terms:
        parts: list[str] = []
        for tok in _split_and_tokens(term):
            hit = _lookup_token_offline(tok)
            if hit is None:
                all_resolved = False
                parts.append(tok)
            elif hit:
                parts.append(hit)
        joined = clean_whitespace(" ".join(parts))
        if joined and joined not in out:
            out.append(joined)
    return out, all_resolved


def translate_queries_to_en(terms: list[str], *, timeout: float = 10.0) -> dict[str, str]:
    """Translate Chinese academic query terms to English with glossary + in-memory caching."""
    result: dict[str, str] = {}
    need_tokens: list[str] = []
    term_tokens: dict[str, list[str]] = {}

    for raw in terms:
        clean = clean_whitespace(raw)
        if not clean:
            continue
        toks = _split_and_tokens(clean)
        term_tokens[clean] = toks
        for tok in toks:
            if _lookup_token_offline(tok) is None and tok not in need_tokens:
                need_tokens.append(tok)

    if need_tokens:
        with httpx.Client(timeout=timeout, follow_redirects=True) as client:
            joined = "\n".join(need_tokens)
            batch_ok = False
            try:
                raw_out = _google_translate_text(client, joined, sl="zh-CN", tl="en")
                lines = [
                    clean_whitespace(l).strip(" .。;,")
                    for l in raw_out.splitlines()
                    if clean_whitespace(l)
                ]
                if len(lines) == len(need_tokens):
                    for src, dst in zip(need_tokens, lines):
                        _ZH_TO_EN_CACHE[src] = dst or src
                    batch_ok = True
            except Exception:  # noqa: BLE001
                batch_ok = False

            if not batch_ok:
                for src in need_tokens:
                    dst = ""
                    try:
                        dst = clean_whitespace(
                            _google_translate_text(client, src, sl="zh-CN", tl="en")
                        ).strip(" .。;,")
                    except Exception:  # noqa: BLE001
                        dst = ""
                    if not dst:
                        try:
                            dst = _mymemory_translate_single(
                                client, src, langpair="zh-CN|en"
                            ).strip(" .。;,")
                        except Exception:  # noqa: BLE001
                            dst = ""
                    _ZH_TO_EN_CACHE[src] = dst or src

    for clean, toks in term_tokens.items():
        parts = [_lookup_token_offline(tok) or tok for tok in toks]
        result[clean] = clean_whitespace(" ".join(parts))

    return result


def expand_search_queries(raw_query: str) -> list[str]:
    """Split OR-delimited terms and translate any Chinese terms into English queries."""
    terms = split_query_terms(raw_query)
    if not terms:
        return []
    mapping = translate_queries_to_en(terms)
    out: list[str] = []
    for t in terms:
        en = clean_whitespace(mapping.get(t, t))
        if en and en not in out:
            out.append(en)
    return out


def translate_titles_to_zh(titles: list[str], *, timeout: float = 12.0) -> dict[str, str]:
    """Batch-translate English titles to Chinese using free Google GTX with MyMemory fallback."""
    pending: list[str] = []
    seen: set[str] = set()
    for raw in titles:
        clean = clean_whitespace(raw)
        if not clean or has_chinese(clean) or clean in seen:
            continue
        seen.add(clean)
        pending.append(clean)

    if not pending:
        return {}

    results: dict[str, str] = {}
    # Pack multiple titles per request (~1400 chars/batch) for sub-second batching.
    batches: list[list[str]] = []
    cur_batch: list[str] = []
    cur_len = 0
    for t in pending:
        if cur_batch and (cur_len + len(t) + 1 > 1400 or len(cur_batch) >= 12):
            batches.append(cur_batch)
            cur_batch = []
            cur_len = 0
        cur_batch.append(t)
        cur_len += len(t) + 1
    if cur_batch:
        batches.append(cur_batch)

    with httpx.Client(timeout=timeout, follow_redirects=True) as client:
        for batch in batches:
            joined = "\n".join(batch)
            translated_lines: list[str] = []
            try:
                raw_out = _google_translate_text(client, joined)
                translated_lines = [clean_whitespace(line) for line in raw_out.splitlines() if clean_whitespace(line)]
            except Exception:  # noqa: BLE001
                translated_lines = []

            if len(translated_lines) == len(batch):
                for src, dst in zip(batch, translated_lines):
                    if dst:
                        results[src] = dst
                continue

            # Line count mismatch or batch error -> fallback individually
            for src in batch:
                dst = ""
                try:
                    dst = clean_whitespace(_google_translate_text(client, src))
                except Exception:  # noqa: BLE001
                    dst = ""
                if not dst:
                    try:
                        dst = _mymemory_translate_single(client, src)
                    except Exception:  # noqa: BLE001
                        dst = ""
                if dst:
                    results[src] = dst

    return results


def enrich_papers_titles_zh(papers: list[Paper]) -> int:
    """Populate paper.title_zh in-place for papers missing Chinese titles. Returns updated count."""
    need = [p for p in papers if not p.title_zh and p.title and not has_chinese(p.title)]
    if not need:
        return 0
    mapping = translate_titles_to_zh([p.title for p in need])
    updated = 0
    for p in need:
        zh = mapping.get(clean_whitespace(p.title), "")
        if zh:
            p.title_zh = zh
            updated += 1
    return updated
