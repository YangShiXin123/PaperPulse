from __future__ import annotations

import httpx

from .models import AISettings, Paper

DEFAULT_SYSTEM_PROMPT = (
    "你是一位严谨、高效的学术科研助手。请基于给定的论文标题和英文摘要，"
    "用简洁清晰的中文输出结构化速读笔记，避免空话和编造摘要中未提及的数据。"
)


def build_summary_messages(paper: Paper, settings: AISettings) -> list[dict[str, str]]:
    system_prompt = settings.custom_prompt.strip() or DEFAULT_SYSTEM_PROMPT
    abstract_text = paper.abstract.strip() or "(该文献未提供摘要，请仅基于标题与元数据给出简短中文翻译与方向解读)"
    user_content = (
        f"标题: {paper.title}\n"
        f"作者: {paper.short_authors(6)}\n"
        f"发表日期: {paper.published_date or '未知'}\n"
        f"来源/期刊: {paper.venue or paper.source}\n\n"
        f"英文摘要:\n{abstract_text}\n\n"
        "请严格按以下 Markdown 结构输出：\n"
        "### 中文标题\n"
        "...\n\n"
        "### 一句话总结 (TL;DR)\n"
        "...\n\n"
        "### 核心要点\n"
        "- **研究问题**：...\n"
        "- **核心方法**：...\n"
        "- **主要结果/意义**：...\n\n"
        "### 摘要中文翻译\n"
        "..."
    )
    return [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": user_content},
    ]


def _chat_endpoint(base_url: str) -> str:
    url = base_url.strip().rstrip("/")
    if url.endswith("/chat/completions"):
        return url
    return f"{url}/chat/completions"


def summarize_paper(paper: Paper, settings: AISettings, timeout: float = 45.0) -> str:
    if not settings.is_configured():
        raise ValueError("尚未配置 AI API，请先点击右上角「设置 → AI 摘要」填写 Base URL、模型和 API Key。")

    endpoint = _chat_endpoint(settings.base_url)
    headers = {
        "Content-Type": "application/json",
    }
    api_key = settings.api_key.strip() or "ollama"
    headers["Authorization"] = f"Bearer {api_key}"

    payload = {
        "model": settings.model.strip(),
        "messages": build_summary_messages(paper, settings),
        "temperature": settings.temperature,
    }

    with httpx.Client(timeout=timeout, follow_redirects=True) as client:
        resp = client.post(endpoint, headers=headers, json=payload)
        if resp.status_code >= 400:
            detail = resp.text[:300]
            raise RuntimeError(f"AI 接口返回错误 ({resp.status_code}): {detail}")
        data = resp.json()

    choices = data.get("choices") or []
    if not choices:
        raise RuntimeError("AI 接口未返回有效内容 (choices 为空)。")
    content = (choices[0].get("message") or {}).get("content", "").strip()
    if not content:
        raise RuntimeError("AI 接口返回内容为空。")
    return content


def test_ai_connection(settings: AISettings, timeout: float = 20.0) -> str:
    if not settings.is_configured():
        raise ValueError("请先填写 Base URL、模型名称和 API Key（本地 Ollama 可不填 Key）。")

    endpoint = _chat_endpoint(settings.base_url)
    api_key = settings.api_key.strip() or "ollama"
    headers = {
        "Content-Type": "application/json",
        "Authorization": f"Bearer {api_key}",
    }
    payload = {
        "model": settings.model.strip(),
        "messages": [{"role": "user", "content": "请回复：连接成功"}],
        "max_tokens": 24,
        "temperature": 0.0,
    }

    with httpx.Client(timeout=timeout, follow_redirects=True) as client:
        resp = client.post(endpoint, headers=headers, json=payload)
        if resp.status_code >= 400:
            raise RuntimeError(f"HTTP {resp.status_code}: {resp.text[:240]}")
        data = resp.json()

    choices = data.get("choices") or []
    reply = ((choices[0].get("message") or {}).get("content", "") if choices else "").strip()
    return reply or "OK"
