from __future__ import annotations

import json
import os
import sqlite3
import sys
import threading
from pathlib import Path

from .models import (
    AppSettings,
    Paper,
    TopicSubscription,
    clean_whitespace,
    default_topics,
    normalize_title,
)

DB_FILENAME = "paper_pulse.db"
DATA_DIR_CONFIG_NAME = "data_dir.json"
DEFAULT_PORTABLE_SUBDIR = "user_data"


def get_app_dir() -> Path:
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent.parent


def data_dir_config_path() -> Path:
    return get_app_dir() / DATA_DIR_CONFIG_NAME


def legacy_localappdata_db_path() -> Path:
    base = os.environ.get("LOCALAPPDATA")
    if base:
        return Path(base) / "PaperPulse" / DB_FILENAME
    return Path.home() / ".paper_pulse" / DB_FILENAME


def load_custom_data_dir() -> Path | None:
    cfg = data_dir_config_path()
    if not cfg.exists():
        return None
    try:
        payload = json.loads(cfg.read_text(encoding="utf-8"))
        raw = str(payload.get("data_dir", "")).strip()
        if not raw:
            return None
        path = Path(raw).expanduser()
        if not path.is_absolute():
            path = (get_app_dir() / path).resolve()
        return path
    except (OSError, json.JSONDecodeError, TypeError, ValueError):
        return None


def save_custom_data_dir(directory: str | Path) -> Path:
    resolved = Path(directory).expanduser().resolve()
    resolved.mkdir(parents=True, exist_ok=True)
    cfg = data_dir_config_path()
    portable_default = (get_app_dir() / DEFAULT_PORTABLE_SUBDIR).resolve()
    if resolved == portable_default:
        cfg.unlink(missing_ok=True)
    else:
        cfg.write_text(
            json.dumps({"data_dir": str(resolved)}, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
    return resolved


def _backup_sqlite_file(src_db: Path, dst_db: Path) -> None:
    dst_db.parent.mkdir(parents=True, exist_ok=True)
    tmp_db = dst_db.with_name(dst_db.name + ".migrating")
    tmp_db.unlink(missing_ok=True)
    src_conn = sqlite3.connect(str(src_db), timeout=5.0)
    dst_conn = sqlite3.connect(str(tmp_db), timeout=5.0)
    try:
        src_conn.backup(dst_conn)
        dst_conn.commit()
    finally:
        dst_conn.close()
        src_conn.close()
    os.replace(tmp_db, dst_db)


def _remove_sqlite_sidecars(db_file: Path) -> None:
    for candidate in (
        db_file,
        db_file.with_name(db_file.name + "-wal"),
        db_file.with_name(db_file.name + "-shm"),
    ):
        try:
            candidate.unlink(missing_ok=True)
        except OSError:
            pass


def default_data_dir() -> Path:
    env_dir = os.environ.get("PAPERPULSE_DATA_DIR", "").strip()
    if env_dir:
        path = Path(env_dir).expanduser().resolve()
        path.mkdir(parents=True, exist_ok=True)
        return path

    custom = load_custom_data_dir()
    if custom is not None:
        try:
            custom.mkdir(parents=True, exist_ok=True)
            return custom
        except OSError:
            pass

    portable = get_app_dir() / DEFAULT_PORTABLE_SUBDIR
    try:
        portable.mkdir(parents=True, exist_ok=True)
        return portable
    except OSError:
        fallback = legacy_localappdata_db_path().parent
        fallback.mkdir(parents=True, exist_ok=True)
        return fallback


def default_db_path() -> Path:
    target_db = default_data_dir() / DB_FILENAME
    if not os.environ.get("PAPERPULSE_DATA_DIR", "").strip() and not target_db.exists():
        legacy_db = legacy_localappdata_db_path()
        try:
            if legacy_db.exists() and legacy_db.resolve() != target_db.resolve():
                _backup_sqlite_file(legacy_db, target_db)
        except (OSError, sqlite3.Error):
            pass
    return target_db


class PaperStorage:
    def __init__(self, db_path: str | Path | None = None) -> None:
        self.db_path = Path(db_path) if db_path is not None else default_db_path()
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._conn = sqlite3.connect(str(self.db_path), check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._init_schema()

    def close(self) -> None:
        with self._lock:
            self._conn.close()

    def migrate_to_dir(
        self,
        new_dir: str | Path,
        *,
        load_existing: bool = False,
        persist_config: bool = True,
    ) -> tuple[bool, str]:
        try:
            target_dir = Path(new_dir).expanduser().resolve()
        except OSError as exc:
            return False, f"目标路径无效：{exc}"

        current_dir = self.db_path.parent.resolve()
        if target_dir == current_dir:
            return False, "新目录与当前缓存目录相同，无需迁移。"

        try:
            target_dir.mkdir(parents=True, exist_ok=True)
        except OSError as exc:
            return False, f"无法创建或访问目标目录：{exc}"

        target_db = target_dir / DB_FILENAME
        old_db = self.db_path

        with self._lock:
            if load_existing and target_db.exists():
                try:
                    probe = sqlite3.connect(str(target_db), timeout=5.0)
                    try:
                        probe.execute("SELECT name FROM sqlite_master LIMIT 1").fetchall()
                    finally:
                        probe.close()
                except sqlite3.Error as exc:
                    return False, f"目标目录中的数据库文件已损坏或无法读取：{exc}"

                try:
                    self._conn.close()
                    new_conn = sqlite3.connect(str(target_db), check_same_thread=False)
                    new_conn.row_factory = sqlite3.Row
                    self._conn = new_conn
                    self.db_path = target_db
                    self._init_schema()
                except (OSError, sqlite3.Error) as exc:
                    self._conn = sqlite3.connect(str(old_db), check_same_thread=False)
                    self._conn.row_factory = sqlite3.Row
                    self.db_path = old_db
                    return False, f"切换已有缓存失败：{exc}"

                warn_note = ""
                if persist_config:
                    try:
                        save_custom_data_dir(target_dir)
                    except OSError as exc:
                        warn_note = f"（注意：写入目录配置失败：{exc}）"
                return True, f"已切换到目录并加载已有缓存：{target_dir}{warn_note}"

            tmp_db = target_db.with_name(target_db.name + ".migrating")
            try:
                tmp_db.unlink(missing_ok=True)
                dst_conn = sqlite3.connect(str(tmp_db), timeout=5.0)
                try:
                    self._conn.backup(dst_conn)
                    dst_conn.commit()
                finally:
                    dst_conn.close()

                self._conn.close()
                os.replace(tmp_db, target_db)
                new_conn = sqlite3.connect(str(target_db), check_same_thread=False)
                new_conn.row_factory = sqlite3.Row
                self._conn = new_conn
                self.db_path = target_db
                self._init_schema()
            except (OSError, sqlite3.Error) as exc:
                tmp_db.unlink(missing_ok=True)
                self._conn = sqlite3.connect(str(old_db), check_same_thread=False)
                self._conn.row_factory = sqlite3.Row
                self.db_path = old_db
                return False, f"迁移缓存数据库失败：{exc}"

            warn_note = ""
            if persist_config:
                try:
                    save_custom_data_dir(target_dir)
                except OSError as exc:
                    warn_note = f"（注意：写入目录配置失败：{exc}）"

            _remove_sqlite_sidecars(old_db)
            return True, f"缓存已成功迁移到：{target_dir}{warn_note}"

    def _init_schema(self) -> None:
        with self._lock, self._conn:
            self._conn.executescript(
                """
                PRAGMA journal_mode=WAL;
                CREATE TABLE IF NOT EXISTS papers (
                    paper_id TEXT PRIMARY KEY,
                    norm_title TEXT NOT NULL,
                    title TEXT NOT NULL,
                    title_zh TEXT NOT NULL DEFAULT '',
                    authors_json TEXT NOT NULL,
                    abstract TEXT NOT NULL,
                    abstract_zh TEXT NOT NULL DEFAULT '',
                    published_date TEXT NOT NULL,
                    source TEXT NOT NULL,
                    sources_json TEXT NOT NULL,
                    url TEXT NOT NULL,
                    pdf_url TEXT NOT NULL,
                    doi TEXT NOT NULL,
                    arxiv_id TEXT NOT NULL,
                    pmid TEXT NOT NULL,
                    venue TEXT NOT NULL,
                    issn TEXT NOT NULL DEFAULT '',
                    impact_factor TEXT NOT NULL DEFAULT '',
                    jcr_quartile TEXT NOT NULL DEFAULT '',
                    xr_rank TEXT NOT NULL DEFAULT '',
                    xr_category TEXT NOT NULL DEFAULT '',
                    citation_count INTEGER NOT NULL DEFAULT 0,
                    categories_json TEXT NOT NULL,
                    topic_ids_json TEXT NOT NULL,
                    fetched_at TEXT NOT NULL,
                    is_read INTEGER NOT NULL DEFAULT 0,
                    is_starred INTEGER NOT NULL DEFAULT 0,
                    is_new INTEGER NOT NULL DEFAULT 0,
                    ai_summary TEXT NOT NULL DEFAULT ''
                );
                CREATE INDEX IF NOT EXISTS idx_papers_pub_date ON papers(published_date DESC);
                CREATE INDEX IF NOT EXISTS idx_papers_norm_title ON papers(norm_title);

                CREATE TABLE IF NOT EXISTS topics (
                    topic_id TEXT PRIMARY KEY,
                    position INTEGER NOT NULL DEFAULT 0,
                    name TEXT NOT NULL,
                    query TEXT NOT NULL,
                    query_en TEXT NOT NULL DEFAULT '',
                    exclude_terms TEXT NOT NULL DEFAULT '',
                    sources_json TEXT NOT NULL,
                    max_results INTEGER NOT NULL DEFAULT 12,
                    enabled INTEGER NOT NULL DEFAULT 1,
                    color TEXT NOT NULL DEFAULT '#5B8CFF',
                    issns_json TEXT NOT NULL DEFAULT '[]',
                    rss_urls_json TEXT NOT NULL DEFAULT '[]'
                );

                CREATE TABLE IF NOT EXISTS kv_store (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL
                );
                """
            )
            # Auto-migrate older databases transparently
            existing_cols = {
                r["name"] for r in self._conn.execute("PRAGMA table_info(papers)").fetchall()
            }
            for col_name, col_def in (
                ("title_zh", "TEXT NOT NULL DEFAULT ''"),
                ("abstract_zh", "TEXT NOT NULL DEFAULT ''"),
                ("issn", "TEXT NOT NULL DEFAULT ''"),
                ("impact_factor", "TEXT NOT NULL DEFAULT ''"),
                ("jcr_quartile", "TEXT NOT NULL DEFAULT ''"),
                ("xr_rank", "TEXT NOT NULL DEFAULT ''"),
                ("xr_category", "TEXT NOT NULL DEFAULT ''"),
            ):
                if col_name not in existing_cols:
                    self._conn.execute(f"ALTER TABLE papers ADD COLUMN {col_name} {col_def}")

            topic_cols = {
                r["name"] for r in self._conn.execute("PRAGMA table_info(topics)").fetchall()
            }
            for col_name, col_def in (
                ("query_en", "TEXT NOT NULL DEFAULT ''"),
                ("exclude_terms", "TEXT NOT NULL DEFAULT ''"),
                ("issns_json", "TEXT NOT NULL DEFAULT '[]'"),
                ("rss_urls_json", "TEXT NOT NULL DEFAULT '[]'"),
            ):
                if col_name not in topic_cols:
                    self._conn.execute(f"ALTER TABLE topics ADD COLUMN {col_name} {col_def}")

            # Seed default topics on first run (only if kv_store has no topics_initialized flag)
            row = self._conn.execute(
                "SELECT value FROM kv_store WHERE key = 'topics_initialized'"
            ).fetchone()
            if row is None:
                self.save_topics(default_topics())
                self._conn.execute(
                    "INSERT OR REPLACE INTO kv_store (key, value) VALUES ('topics_initialized', '1')"
                )

    @staticmethod
    def _row_to_paper(row: sqlite3.Row) -> Paper:
        return Paper(
            paper_id=row["paper_id"],
            title=row["title"],
            title_zh=row["title_zh"] or "",
            authors=json.loads(row["authors_json"] or "[]"),
            abstract=row["abstract"] or "",
            abstract_zh=row["abstract_zh"] or "",
            published_date=row["published_date"] or "",
            source=row["source"] or "arxiv",
            sources=json.loads(row["sources_json"] or "[]"),
            url=row["url"] or "",
            pdf_url=row["pdf_url"] or "",
            doi=row["doi"] or "",
            arxiv_id=row["arxiv_id"] or "",
            pmid=row["pmid"] or "",
            venue=row["venue"] or "",
            issn=row["issn"] or "",
            impact_factor=row["impact_factor"] or "",
            jcr_quartile=row["jcr_quartile"] or "",
            xr_rank=row["xr_rank"] or "",
            xr_category=row["xr_category"] or "",
            citation_count=int(row["citation_count"] or 0),
            categories=json.loads(row["categories_json"] or "[]"),
            topic_ids=json.loads(row["topic_ids_json"] or "[]"),
            fetched_at=row["fetched_at"] or "",
            is_read=bool(row["is_read"]),
            is_starred=bool(row["is_starred"]),
            is_new=bool(row["is_new"]),
            ai_summary=row["ai_summary"] or "",
        )

    def get_paper(self, paper_id: str) -> Paper | None:
        with self._lock:
            row = self._conn.execute(
                "SELECT * FROM papers WHERE paper_id = ?", (paper_id,)
            ).fetchone()
            return self._row_to_paper(row) if row else None

    def upsert_papers(self, papers: list[Paper], *, reset_new_flags: bool = True) -> tuple[int, int]:
        """Insert or merge papers. Returns (new_paper_count, total_processed)."""
        new_count = 0
        with self._lock, self._conn:
            if reset_new_flags:
                self._conn.execute("UPDATE papers SET is_new = 0 WHERE is_new = 1")

            for incoming in papers:
                norm_t = normalize_title(incoming.title)
                existing_row = self._conn.execute(
                    "SELECT * FROM papers WHERE paper_id = ?", (incoming.paper_id,)
                ).fetchone()
                if existing_row is None and norm_t:
                    existing_row = self._conn.execute(
                        "SELECT * FROM papers WHERE norm_title = ? LIMIT 1", (norm_t,)
                    ).fetchone()

                if existing_row is not None:
                    merged = self._row_to_paper(existing_row)
                    merged.merge_from(incoming)
                    self._conn.execute(
                        """
                        UPDATE papers SET
                            norm_title = ?,
                            title = ?,
                            title_zh = ?,
                            authors_json = ?,
                            abstract = ?,
                            abstract_zh = ?,
                            published_date = ?,
                            sources_json = ?,
                            url = ?,
                            pdf_url = ?,
                            doi = ?,
                            arxiv_id = ?,
                            pmid = ?,
                            venue = ?,
                            issn = ?,
                            impact_factor = ?,
                            jcr_quartile = ?,
                            xr_rank = ?,
                            xr_category = ?,
                            citation_count = ?,
                            categories_json = ?,
                            topic_ids_json = ?,
                            fetched_at = ?
                        WHERE paper_id = ?
                        """,
                        (
                            normalize_title(merged.title),
                            merged.title,
                            merged.title_zh,
                            json.dumps(merged.authors, ensure_ascii=False),
                            merged.abstract,
                            merged.abstract_zh,
                            merged.published_date,
                            json.dumps(merged.sources, ensure_ascii=False),
                            merged.url,
                            merged.pdf_url,
                            merged.doi,
                            merged.arxiv_id,
                            merged.pmid,
                            merged.venue,
                            merged.issn,
                            merged.impact_factor,
                            merged.jcr_quartile,
                            merged.xr_rank,
                            merged.xr_category,
                            merged.citation_count,
                            json.dumps(merged.categories, ensure_ascii=False),
                            json.dumps(merged.topic_ids, ensure_ascii=False),
                            incoming.fetched_at,
                            merged.paper_id,
                        ),
                    )
                else:
                    new_count += 1
                    self._conn.execute(
                        """
                        INSERT INTO papers (
                            paper_id, norm_title, title, title_zh, authors_json, abstract, abstract_zh,
                            published_date, source, sources_json, url, pdf_url,
                            doi, arxiv_id, pmid, venue, issn, impact_factor,
                            jcr_quartile, xr_rank, xr_category, citation_count,
                            categories_json, topic_ids_json, fetched_at,
                            is_read, is_starred, is_new, ai_summary
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        (
                            incoming.paper_id,
                            norm_t,
                            incoming.title,
                            incoming.title_zh,
                            json.dumps(incoming.authors, ensure_ascii=False),
                            incoming.abstract,
                            incoming.abstract_zh,
                            incoming.published_date,
                            incoming.source,
                            json.dumps(incoming.sources, ensure_ascii=False),
                            incoming.url,
                            incoming.pdf_url,
                            incoming.doi,
                            incoming.arxiv_id,
                            incoming.pmid,
                            incoming.venue,
                            incoming.issn,
                            incoming.impact_factor,
                            incoming.jcr_quartile,
                            incoming.xr_rank,
                            incoming.xr_category,
                            incoming.citation_count,
                            json.dumps(incoming.categories, ensure_ascii=False),
                            json.dumps(incoming.topic_ids, ensure_ascii=False),
                            incoming.fetched_at,
                            int(incoming.is_read),
                            int(incoming.is_starred),
                            1,
                            incoming.ai_summary,
                        ),
                    )
        return new_count, len(papers)

    def list_papers(
        self,
        *,
        topic_id: str | None = None,
        source: str | None = None,
        sources: list[str] | set[str] | tuple[str, ...] | None = None,
        starred_only: bool = False,
        unread_only: bool = False,
        top_journal_only: bool = False,
        search_text: str = "",
        sort_by: str = "date",
        limit: int = 250,
    ) -> list[Paper]:
        clauses: list[str] = []
        params: list[object] = []

        if starred_only:
            clauses.append("is_starred = 1")
        if unread_only:
            clauses.append("is_read = 0")
        if top_journal_only:
            clauses.append("(UPPER(jcr_quartile) = 'Q1' OR xr_rank = '1区')")
        selected_sources = [s for s in (sources or []) if s and s != "all"]
        if selected_sources:
            or_parts = ["sources_json LIKE ?" for _ in selected_sources]
            clauses.append(f"({' OR '.join(or_parts)})")
            params.extend(f'%"{s}"%' for s in selected_sources)
        elif source and source != "all":
            clauses.append("sources_json LIKE ?")
            params.append(f'%"{source}"%')
        if topic_id and topic_id not in ("all", "starred"):
            clauses.append("topic_ids_json LIKE ?")
            params.append(f'%"{topic_id}"%')
        if search_text.strip():
            like = f"%{search_text.strip()}%"
            clauses.append(
                "(title LIKE ? OR title_zh LIKE ? OR abstract LIKE ? OR abstract_zh LIKE ? OR authors_json LIKE ? OR venue LIKE ? OR doi LIKE ?)"
            )
            params.extend([like, like, like, like, like, like, like])

        where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        if sort_by == "citations":
            order_sql = "ORDER BY citation_count DESC, published_date DESC, fetched_at DESC"
        elif sort_by == "impact_factor":
            order_sql = (
                "ORDER BY CASE WHEN impact_factor != '' THEN 0 ELSE 1 END ASC, "
                "CAST(impact_factor AS REAL) DESC, published_date DESC, fetched_at DESC"
            )
        else:
            order_sql = "ORDER BY published_date DESC, is_new DESC, fetched_at DESC"

        sql = f"SELECT * FROM papers {where_sql} {order_sql} LIMIT ?"
        params.append(max(1, int(limit)))

        with self._lock:
            rows = self._conn.execute(sql, params).fetchall()
            return [self._row_to_paper(r) for r in rows]

    def set_read(self, paper_id: str, is_read: bool) -> None:
        with self._lock, self._conn:
            self._conn.execute(
                "UPDATE papers SET is_read = ?, is_new = CASE WHEN ? = 1 THEN 0 ELSE is_new END WHERE paper_id = ?",
                (int(is_read), int(is_read), paper_id),
            )

    def set_starred(self, paper_id: str, is_starred: bool) -> None:
        with self._lock, self._conn:
            self._conn.execute(
                "UPDATE papers SET is_starred = ? WHERE paper_id = ?",
                (int(is_starred), paper_id),
            )

    def mark_all_read(self, topic_id: str | None = None) -> None:
        with self._lock, self._conn:
            if topic_id and topic_id not in ("all", "starred"):
                self._conn.execute(
                    "UPDATE papers SET is_read = 1, is_new = 0 WHERE topic_ids_json LIKE ?",
                    (f'%"{topic_id}"%',),
                )
            else:
                self._conn.execute("UPDATE papers SET is_read = 1, is_new = 0")

    def save_ai_summary(self, paper_id: str, summary: str) -> None:
        with self._lock, self._conn:
            self._conn.execute(
                "UPDATE papers SET ai_summary = ? WHERE paper_id = ?",
                (summary, paper_id),
            )

    def save_abstract_zh(self, paper_id: str, abstract_zh: str) -> None:
        with self._lock, self._conn:
            self._conn.execute(
                "UPDATE papers SET abstract_zh = ? WHERE paper_id = ?",
                (clean_whitespace(abstract_zh), paper_id),
            )

    def update_enrichment(
        self,
        paper_id: str,
        *,
        title_zh: str | None = None,
        impact_factor: str | None = None,
        jcr_quartile: str | None = None,
        xr_rank: str | None = None,
        xr_category: str | None = None,
    ) -> None:
        sets: list[str] = []
        vals: list[object] = []
        for col, val in (
            ("title_zh", title_zh),
            ("impact_factor", impact_factor),
            ("jcr_quartile", jcr_quartile),
            ("xr_rank", xr_rank),
            ("xr_category", xr_category),
        ):
            if val is not None:
                sets.append(f"{col} = ?")
                vals.append(val)
        if not sets:
            return
        vals.append(paper_id)
        with self._lock, self._conn:
            self._conn.execute(f"UPDATE papers SET {', '.join(sets)} WHERE paper_id = ?", vals)

    def list_papers_needing_enrichment(self, limit: int = 120) -> list[Paper]:
        with self._lock:
            rows = self._conn.execute(
                """
                SELECT * FROM papers
                WHERE title_zh = '' OR (venue != '' AND impact_factor = '' AND jcr_quartile = '' AND xr_rank = '')
                ORDER BY published_date DESC
                LIMIT ?
                """,
                (max(1, int(limit)),),
            ).fetchall()
            return [self._row_to_paper(r) for r in rows]

    def count_unread(self) -> int:
        with self._lock:
            row = self._conn.execute("SELECT COUNT(*) AS c FROM papers WHERE is_read = 0").fetchone()
            return int(row["c"]) if row else 0

    def count_total(self) -> int:
        with self._lock:
            row = self._conn.execute("SELECT COUNT(*) AS c FROM papers").fetchone()
            return int(row["c"]) if row else 0

    def clear_unstarred_papers(self) -> int:
        with self._lock, self._conn:
            cur = self._conn.execute("DELETE FROM papers WHERE is_starred = 0")
            return cur.rowcount

    def purge_topic_unstarred_papers(self, topic_ids: list[str]) -> int:
        """Detach modified topic_ids from unstarred cached papers and drop orphans."""
        if not topic_ids:
            return 0
        target_set = set(topic_ids)
        removed = 0
        with self._lock, self._conn:
            rows = self._conn.execute(
                "SELECT paper_id, topic_ids_json FROM papers WHERE is_starred = 0"
            ).fetchall()
            for r in rows:
                tids = json.loads(r["topic_ids_json"] or "[]")
                if not any(t in target_set for t in tids):
                    continue
                remaining = [t for t in tids if t not in target_set]
                if not remaining:
                    self._conn.execute("DELETE FROM papers WHERE paper_id = ?", (r["paper_id"],))
                    removed += 1
                else:
                    self._conn.execute(
                        "UPDATE papers SET topic_ids_json = ? WHERE paper_id = ?",
                        (json.dumps(remaining, ensure_ascii=False), r["paper_id"]),
                    )
        return removed

    def load_topics(self) -> list[TopicSubscription]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT * FROM topics ORDER BY position ASC, name ASC"
            ).fetchall()
            return [
                TopicSubscription(
                    topic_id=r["topic_id"],
                    name=r["name"],
                    query=r["query"],
                    query_en=r["query_en"] or "",
                    exclude_terms=r["exclude_terms"] or "",
                    sources=json.loads(r["sources_json"] or "[]"),
                    max_results=int(r["max_results"]),
                    enabled=bool(r["enabled"]),
                    color=r["color"] or "#5B8CFF",
                    issns=json.loads(r["issns_json"] or "[]"),
                    rss_urls=json.loads(r["rss_urls_json"] or "[]"),
                )
                for r in rows
            ]

    def save_topics(self, topics: list[TopicSubscription]) -> None:
        with self._lock, self._conn:
            self._conn.execute("DELETE FROM topics")
            for idx, topic in enumerate(topics):
                self._conn.execute(
                    """
                    INSERT INTO topics (
                        topic_id, position, name, query, query_en, exclude_terms, sources_json,
                        max_results, enabled, color, issns_json, rss_urls_json
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        topic.topic_id,
                        idx,
                        topic.name,
                        topic.query,
                        topic.query_en,
                        topic.exclude_terms,
                        json.dumps(topic.sources, ensure_ascii=False),
                        topic.max_results,
                        int(topic.enabled),
                        topic.color,
                        json.dumps(topic.issns, ensure_ascii=False),
                        json.dumps(topic.rss_urls, ensure_ascii=False),
                    ),
                )

    def load_settings(self) -> AppSettings:
        with self._lock:
            row = self._conn.execute("SELECT value FROM kv_store WHERE key = 'settings'").fetchone()
            if row is None:
                return AppSettings()
            try:
                return AppSettings.from_dict(json.loads(row["value"]))
            except Exception:  # noqa: BLE001
                return AppSettings()

    def save_settings(self, settings: AppSettings) -> None:
        payload = json.dumps(settings.to_dict(), ensure_ascii=False)
        with self._lock, self._conn:
            self._conn.execute(
                "INSERT OR REPLACE INTO kv_store (key, value) VALUES ('settings', ?)",
                (payload,),
            )

    def get_meta(self, key: str, default: str = "") -> str:
        with self._lock:
            row = self._conn.execute("SELECT value FROM kv_store WHERE key = ?", (key,)).fetchone()
            return str(row["value"]) if row else default

    def set_meta(self, key: str, value: str) -> None:
        with self._lock, self._conn:
            self._conn.execute(
                "INSERT OR REPLACE INTO kv_store (key, value) VALUES (?, ?)",
                (key, value),
            )
