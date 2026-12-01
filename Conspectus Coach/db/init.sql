CREATE EXTENSION IF NOT EXISTS vector;

CREATE TABLE IF NOT EXISTS chunks (
    id TEXT PRIMARY KEY,
    source_file TEXT NOT NULL,
    section_title TEXT NOT NULL,
    chunk_index INT NOT NULL,
    content TEXT NOT NULL,
    embedding vector(1024)
);

CREATE INDEX IF NOT EXISTS chunks_embedding_idx
    ON chunks USING hnsw(embedding vector_cosine_ops);

CREATE TABLE IF NOT EXISTS topic_stats (
    topic_title TEXT PRIMARY KEY,
    attempts INT DEFAULT 0,
    avg_score REAL DEFAULT 0.0,
    last_missed_summary TEXT DEFAULT '',
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);