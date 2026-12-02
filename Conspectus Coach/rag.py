import os
import re
from pathlib import Path

import psycopg
from dotenv import load_dotenv
from pgvector import Vector
from pgvector.psycopg import register_vector
from pypdf import PdfReader

from contracts import RetrievedChunk
from llm import embed_texts

load_dotenv()

DATABASE_URL = os.getenv(
    "DATABASE_URL", "postgresql://postgres:postgres@localhost:5432/conspectus_coach"
)

def get_conn() -> psycopg.Connection:
    conn = psycopg.connect(DATABASE_URL)
    register_vector(conn)
    return conn

def _read_file_text(path: Path) -> str:
    if path.suffix.lower() == ".pdf":
        reader = PdfReader(str(path))
        pages = [page.extract_text() or "" for page in reader.pages]
        return "\n\n".join(pages)
    return path.read_text(encoding="utf-8")

def chunk_markdown_text(text: str, source_file: str, chunk_size: int=700, overlap: int=120) -> list[dict]:
    sections: list[tuple[str, str]] = []
    current_title = Path(source_file).stem
    buffer: list[str] = []

    for line in text.splitlines():
        heading_match = re.match(r"^#{1, 3}\s+(.+)$", line.strip())
        if heading_match:
            if buffer:
                sections.append((current_title, "\n".join(buffer).strip()))
                buffer = []
            current_title = heading_match.group(1).strip()
        else:
            buffer.append(line)

    if buffer:
        sections.append((current_title, "\n".join(buffer).strip()))

    chunks: list[dict] = []
    idx = 0
    step = max(1, chunk_size - overlap)

    for title, body in sections:
        if not body:
            continue
    start = 0
    while start < len(body):
        piece = body[start : start + chunk_size].strip()
        if len(piece) >= 40:
            chunks.append(
                {
                    "id": f"{source_file}#{idx}",
                    "source_file": source_file,
                    "section_title": title,
                    "chunk_index": idx,
                    "content": piece
                }
            )
            idx += 1
        if start + chunk_size >= len(body):
            break
        start += step

    return chunks

def index_directory(directory: str = "data/sample_notes") -> int:
    base = Path(directory)
    if not base.exists():
        return 0

    all_chunks: list[dict] = []
    for path in sorted(base.iterdir()):
        if path.suffix.lower() in {".md", ".txt", ".pdf"} and path.is_file():
            raw_text = _read_file_text(path)
            all_chunks.extend(chunk_markdown_text(raw_text, path.name))

    if not all_chunks:
        return 0

    vectors = embed_texts([c["content"] for c in all_chunks])

    with get_conn() as conn:
        with conn.cursor() as cur:
            for chunk, vec in zip(all_chunks, vectors):
                cur.execute(
                    """
                    INSERT INTO chunks (id, source_file, section_title, chunk_index, content, embedding)
                    VALUES(%s, %s, %s, %s, %s, %s)
                    ON CONFLICT (id) DO UPDATE SET
                        section_title = EXCLUDED.section_title,
                        chunk_index = EXCLUDED.chunk_index,
                        content = EXCLUDED.content,
                        embedding = EXCLUDED.embedding
                    """,
                    (
                        chunk["id"],
                        chunk["source_file"],
                        chunk["section_title"],
                        chunk["chunk_index"],
                        chunk["content"],
                        Vector(vec)
                    ),
                )
        conn.commit()

    return len(all_chunks)

def search_chunks(query: str, top_k: int=3, min_similarity: float=0.35) -> list[RetrievedChunk]:
    query_vec = Vector(embed_texts([query])[0])

    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT
                    id,
                    source_file,
                    section_title,
                    content,
                    1 - (embedding <=> %s) AS similarity
                FROM chunks
                WHERE embedding IS NOT NULL
                ORDER BY embedding <=> %s
                LIMIT %s
                """,
                (query_vec, query_vec, top_k)
            )
            rows = cur.fetchall()

    results: list[RetrievedChunk] = []
    for row in rows:
        sim = float(row[4])
        if sim >= min_similarity:
            results.append(
                RetrievedChunk(
                    chunk_id = row[0],
                    source_file = row[1],
                    section_title = row[2],
                    content = row[3],
                    similarity = round(sim, 4)
                )
            )

    return results

def list_topics() -> list[str]:
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT DISTINCT section_title FROM chunks ORDER BY section_title")
            return [r[0] for r in cur.fetchall()]

def format_numbered_context(chunks: list[RetrievedChunk]) -> str:
    blocks = []
    for i, ch in enumerate(chunks, start=1):
        blocks.append(
            f"[{i}] (източник: {ch.chunk_id}, тема: {ch.section_title})\n{ch.content}"
        )
    return "\n\n".join(blocks)

def update_topic_stats(topic_title: str, score: int, missed_points: list[str]) -> None:
    missed_summary = "; ".join(missed_points)[:400]
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO topic_stats (topic_title, attempts, avg_score, last_missed_summary, updated_at)
                VALUES (%s, 1, %s, %s, CURRENT_TIMESTAMP)
                ON CONFLICT (topic_title) DO UPDATE SET
                    avg_score = ((topic_stats.avg_score * topic_stats.attempts) + EXCLUDED.avg_score) / (topic_stats.attempts + 1),
                    attempts = topic_stats.attempts + 1,
                    last_missed_summary = EXCLUDED.last_missed_summary,
                    updated_at = CURRENT_TIMESTAMP
                """,
                (topic_title, float(score), missed_summary)
            )
        conn.commit()