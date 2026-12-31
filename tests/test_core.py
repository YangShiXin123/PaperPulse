from __future__ import annotations

from pathlib import Path

from paper_pulse.ai_service import build_summary_messages
from paper_pulse.bibtex import paper_to_bibtex, papers_to_bibtex
from paper_pulse.fetchers.aggregator import deduplicate_papers
from paper_pulse.fetchers.arxiv import build_arxiv_query, parse_arxiv_feed
from paper_pulse.fetchers.openalex import parse_openalex_response, reconstruct_abstract
from paper_pulse.fetchers.pubmed import parse_pubmed_xml
from paper_pulse.models import (
    AISettings,
    AppSettings,
    Paper,
    SOURCE_ARXIV,
    SOURCE_OPENALEX,
    SOURCE_PUBMED,
    make_paper_id,
)
from paper_pulse.storage import PaperStorage

SAMPLE_ARXIV_XML = """<?xml version="1.0" encoding="UTF-8"?>
<feed xmlns="http://www.w3.org/2005/Atom" xmlns:arxiv="http://arxiv.org/schemas/atom">
  <entry>
    <id>http://arxiv.org/abs/2612.01234v2</id>
    <published>2026-12-18T14:20:00Z</published>
    <title>Foundation Models for Photoacoustic   Imaging</title>
    <summary>We propose a unified model for photoacoustic and ultrasound reconstruction.</summary>
    <author><name>Alice Zhang</name></author>
    <author><name>Bob Li</name></author>
    <arxiv:doi>10.1000/pa.2026.01</arxiv:doi>
    <arxiv:primary_category term="cs.CV"/>
    <link href="http://arxiv.org/pdf/2612.01234v2" title="pdf" type="application/pdf"/>
  </entry>
</feed>
"""

SAMPLE_PUBMED_XML = """<?xml version="1.0" encoding="UTF-8"?>
<PubmedArticleSet>
  <PubmedArticle>
    <MedlineCitation>
      <PMID>39991234</PMID>
      <Article>
        <Journal>
          <ISSN IssnType="Electronic">1558-254X</ISSN>
          <JournalIssue>
            <PubDate><Year>2026</Year><Month>Dec</Month><Day>15</Day></PubDate>
          </JournalIssue>
          <Title>IEEE transactions on medical imaging</Title>
          <ISOAbbreviation>IEEE Trans Med Imaging</ISOAbbreviation>
        </Journal>
        <ArticleTitle>Deep <i>In Vivo</i> Ultrasound Synthesis.</ArticleTitle>
        <Abstract>
          <AbstractText Label="BACKGROUND">Ultrasound imaging is widely used.</AbstractText>
          <AbstractText Label="METHODS">A diffusion framework is trained.</AbstractText>
        </Abstract>
        <AuthorList>
          <Author><LastName>Wang</LastName><ForeName>Wei</ForeName></Author>
          <Author><LastName>Chen</LastName><ForeName>Lin</ForeName></Author>
        </AuthorList>
      </Article>
    </MedlineCitation>
    <PubmedData>
      <ArticleIdList>
        <ArticleId IdType="doi">10.1109/TMI.2026.99999</ArticleId>
        <ArticleId IdType="pmc">PMC11998877</ArticleId>
      </ArticleIdList>
    </PubmedData>
  </PubmedArticle>
</PubmedArticleSet>
"""


def test_arxiv_query_and_parser() -> None:
    assert (
        build_arxiv_query("photoacoustic imaging")
        == '(ti:"photoacoustic imaging" OR abs:"photoacoustic imaging")'
    )
    assert (
        build_arxiv_query("photoacoustic imaging", exact_phrase=False)
        == "(ti:photoacoustic OR abs:photoacoustic) AND (ti:imaging OR abs:imaging)"
    )
    assert build_arxiv_query('cat:cs.CV AND ti:"diffusion"') == 'cat:cs.CV AND ti:"diffusion"'

    papers = parse_arxiv_feed(SAMPLE_ARXIV_XML, topic_id="t1")
    assert len(papers) == 1
    p = papers[0]
    assert p.arxiv_id == "2612.01234"
    assert p.doi == "10.1000/pa.2026.01"
    assert p.published_date == "2026-12-18"
    assert p.pdf_url == "https://arxiv.org/pdf/2612.01234v2"
    assert p.topic_ids == ["t1"]


def test_openalex_abstract_and_parser() -> None:
    inv = {"Photoacoustic": [0], "imaging": [1], "enables": [2], "high": [3], "contrast.": [4]}
    assert reconstruct_abstract(inv) == "Photoacoustic imaging enables high contrast."

    payload = {
        "results": [
            {
                "id": "https://openalex.org/W123",
                "doi": "https://doi.org/10.1000/pa.2026.01",
                "display_name": "Foundation Models for Photoacoustic Imaging",
                "publication_date": "2026-12-19",
                "cited_by_count": 42,
                "authorships": [{"author": {"display_name": "Alice Zhang"}}],
                "primary_location": {
                    "landing_page_url": "https://example.org/paper",
                    "source": {
                        "display_name": "Medical Image Analysis",
                        "issn_l": "1361-8415",
                        "issn": ["1361-8415", "1361-8423"],
                    },
                },
                "best_oa_location": {"pdf_url": "https://example.org/paper.pdf"},
                "abstract_inverted_index": inv,
            }
        ]
    }
    papers = parse_openalex_response(payload, topic_id="t2")
    assert len(papers) == 1
    p = papers[0]
    assert p.source == SOURCE_OPENALEX
    assert p.citation_count == 42
    assert p.venue == "Medical Image Analysis"
    assert "1361-8415" in p.issn
    assert p.pdf_url == "https://example.org/paper.pdf"


def test_pubmed_xml_parser() -> None:
    papers = parse_pubmed_xml(SAMPLE_PUBMED_XML, topic_id="t_med")
    assert len(papers) == 1
    p = papers[0]
    assert p.source == SOURCE_PUBMED
    assert p.pmid == "39991234"
    assert p.title == "Deep In Vivo Ultrasound Synthesis"
    assert "BACKGROUND: Ultrasound imaging is widely used." in p.abstract
    assert "METHODS: A diffusion framework is trained." in p.abstract
    assert p.published_date == "2026-12-15"
    assert "1558-254X" in p.issn
    assert p.pdf_url == "https://pmc.ncbi.nlm.nih.gov/articles/PMC11998877/"


def test_deduplication_merges_cross_source_records() -> None:
    p1 = parse_arxiv_feed(SAMPLE_ARXIV_XML, topic_id="t1")[0]
    p2 = Paper(
        paper_id=make_paper_id(doi="10.1000/pa.2026.01"),
        title="Foundation Models for Photoacoustic Imaging",
        authors=["Alice Zhang", "Bob Li", "Carol Wu"],
        published_date="2026-12-19",
        source=SOURCE_OPENALEX,
        venue="Medical Image Analysis",
        citation_count=27,
        topic_ids=["t2"],
    )
    merged = deduplicate_papers([p1, p2])
    assert len(merged) == 1
    m = merged[0]
    assert set(m.sources) == {SOURCE_ARXIV, SOURCE_OPENALEX}
    assert set(m.topic_ids) == {"t1", "t2"}
    assert m.citation_count == 27
    assert m.venue == "Medical Image Analysis"
    assert m.pdf_url.startswith("https://arxiv.org/pdf/")


def test_bibtex_generation_and_dedup_keys() -> None:
    p1 = parse_arxiv_feed(SAMPLE_ARXIV_XML)[0]
    bib = paper_to_bibtex(p1)
    assert "@misc{zhang2026foundation," in bib
    assert "eprint" in bib
    assert "10.1000/pa.2026.01" in bib

    multi = papers_to_bibtex([p1, p1])
    assert "@misc{zhang2026foundation," in multi
    assert "@misc{zhang2026foundationa," in multi


def test_storage_persistence_and_user_state(tmp_path: Path) -> None:
    db_file = tmp_path / "test.db"
    store = PaperStorage(db_file)
    try:
        topics = store.load_topics()
        assert len(topics) >= 2

        p1 = parse_arxiv_feed(SAMPLE_ARXIV_XML, topic_id=topics[0].topic_id)[0]
        p2 = parse_pubmed_xml(SAMPLE_PUBMED_XML, topic_id=topics[1].topic_id)[0]
        new_count, total = store.upsert_papers([p1, p2])
        assert new_count == 2
        assert total == 2

        store.set_starred(p1.paper_id, True)
        store.set_read(p1.paper_id, True)
        store.save_ai_summary(p1.paper_id, "### 中文标题\n光声成像基础模型")

        # Re-upserting must preserve starred, read, and cached AI summary!
        new_count2, _ = store.upsert_papers([p1])
        assert new_count2 == 0
        reloaded = store.get_paper(p1.paper_id)
        assert reloaded is not None
        assert reloaded.is_starred is True
        assert reloaded.is_read is True
        assert "光声成像基础模型" in reloaded.ai_summary

        assert len(store.list_papers(starred_only=True)) == 1
        assert len(store.list_papers(unread_only=True)) == 1
        assert len(store.list_papers(source=SOURCE_PUBMED)) == 1

        cfg = AppSettings(theme="light", opacity=0.85, refresh_interval_minutes=30)
        store.save_settings(cfg)
        loaded_cfg = store.load_settings()
        assert loaded_cfg.theme == "light"
        assert loaded_cfg.opacity == 0.85
        assert loaded_cfg.refresh_interval_minutes == 30
    finally:
        store.close()


def test_ai_settings_and_prompt() -> None:
    ollama = AISettings(base_url="http://localhost:11434/v1", model="qwen2.5:7b", api_key="")
    assert ollama.is_configured() is True

    deepseek_empty = AISettings(base_url="https://api.deepseek.com/v1", model="deepseek-chat", api_key="")
    assert deepseek_empty.is_configured() is False

    p = parse_arxiv_feed(SAMPLE_ARXIV_XML)[0]
    msgs = build_summary_messages(p, ollama)
    assert len(msgs) == 2
    assert "Foundation Models for Photoacoustic Imaging" in msgs[1]["content"]


def test_journal_metrics_offline_lookup_and_badges() -> None:
    from paper_pulse.journal_metrics import JournalMetricsService
    from paper_pulse.translator import extract_zh_title_from_summary, has_chinese
    from paper_pulse.ui.theme import build_journal_badge_specs

    svc = JournalMetricsService()
    assert svc.count_journals() > 15000

    # Match by ISSN (IEEE Transactions on Medical Imaging)
    tmi = svc.lookup("IEEE Trans Med Imaging", "1558-254X")
    assert tmi.impact_factor != ""
    assert tmi.jcr_quartile == "Q1"
    assert tmi.xr_rank != ""

    # Match by journal name (Medical Image Analysis)
    mia = svc.lookup("Medical Image Analysis")
    assert mia.impact_factor != ""
    assert mia.jcr_quartile == "Q1"
    assert mia.xr_rank != ""

    # Pure arXiv preprint must NOT get fake journal metrics
    preprint = svc.lookup("arXiv:cs.CV")
    assert not preprint.has_any()

    p = parse_pubmed_xml(SAMPLE_PUBMED_XML)[0]
    assert svc.enrich_paper(p) is True
    specs = build_journal_badge_specs(p)
    labels = [s[0] for s in specs]
    assert any(l.startswith("IF ") for l in labels)
    assert any(l.startswith("JCR Q") for l in labels)
    assert any(l.startswith("新锐") for l in labels)

    assert has_chinese("光声成像") is True
    assert has_chinese("Photoacoustic Imaging") is False
    assert (
        extract_zh_title_from_summary("### 中文标题\n光声成像基础模型\n\n### 一句话总结")
        == "光声成像基础模型"
    )
    svc.close()


def test_storage_bilingual_search_and_enrichment(tmp_path: Path) -> None:
    store = PaperStorage(tmp_path / "bilingual.db")
    try:
        p = parse_pubmed_xml(SAMPLE_PUBMED_XML)[0]
        store.upsert_papers([p])
        store.update_enrichment(
            p.paper_id,
            title_zh="深度体内超声合成方法",
            impact_factor="9.1",
            jcr_quartile="Q1",
            xr_rank="1区",
            xr_category="工程技术",
        )
        found = store.list_papers(search_text="超声合成")
        assert len(found) == 1
        assert found[0].title_zh == "深度体内超声合成方法"
        assert found[0].impact_factor == "9.1"
        assert found[0].jcr_quartile == "Q1"
        assert found[0].xr_rank == "1区"
    finally:
        store.close()


def test_crossref_and_rss_parsers_and_topic_storage(tmp_path: Path) -> None:
    from paper_pulse.fetchers.crossref import parse_crossref_items
    from paper_pulse.fetchers.rss import parse_rss_feed
    from paper_pulse.journal_metrics import JournalMetricsService
    from paper_pulse.models import SOURCE_CROSSREF, SOURCE_RSS, TopicSubscription

    # 1. Crossref parser
    cr_items = [
        {
            "DOI": "10.1109/TMI.2026.123456",
            "title": ["<i>Fast</i> Photoacoustic Reconstruction"],
            "abstract": "<jats:p>We present a real-time solver.</jats:p>",
            "author": [{"given": "Wei", "family": "Zhang"}],
            "container-title": ["IEEE Transactions on Medical Imaging"],
            "ISSN": ["0278-0062", "1558-254X"],
            "published-online": {"date-parts": [[2026, 12, 20]]},
            "is-referenced-by-count": 11,
            "URL": "https://doi.org/10.1109/TMI.2026.123456",
            "link": [{"URL": "https://example.org/tmi.pdf", "content-type": "application/pdf"}],
        }
    ]
    cr_papers = parse_crossref_items(cr_items, topic_id="t_cr")
    assert len(cr_papers) == 1
    assert cr_papers[0].source == SOURCE_CROSSREF
    assert cr_papers[0].title == "Fast Photoacoustic Reconstruction"
    assert cr_papers[0].abstract == "We present a real-time solver."
    assert cr_papers[0].published_date == "2026-12-20"
    assert "0278-0062" in cr_papers[0].issn
    assert cr_papers[0].pdf_url == "https://example.org/tmi.pdf"

    # 2. Nature RDF / RSS 1.0 parser
    nature_rdf = """<?xml version="1.0" encoding="UTF-8"?>
    <rdf:RDF xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#"
             xmlns:prism="http://prismstandard.org/namespaces/basic/2.0/"
             xmlns:dc="http://purl.org/dc/elements/1.1/">
      <channel><title>Nature</title></channel>
      <item rdf:about="https://www.nature.com/articles/s41586-026-00001-x">
        <title>Quantum Ultrasound Sensing</title>
        <link>https://www.nature.com/articles/s41586-026-00001-x</link>
        <description>&lt;p&gt;Breakthrough sensing method.&lt;/p&gt;</description>
        <dc:creator>Jane Doe</dc:creator>
        <dc:date>2026-12-21</dc:date>
        <prism:publicationName>Nature</prism:publicationName>
        <prism:issn>0028-0836</prism:issn>
        <prism:doi>10.1038/s41586-026-00001-x</prism:doi>
      </item>
    </rdf:RDF>
    """
    rdf_papers = parse_rss_feed(nature_rdf, feed_url="https://www.nature.com/nature.rss", topic_id="t_rss")
    assert len(rdf_papers) == 1
    assert rdf_papers[0].source == SOURCE_RSS
    assert rdf_papers[0].venue == "Nature"
    assert rdf_papers[0].doi == "10.1038/s41586-026-00001-x"
    assert rdf_papers[0].issn == "0028-0836"
    assert rdf_papers[0].published_date == "2026-12-21"

    # 3. Springer RSS 2.0 + Atom 1.0 parsers
    rss2 = """<rss version="2.0"><channel><title>Latest Results</title>
      <item><title>AI Safety Map</title>
      <link>https://link.springer.com/article/10.1007/s10462-026-00001-1</link>
      <pubDate>Tue, 22 Dec 2026 08:00:00 GMT</pubDate>
      <description>Cartographic synthesis.</description></item></channel></rss>"""
    r2 = parse_rss_feed(
        rss2,
        feed_url="https://link.springer.com/search.rss?channel-name=Artificial+Intelligence+Review",
    )
    assert len(r2) == 1
    assert r2[0].venue == "Artificial Intelligence Review"
    assert r2[0].doi == "10.1007/s10462-026-00001-1"
    assert r2[0].published_date == "2026-12-22"

    atom = """<feed xmlns="http://www.w3.org/2005/Atom"><title>IEEE Transactions on Medical Imaging - Recent Articles</title>
      <entry><title>Atom Paper</title><updated>2026-12-19T00:00:00Z</updated>
      <link rel="alternate" href="https://ieeexplore.ieee.org/document/999"/>
      <link type="application/pdf" href="https://ieeexplore.ieee.org/stamp/999.pdf"/>
      <summary>Atom summary.</summary></entry></feed>"""
    a1 = parse_rss_feed(atom)
    assert len(a1) == 1
    assert a1[0].venue == "IEEE Transactions on Medical Imaging"
    assert a1[0].pdf_url.endswith("999.pdf")

    # 4. Offline journal search (full name + acronyms + ISO abbreviations) + SQLite topic persistence
    svc = JournalMetricsService()
    hits = svc.search_journals("Medical Image Analysis", limit=5)
    assert any("1361-8415" in h["issn"] for h in hits)
    for abbr, expected_issn in (
        ("TMI", "0278-0062"),
        ("IEEE TMI", "0278-0062"),
        ("IEEE Trans Med Imaging", "0278-0062"),
        ("MedIA", "1361-8415"),
        ("JBO", "1083-3668"),
        ("BOE", "2156-7085"),
        ("Nat Biomed Eng", "2157-846X"),
        ("Opt Lett", "0146-9592"),
        ("Phys Med Biol", "0031-9155"),
        ("TPAMI", "0162-8828"),
    ):
        res = svc.search_journals(abbr, limit=3)
        assert res, f"No results for {abbr}"
        top_issns = {r["issn_p"] for r in res[:2]} | {r["issn_e"] for r in res[:2]}
        assert expected_issn in top_issns, f"{abbr} -> {res[:2]}"
    svc.close()

    store = PaperStorage(tmp_path / "topics_ext.db")
    try:
        t = TopicSubscription.create(
            name="顶刊追更",
            query="",
            sources=[SOURCE_CROSSREF, SOURCE_RSS],
            issns=["0278-0062", "1361-8415"],
            rss_urls=["https://www.nature.com/nature.rss"],
        )
        assert t.has_fetch_target() is True
        store.save_topics([t])
        loaded = store.load_topics()
        assert len(loaded) == 1
        assert loaded[0].issns == ["0278-0062", "1361-8415"]
        assert loaded[0].rss_urls == ["https://www.nature.com/nature.rss"]
    finally:
        store.close()


def test_split_query_terms_and_chinese_expansion() -> None:
    from paper_pulse.translator import split_query_terms

    assert split_query_terms("深度学习、三级淋巴结构、多重免疫组织化学") == [
        "深度学习",
        "三级淋巴结构",
        "多重免疫组织化学",
    ]
    assert split_query_terms('deep learning pathology, "tertiary lymphoid, structures"; mIHC') == [
        "deep learning pathology",
        '"tertiary lymphoid, structures"',
        "mIHC",
    ]


def test_portable_data_dir_legacy_migration_and_hot_migrate(tmp_path: Path, monkeypatch) -> None:
    import paper_pulse.storage as storage_mod
    from paper_pulse.models import TopicSubscription

    app_dir = tmp_path / "app"
    app_dir.mkdir()
    legacy_db = tmp_path / "legacy_appdata" / "PaperPulse" / storage_mod.DB_FILENAME
    monkeypatch.delenv("PAPERPULSE_DATA_DIR", raising=False)
    monkeypatch.setattr(storage_mod, "get_app_dir", lambda: app_dir)
    monkeypatch.setattr(storage_mod, "legacy_localappdata_db_path", lambda: legacy_db)

    # Seed legacy C-drive DB
    old_store = PaperStorage(legacy_db)
    try:
        custom_topic = TopicSubscription.create(name="旧盘订阅", query="photoacoustic")
        old_store.save_topics([custom_topic])
        p1 = parse_arxiv_feed(SAMPLE_ARXIV_XML, topic_id=custom_topic.topic_id)[0]
        old_store.upsert_papers([p1])
        old_store.set_starred(p1.paper_id, True)
        old_store.save_settings(AppSettings(theme="light", opacity=0.82))
    finally:
        old_store.close()

    # Default portable dir sits under app_dir/user_data and auto-migrates legacy DB
    assert storage_mod.default_data_dir().resolve() == (app_dir / "user_data").resolve()
    store = PaperStorage()
    try:
        assert store.db_path.resolve() == (app_dir / "user_data" / storage_mod.DB_FILENAME).resolve()
        assert [t.name for t in store.load_topics()] == ["旧盘订阅"]
        assert store.load_settings().theme == "light"
        starred = store.list_papers(starred_only=True)
        assert len(starred) == 1

        # Same-dir migration is rejected cleanly
        same_ok, _ = store.migrate_to_dir(app_dir / "user_data")
        assert same_ok is False

        # Hot migrate to custom folder on another path
        custom_dir = tmp_path / "D_drive_cache"
        ok, _ = store.migrate_to_dir(custom_dir)
        assert ok is True
        assert store.db_path.resolve() == (custom_dir / storage_mod.DB_FILENAME).resolve()
        assert storage_mod.data_dir_config_path().exists()
        assert storage_mod.default_data_dir().resolve() == custom_dir.resolve()
        assert not (app_dir / "user_data" / storage_mod.DB_FILENAME).exists()
        assert len(store.list_papers(starred_only=True)) == 1
        store.set_read(starred[0].paper_id, True)
        assert store.get_paper(starred[0].paper_id).is_read is True

        # Migrate back to portable default removes data_dir.json
        ok_back, _ = store.migrate_to_dir(app_dir / "user_data")
        assert ok_back is True
        assert not storage_mod.data_dir_config_path().exists()
        assert storage_mod.default_data_dir().resolve() == (app_dir / "user_data").resolve()

        # Switch to a directory with an existing DB (load_existing=True)
        existing_dir = tmp_path / "existing_cache"
        other_store = PaperStorage(existing_dir / storage_mod.DB_FILENAME)
        try:
            other_store.save_settings(AppSettings(opacity=0.66))
        finally:
            other_store.close()

        ok_load, _ = store.migrate_to_dir(existing_dir, load_existing=True)
        assert ok_load is True
        assert store.load_settings().opacity == 0.66

        # Env var overrides data_dir.json
        env_dir = tmp_path / "env_cache"
        monkeypatch.setenv("PAPERPULSE_DATA_DIR", str(env_dir))
        assert storage_mod.default_data_dir().resolve() == env_dir.resolve()
    finally:
        store.close()


def test_editable_english_query_translation_storage_and_fetch(tmp_path: Path, monkeypatch) -> None:
    import paper_pulse.fetchers.aggregator as agg_mod
    from paper_pulse.models import SOURCE_OPENALEX, TopicSubscription
    from paper_pulse.translator import try_expand_search_queries_offline

    # 1. Offline glossary resolves single, mixed, and space-AND compound terms
    terms, ok = try_expand_search_queries_offline("三级淋巴结构、多重免疫组织化学")
    assert ok is True
    assert terms == ["tertiary lymphoid structures", "multiplex immunohistochemistry"]

    compound, ok2 = try_expand_search_queries_offline("三级淋巴结构 肿瘤微环境、mIHC")
    assert ok2 is True
    assert compound == ["tertiary lymphoid structures tumor microenvironment", "mIHC"]

    # 2. TopicSubscription.query_en persists across SQLite save/load
    store = PaperStorage(tmp_path / "query_en.db")
    try:
        topic = TopicSubscription.create(
            name="免疫微环境",
            query="三级淋巴结构、多重免疫组织化学",
            query_en="tertiary lymphoid structures, TLS, multiplex immunohistochemistry, mIHC",
            sources=[SOURCE_OPENALEX],
        )
        store.save_topics([topic])
        loaded = store.load_topics()
        assert len(loaded) == 1
        assert loaded[0].query == "三级淋巴结构、多重免疫组织化学"
        assert (
            loaded[0].query_en
            == "tertiary lymphoid structures, TLS, multiplex immunohistochemistry, mIHC"
        )
    finally:
        store.close()

    # 3. fetch_topics dispatches user-edited query_en instead of raw Chinese query
    dispatched: list[str] = []

    class _DummyFetcher:
        def fetch(self, query: str, **_kwargs):
            dispatched.append(query)
            return []

    monkeypatch.setitem(agg_mod.FETCHER_REGISTRY, SOURCE_OPENALEX, _DummyFetcher())
    agg_mod.fetch_topics([loaded[0]], lookback_days=90)
    assert set(dispatched) == {
        "tertiary lymphoid structures",
        "TLS",
        "multiplex immunohistochemistry",
        "mIHC",
    }


def test_updater_version_comparison_and_release_parsing() -> None:
    from paper_pulse.updater import is_newer_version, parse_release_payload, parse_version

    assert parse_version("v1.0.1") == (1, 0, 1)
    assert is_newer_version("v1.0.1", "1.0.0") is True
    assert is_newer_version("v1.0.10", "1.0.2") is True
    assert is_newer_version("v1.0.1", "1.0.1") is False
    assert is_newer_version("v0.9.9", "1.0.0") is False

    payload = {
        "tag_name": "v1.2.0",
        "name": "PaperPulse v1.2.0",
        "body": "### 新特性\n- 自动更新",
        "html_url": "https://github.com/YangShiXin123/PaperPulse/releases/tag/v1.2.0",
        "draft": False,
        "prerelease": False,
        "assets": [
            {
                "name": "PaperPulse-Manual-CN.html",
                "browser_download_url": "https://example.com/manual.html",
                "size": 1000,
            },
            {
                "name": "PaperPulse-Setup-1.2.0.exe",
                "browser_download_url": "https://example.com/PaperPulse-Setup-1.2.0.exe",
                "size": 38000000,
                "digest": "sha256:abcdef1234567890",
            },
        ],
    }
    rel = parse_release_payload(payload, current_version="1.0.1")
    assert rel is not None
    assert rel.version == "1.2.0"
    assert rel.installer_name == "PaperPulse-Setup-1.2.0.exe"
    assert rel.sha256 == "abcdef1234567890"

    assert parse_release_payload(payload, current_version="1.2.0") is None
    assert parse_release_payload({**payload, "draft": True}, current_version="1.0.0") is None
    assert parse_release_payload({**payload, "prerelease": True}, current_version="1.0.0") is None


def test_translator_never_caches_or_echoes_failed_chinese(monkeypatch) -> None:
    import paper_pulse.translator as tr_mod

    # 1. Built-in glossary resolves 磁粒子成像 immediately
    terms, ok = tr_mod.try_expand_search_queries_offline("磁粒子成像")
    assert ok is True
    assert terms == ["magnetic particle imaging"]

    # 2. Failed network translation must NOT poison _ZH_TO_EN_CACHE or echo Chinese
    tr_mod.clear_query_translation_cache("超罕见离线失败测试词")
    monkeypatch.setattr(tr_mod, "_google_translate_text", lambda *a, **kw: (_ for _ in ()).throw(RuntimeError("net err")))
    monkeypatch.setattr(tr_mod, "_mymemory_translate_single", lambda *a, **kw: (_ for _ in ()).throw(RuntimeError("net err")))

    en_str, strict_ok = tr_mod.translate_query_to_en_strict("超罕见离线失败测试词")
    assert strict_ok is False
    assert en_str == ""
    assert "超罕见离线失败测试词" not in tr_mod._ZH_TO_EN_CACHE


def test_relevance_filter_removes_mpi_false_positives() -> None:
    from paper_pulse.fetchers.aggregator import filter_relevant_papers
    from paper_pulse.fetchers.pubmed import build_pubmed_term

    assert build_pubmed_term("magnetic particle imaging") == '"magnetic particle imaging"[tiab]'
    assert (
        build_pubmed_term("magnetic particle imaging", exact_phrase=False)
        == "magnetic[tiab] AND particle[tiab] AND imaging[tiab]"
    )

    good1 = Paper(
        paper_id="doi:10.1/good1",
        title="Fast System Matrix Calibration for Magnetic Particle Imaging",
        abstract="Magnetic particle imaging (MPI) enables tracer-based vascular visualization.",
    )
    good2 = Paper(
        paper_id="doi:10.1/good2",
        title="Superparamagnetic Iron Oxide Tracers in 3D Magnetic Particle Imaging",
        abstract="We evaluate iron oxide nanoparticles for high-resolution MPI.",
    )
    bad_fluid = Paper(
        paper_id="doi:10.1/bad1",
        title="Electromagnetically generated shear instability in a narrow channel",
        abstract="Particle image velocimetry measures electromagnetically driven fluid particles.",
    )
    bad_clay = Paper(
        paper_id="doi:10.1/bad2",
        title="Beyond chemical activation in low-kaolinite calcined clay: particle morphology",
        abstract="SEM imaging reveals clay particle dispersion.",
    )
    bad_mri = Paper(
        paper_id="doi:10.1/bad3",
        title="A Hybrid AAOA-BCR Algorithm for Multilevel Thresholding of Brain MR Images",
        abstract="Segmentation of brain magnetic resonance images.",
    )
    bad_statmech = Paper(
        paper_id="doi:10.1/bad4",
        title="Odd diffusion in two-dimensional random landscapes",
        abstract="Statistical mechanics of diffusing tracer particles.",
    )

    filtered = filter_relevant_papers(
        [bad_fluid, good1, bad_clay, bad_mri, good2, bad_statmech],
        "magnetic particle imaging",
    )
    assert [p.paper_id for p in filtered] == ["doi:10.1/good1", "doi:10.1/good2"]


def test_fallback_http_client_if_sort_top_journal_exclude_and_abstract_zh(
    tmp_path: Path, monkeypatch
) -> None:
    import httpx
    import paper_pulse.fetchers.base as base_mod
    from paper_pulse.fetchers.aggregator import filter_excluded_papers
    from paper_pulse.models import TopicSubscription

    # 1. FallbackHttpClient seamlessly switches to direct when proxy times out
    monkeypatch.setattr(base_mod, "_has_system_proxy", lambda: True)
    calls: list[bool] = []

    class _FakeResp:
        status_code = 200

    class _FakeClient:
        def __init__(self, trust_env: bool) -> None:
            self.trust_env = trust_env

        def get(self, url: str, **_kw):
            calls.append(self.trust_env)
            if self.trust_env:
                raise httpx.ConnectTimeout("proxy timeout")
            return _FakeResp()

        def close(self) -> None:
            pass

    fc = base_mod.FallbackHttpClient(timeout=10.0)
    monkeypatch.setattr(fc, "_get_client", lambda *, trust_env: _FakeClient(trust_env))
    resp = fc.get("https://example.org")
    assert resp.status_code == 200
    assert calls == [True, False]
    # Second request sticks to direct without wasting time on dead proxy
    fc.get("https://example.org/2")
    assert calls == [True, False, False]

    # 2. Numeric IF sorting, Top-Journal filter, exclude_terms & abstract_zh persistence
    store = PaperStorage(tmp_path / "v110.db")
    try:
        t = TopicSubscription.create(
            name="MPI",
            query="磁粒子成像",
            exclude_terms="parallel, message passing, encryption",
        )
        store.save_topics([t])
        assert store.load_topics()[0].exclude_terms == "parallel, message passing, encryption"

        p_high = Paper(
            paper_id="doi:10.1/if26",
            title="Nature BME Paper",
            abstract="Magnetic particle imaging advances.",
            published_date="2026-12-01",
            impact_factor="26.6",
            jcr_quartile="Q1",
            xr_rank="1区",
        )
        p_mid = Paper(
            paper_id="doi:10.1/if9",
            title="TMI Paper",
            published_date="2026-12-20",
            impact_factor="9.8",
            jcr_quartile="Q1",
            xr_rank="1区",
        )
        p_low = Paper(
            paper_id="doi:10.1/if3",
            title="Q2 Journal Paper",
            published_date="2026-12-25",
            impact_factor="3.2",
            jcr_quartile="Q2",
            xr_rank="3区",
        )
        p_pre = Paper(
            paper_id="arxiv:2612.99999",
            title="Preprint Paper",
            published_date="2026-12-28",
        )
        store.upsert_papers([p_low, p_pre, p_mid, p_high])

        by_if = store.list_papers(sort_by="impact_factor")
        assert [p.paper_id for p in by_if] == [
            "doi:10.1/if26",
            "doi:10.1/if9",
            "doi:10.1/if3",
            "arxiv:2612.99999",
        ]

        top_only = store.list_papers(top_journal_only=True, sort_by="impact_factor")
        assert [p.paper_id for p in top_only] == ["doi:10.1/if26", "doi:10.1/if9"]

        store.save_abstract_zh("doi:10.1/if26", "磁粒子成像最新进展。")
        # Re-upsert preserves cached abstract_zh
        store.upsert_papers([p_high])
        reloaded = store.get_paper("doi:10.1/if26")
        assert reloaded is not None and reloaded.abstract_zh == "磁粒子成像最新进展。"
        assert len(store.list_papers(search_text="最新进展")) == 1

        # Multi-source filter returns union of selected sources
        p_pub = Paper(paper_id="pmid:99", title="PubMed Only", source=SOURCE_PUBMED)
        p_oa = Paper(paper_id="doi:10.1/oa", title="OpenAlex Only", source=SOURCE_OPENALEX)
        store.upsert_papers([p_pub, p_oa])
        multi = store.list_papers(sources={SOURCE_PUBMED, SOURCE_OPENALEX})
        assert {p.paper_id for p in multi} == {"pmid:99", "doi:10.1/oa"}
    finally:
        store.close()

    # 3. Exclusion filter strips out homonym noise
    good_mpi = Paper(paper_id="doi:1/1", title="Magnetic Particle Imaging of Lymph Nodes")
    bad_mpi = Paper(
        paper_id="doi:1/2",
        title="Scaling MPI Communication on GPU Clusters",
        abstract="Message Passing Interface optimization for parallel HPC workloads.",
    )
    bad_tls = Paper(
        paper_id="doi:1/3",
        title="Fast TLS 1.3 Handshake Protocol",
        abstract="Low-latency encryption for web servers.",
    )
    kept = filter_excluded_papers([good_mpi, bad_mpi, bad_tls], ["parallel", "message passing", "encryption"])
    assert [p.paper_id for p in kept] == ["doi:1/1"]


def test_five_curated_themes_and_adaptive_badges() -> None:
    from paper_pulse.models import Paper, SOURCE_OPENALEX
    from paper_pulse.ui.theme import (
        THEME_SPECS,
        build_journal_badge_specs,
        build_stylesheet,
        get_source_badge_style,
        get_theme_spec,
        is_dark_theme,
    )

    keys = [spec["key"] for spec in THEME_SPECS]
    assert keys == ["light", "paper", "cream", "sage", "dark"]
    assert is_dark_theme("dark") is True
    for light_key in ("light", "paper", "cream", "sage"):
        assert is_dark_theme(light_key) is False
    # Unknown theme falls back cleanly to dark
    assert get_theme_spec("unknown_theme")["key"] == "dark"

    for key in keys:
        qss = build_stylesheet(key)
        assert "QFrame#WidgetShell" in qss
        assert "QFrame#ThemeCard" in qss
        assert "QSlider::groove:horizontal" in qss

    # Light vs dark adaptive contrast for badges
    fg_dark, _ = get_source_badge_style(SOURCE_OPENALEX, "dark")
    fg_light, _ = get_source_badge_style(SOURCE_OPENALEX, "light")
    assert fg_dark != fg_light

    sample = Paper(
        paper_id="doi:10.1/theme",
        title="Theme Badge Test",
        impact_factor="18.4",
        jcr_quartile="Q1",
        xr_rank="1区",
    )
    dark_specs = build_journal_badge_specs(sample, theme="dark")
    paper_specs = build_journal_badge_specs(sample, theme="paper")
    assert len(dark_specs) == 3 and len(paper_specs) == 3
    assert dark_specs[0][1] != paper_specs[0][1]  # IF foreground adapts to light/dark


def test_english_candidate_engine_and_noise_filter(monkeypatch) -> None:
    from paper_pulse import candidates as cand_mod

    # Noise filter rejects paper-title garbage, Chinese text, and generic single words
    assert cand_mod.is_clean_candidate("magnetic particle tomography") is True
    assert cand_mod.is_clean_candidate("MPI reconstruction") is True
    assert cand_mod.is_clean_candidate("mIHC") is True
    assert cand_mod.is_clean_candidate("Recent Development of Magnetic Particle Imaging Tracers") is False
    assert cand_mod.is_clean_candidate("A Review of Deep Learning Methods") is False
    assert cand_mod.is_clean_candidate("磁粒子成像") is False
    assert cand_mod.is_clean_candidate("imaging") is False

    # Offline curated synonyms for MPI & TLS
    mpi_cands = cand_mod.get_offline_candidates("磁粒子成像")
    mpi_terms = [c.term for c in mpi_cands]
    assert "magnetic particle imaging" in mpi_terms
    assert "magnetic particle tomography" in mpi_terms
    assert "MPI reconstruction" in mpi_terms

    # Online lookup merges Wikidata + OpenAlex cleanly with singular/plural dedup
    class _FakeResp:
        def __init__(self, payload: dict) -> None:
            self._payload = payload

        def raise_for_status(self) -> None:
            return None

        def json(self) -> dict:
            return self._payload

    class _FakeClient:
        def __init__(self, *args, **kwargs) -> None:
            pass

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def get(self, url: str, params=None, headers=None):
            params = params or {}
            if "wikidata.org" in url and params.get("action") == "wbsearchentities":
                return _FakeResp(
                    {
                        "search": [
                            {"id": "Q999", "description": "Wikimedia disambiguation page"},
                            {"id": "Q123", "description": "biomedical imaging modality"},
                        ]
                    }
                )
            if "wikidata.org" in url and params.get("action") == "wbgetentities":
                return _FakeResp(
                    {
                        "entities": {
                            "Q123": {
                                "labels": {"en": {"value": "magnetic particle imaging"}},
                                "aliases": {
                                    "en": [
                                        {"value": "MPI tomography"},
                                        {"value": "Recent Development of Magnetic Particle Imaging Tracers"},
                                    ]
                                },
                                "descriptions": {"en": {"value": "biomedical imaging modality"}},
                            }
                        }
                    }
                )
            if "openalex.org/keywords" in url:
                return _FakeResp(
                    {
                        "results": [
                            {"display_name": "magnetic particle imaging", "works_count": 500},
                            {"display_name": "magnetic particle imagings", "works_count": 10},
                            {"display_name": "superparamagnetic nanoparticles", "works_count": 820},
                        ]
                    }
                )
            return _FakeResp({"results": []})

    monkeypatch.setattr(cand_mod, "FallbackHttpClient", _FakeClient)
    items, srcs = cand_mod.fetch_online_candidates("磁粒子成像", use_cache=False)
    terms = [c.term for c in items]
    assert "MPI tomography" in terms
    assert "superparamagnetic nanoparticles" in terms
    assert "Recent Development of Magnetic Particle Imaging Tracers" not in terms
    assert "magnetic particle imagings" not in terms  # singular/plural dedup
    assert "Wikidata" in srcs and "OpenAlex" in srcs


