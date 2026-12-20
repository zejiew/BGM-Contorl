from __future__ import annotations

import contextlib
import sqlite3
from datetime import datetime
from pathlib import Path
from typing import Iterable, Iterator

from app.config import DB_PATH, DEFAULT_CATEGORIES, DEFAULT_TAGS, ensure_directories
from app.models import MediaItem, Tag


class DatabaseManager:
    def __init__(self, db_path: Path | None = None) -> None:
        ensure_directories()
        self.db_path = db_path or DB_PATH
        self._init_schema()
        self._seed_defaults()

    @contextlib.contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        conn = sqlite3.connect(str(self.db_path))
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON;")
        try:
            with conn:
                yield conn
        finally:
            conn.close()

    def _init_schema(self) -> None:
        with self._connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS categories (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name TEXT UNIQUE NOT NULL,
                    sort_order INTEGER DEFAULT 0
                );

                CREATE TABLE IF NOT EXISTS tags (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name TEXT UNIQUE NOT NULL,
                    bg_color TEXT NOT NULL DEFAULT '#FCE4EC',
                    text_color TEXT NOT NULL DEFAULT '#C2185B'
                );

                CREATE TABLE IF NOT EXISTS media_items (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    title TEXT NOT NULL,
                    file_path TEXT UNIQUE NOT NULL,
                    media_type TEXT NOT NULL CHECK(media_type IN ('audio', 'video')),
                    category TEXT NOT NULL DEFAULT '未分类',
                    artist TEXT NOT NULL DEFAULT '',
                    source_url TEXT NOT NULL DEFAULT '',
                    platform TEXT NOT NULL DEFAULT '本地导入',
                    duration REAL NOT NULL DEFAULT 0,
                    file_size INTEGER NOT NULL DEFAULT 0,
                    width INTEGER NOT NULL DEFAULT 0,
                    height INTEGER NOT NULL DEFAULT 0,
                    codec TEXT NOT NULL DEFAULT '',
                    bitrate INTEGER NOT NULL DEFAULT 0,
                    thumbnail_path TEXT NOT NULL DEFAULT '',
                    notes TEXT NOT NULL DEFAULT '',
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS media_tags (
                    media_id INTEGER NOT NULL,
                    tag_id INTEGER NOT NULL,
                    PRIMARY KEY (media_id, tag_id),
                    FOREIGN KEY (media_id) REFERENCES media_items(id) ON DELETE CASCADE,
                    FOREIGN KEY (tag_id) REFERENCES tags(id) ON DELETE CASCADE
                );

                CREATE INDEX IF NOT EXISTS idx_media_type ON media_items(media_type);
                CREATE INDEX IF NOT EXISTS idx_media_category ON media_items(category);
                """
            )

    def _seed_defaults(self) -> None:
        with self._connect() as conn:
            for idx, name in enumerate(DEFAULT_CATEGORIES):
                conn.execute(
                    "INSERT OR IGNORE INTO categories (name, sort_order) VALUES (?, ?)",
                    (name, idx),
                )
            for name, bg, fg in DEFAULT_TAGS:
                conn.execute(
                    "INSERT OR IGNORE INTO tags (name, bg_color, text_color) VALUES (?, ?, ?)",
                    (name, bg, fg),
                )

    # ---------- Categories ----------
    def list_categories(self) -> list[str]:
        with self._connect() as conn:
            rows = conn.execute("SELECT name FROM categories ORDER BY sort_order ASC, id ASC").fetchall()
            return [r["name"] for r in rows]

    def get_category_counts(self) -> dict[str, int]:
        with self._connect() as conn:
            rows = conn.execute("SELECT category, COUNT(*) AS cnt FROM media_items GROUP BY category").fetchall()
            return {r["category"]: int(r["cnt"]) for r in rows}

    def add_category(self, name: str) -> bool:
        clean = name.strip()
        if not clean:
            return False
        with self._connect() as conn:
            cur = conn.execute(
                "INSERT OR IGNORE INTO categories (name, sort_order) VALUES (?, (SELECT COALESCE(MAX(sort_order), 0) + 1 FROM categories))",
                (clean,),
            )
            return cur.rowcount > 0

    def delete_category(self, name: str) -> bool:
        if name == "未分类":
            return False
        with self._connect() as conn:
            conn.execute("UPDATE media_items SET category = '未分类' WHERE category = ?", (name,))
            cur = conn.execute("DELETE FROM categories WHERE name = ?", (name,))
            return cur.rowcount > 0

    # ---------- Tags ----------
    def list_tags(self) -> list[Tag]:
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT t.id, t.name, t.bg_color, t.text_color, COUNT(mt.media_id) AS usage_count
                FROM tags t
                LEFT JOIN media_tags mt ON mt.tag_id = t.id
                GROUP BY t.id
                ORDER BY usage_count DESC, t.id ASC
                """
            ).fetchall()
            return [
                Tag(
                    id=r["id"],
                    name=r["name"],
                    bg_color=r["bg_color"],
                    text_color=r["text_color"],
                    usage_count=int(r["usage_count"]),
                )
                for r in rows
            ]

    def add_tag(self, name: str, bg_color: str = "#FCE4EC", text_color: str = "#C2185B") -> Tag | None:
        clean = name.strip()
        if not clean:
            return None
        with self._connect() as conn:
            conn.execute(
                "INSERT OR IGNORE INTO tags (name, bg_color, text_color) VALUES (?, ?, ?)",
                (clean, bg_color, text_color),
            )
            row = conn.execute(
                "SELECT id, name, bg_color, text_color FROM tags WHERE name = ?", (clean,)
            ).fetchone()
            if not row:
                return None
            return Tag(id=row["id"], name=row["name"], bg_color=row["bg_color"], text_color=row["text_color"])

    def delete_tag(self, tag_id: int) -> bool:
        with self._connect() as conn:
            cur = conn.execute("DELETE FROM tags WHERE id = ?", (tag_id,))
            return cur.rowcount > 0

    # ---------- Media Items ----------
    def upsert_media(
        self,
        *,
        title: str,
        file_path: str,
        media_type: str,
        category: str = "未分类",
        artist: str = "",
        source_url: str = "",
        platform: str = "本地导入",
        duration: float = 0.0,
        file_size: int = 0,
        width: int = 0,
        height: int = 0,
        codec: str = "",
        bitrate: int = 0,
        thumbnail_path: str = "",
        notes: str = "",
        tag_names: Iterable[str] | None = None,
    ) -> MediaItem:
        norm_path = str(Path(file_path).resolve())
        now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        with self._connect() as conn:
            if category:
                conn.execute("INSERT OR IGNORE INTO categories (name) VALUES (?)", (category,))
            existing = conn.execute("SELECT id FROM media_items WHERE file_path = ?", (norm_path,)).fetchone()
            if existing:
                media_id = int(existing["id"])
                conn.execute(
                    """
                    UPDATE media_items
                    SET title = ?, media_type = ?, category = ?, artist = ?, source_url = ?,
                        platform = ?, duration = ?, file_size = ?, width = ?, height = ?,
                        codec = ?, bitrate = ?, thumbnail_path = CASE WHEN ? != '' THEN ? ELSE thumbnail_path END,
                        notes = CASE WHEN ? != '' THEN ? ELSE notes END
                    WHERE id = ?
                    """,
                    (
                        title,
                        media_type,
                        category,
                        artist,
                        source_url,
                        platform,
                        duration,
                        file_size,
                        width,
                        height,
                        codec,
                        bitrate,
                        thumbnail_path,
                        thumbnail_path,
                        notes,
                        notes,
                        media_id,
                    ),
                )
            else:
                cur = conn.execute(
                    """
                    INSERT INTO media_items (
                        title, file_path, media_type, category, artist, source_url, platform,
                        duration, file_size, width, height, codec, bitrate, thumbnail_path, notes, created_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        title,
                        norm_path,
                        media_type,
                        category,
                        artist,
                        source_url,
                        platform,
                        duration,
                        file_size,
                        width,
                        height,
                        codec,
                        bitrate,
                        thumbnail_path,
                        notes,
                        now,
                    ),
                )
                media_id = int(cur.lastrowid)

            if tag_names is not None:
                self._set_media_tags_conn(conn, media_id, list(tag_names))

        item = self.get_media_by_id(media_id)
        assert item is not None
        return item

    def _set_media_tags_conn(self, conn: sqlite3.Connection, media_id: int, tag_names: list[str]) -> None:
        conn.execute("DELETE FROM media_tags WHERE media_id = ?", (media_id,))
        for raw_name in tag_names:
            name = raw_name.strip()
            if not name:
                continue
            conn.execute("INSERT OR IGNORE INTO tags (name) VALUES (?)", (name,))
            row = conn.execute("SELECT id FROM tags WHERE name = ?", (name,)).fetchone()
            if row:
                conn.execute(
                    "INSERT OR IGNORE INTO media_tags (media_id, tag_id) VALUES (?, ?)",
                    (media_id, row["id"]),
                )

    def update_media_metadata(
        self,
        media_id: int,
        *,
        title: str,
        category: str,
        artist: str = "",
        notes: str = "",
        tag_names: list[str] | None = None,
    ) -> None:
        with self._connect() as conn:
            if category:
                conn.execute("INSERT OR IGNORE INTO categories (name) VALUES (?)", (category,))
            conn.execute(
                "UPDATE media_items SET title = ?, category = ?, artist = ?, notes = ? WHERE id = ?",
                (title.strip(), category, artist.strip(), notes.strip(), media_id),
            )
            if tag_names is not None:
                self._set_media_tags_conn(conn, media_id, tag_names)

    def delete_media(self, media_id: int) -> None:
        with self._connect() as conn:
            conn.execute("DELETE FROM media_items WHERE id = ?", (media_id,))

    def get_media_by_id(self, media_id: int) -> MediaItem | None:
        with self._connect() as conn:
            row = conn.execute("SELECT * FROM media_items WHERE id = ?", (media_id,)).fetchone()
            if not row:
                return None
            tags = self._fetch_tags_for_media_ids(conn, [media_id]).get(media_id, [])
            return self._row_to_media(row, tags)

    def list_media(
        self,
        *,
        media_type: str | None = None,
        category: str | None = None,
        tag_name: str | None = None,
        search: str = "",
    ) -> list[MediaItem]:
        clauses: list[str] = []
        params: list[object] = []

        if media_type in ("audio", "video"):
            clauses.append("m.media_type = ?")
            params.append(media_type)

        if category and category != "全部分类":
            clauses.append("m.category = ?")
            params.append(category)

        if tag_name and tag_name != "全部":
            clauses.append(
                """
                EXISTS (
                    SELECT 1 FROM media_tags mt
                    JOIN tags t ON t.id = mt.tag_id
                    WHERE mt.media_id = m.id AND t.name = ?
                )
                """
            )
            params.append(tag_name)

        keyword = search.strip()
        if keyword:
            like = f"%{keyword}%"
            clauses.append(
                """
                (
                    m.title LIKE ? OR m.artist LIKE ? OR m.category LIKE ?
                    OR m.platform LIKE ? OR m.notes LIKE ? OR m.file_path LIKE ?
                    OR EXISTS (
                        SELECT 1 FROM media_tags mt2
                        JOIN tags t2 ON t2.id = mt2.tag_id
                        WHERE mt2.media_id = m.id AND t2.name LIKE ?
                    )
                )
                """
            )
            params.extend([like] * 7)

        where_sql = ("WHERE " + " AND ".join(clauses)) if clauses else ""
        sql = f"SELECT m.* FROM media_items m {where_sql} ORDER BY m.id DESC"

        with self._connect() as conn:
            rows = conn.execute(sql, params).fetchall()
            ids = [int(r["id"]) for r in rows]
            tags_map = self._fetch_tags_for_media_ids(conn, ids)
            return [self._row_to_media(r, tags_map.get(int(r["id"]), [])) for r in rows]

    def get_stats(self) -> dict[str, int]:
        with self._connect() as conn:
            row = conn.execute(
                """
                SELECT
                    COUNT(*) AS total,
                    SUM(CASE WHEN media_type = 'audio' THEN 1 ELSE 0 END) AS audio_count,
                    SUM(CASE WHEN media_type = 'video' THEN 1 ELSE 0 END) AS video_count,
                    COALESCE(SUM(file_size), 0) AS total_size
                FROM media_items
                """
            ).fetchone()
            return {
                "total": int(row["total"] or 0),
                "audio": int(row["audio_count"] or 0),
                "video": int(row["video_count"] or 0),
                "total_size": int(row["total_size"] or 0),
            }

    def _fetch_tags_for_media_ids(
        self, conn: sqlite3.Connection, media_ids: list[int]
    ) -> dict[int, list[Tag]]:
        if not media_ids:
            return {}
        placeholders = ",".join("?" for _ in media_ids)
        rows = conn.execute(
            f"""
            SELECT mt.media_id, t.id, t.name, t.bg_color, t.text_color
            FROM media_tags mt
            JOIN tags t ON t.id = mt.tag_id
            WHERE mt.media_id IN ({placeholders})
            ORDER BY t.id ASC
            """,
            media_ids,
        ).fetchall()
        result: dict[int, list[Tag]] = {}
        for r in rows:
            mid = int(r["media_id"])
            result.setdefault(mid, []).append(
                Tag(id=r["id"], name=r["name"], bg_color=r["bg_color"], text_color=r["text_color"])
            )
        return result

    @staticmethod
    def _row_to_media(row: sqlite3.Row, tags: list[Tag]) -> MediaItem:
        return MediaItem(
            id=int(row["id"]),
            title=row["title"],
            file_path=row["file_path"],
            media_type=row["media_type"],
            category=row["category"],
            artist=row["artist"],
            source_url=row["source_url"],
            platform=row["platform"],
            duration=float(row["duration"] or 0.0),
            file_size=int(row["file_size"] or 0),
            width=int(row["width"] or 0),
            height=int(row["height"] or 0),
            codec=row["codec"] or "",
            bitrate=int(row["bitrate"] or 0),
            thumbnail_path=row["thumbnail_path"] or "",
            notes=row["notes"] or "",
            created_at=row["created_at"] or "",
            tags=tags,
        )
