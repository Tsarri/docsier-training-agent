-- =====================================================
-- DOCSIER Training Agent - Supabase Schema
-- La Importadora de Entrenamiento
-- =====================================================

CREATE EXTENSION IF NOT EXISTS "uuid-ossp";

-- training_documents table
CREATE TABLE IF NOT EXISTS training_documents (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    filename TEXT NOT NULL,
    file_path TEXT NOT NULL,
    file_type TEXT NOT NULL,
    file_size BIGINT,
    status TEXT NOT NULL DEFAULT 'pending',
    storage_bucket TEXT DEFAULT 'training-documents',
    storage_path TEXT,
    created_at TIMESTAMPTZ DEFAULT NOW(),
    updated_at TIMESTAMPTZ DEFAULT NOW(),
    processed_at TIMESTAMPTZ
);

-- training_extractions table
CREATE TABLE IF NOT EXISTS training_extractions (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    document_id UUID NOT NULL REFERENCES training_documents(id) ON DELETE CASCADE,
    extracted_data JSONB NOT NULL DEFAULT '{}',
    document_type TEXT,
    confidence FLOAT DEFAULT 0.0,
    raw_text TEXT,
    model_version TEXT,
    processing_time_ms INTEGER,
    error_message TEXT,
    created_at TIMESTAMPTZ DEFAULT NOW()
);

-- processing_queue table
CREATE TABLE IF NOT EXISTS processing_queue (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    batch_id UUID NOT NULL,
    total_documents INTEGER NOT NULL DEFAULT 0,
    processed_count INTEGER NOT NULL DEFAULT 0,
    failed_count INTEGER NOT NULL DEFAULT 0,
    status TEXT NOT NULL DEFAULT 'pending',
    created_at TIMESTAMPTZ DEFAULT NOW(),
    started_at TIMESTAMPTZ,
    completed_at TIMESTAMPTZ
);

-- Indexes
CREATE INDEX IF NOT EXISTS idx_training_documents_status ON training_documents(status);
CREATE INDEX IF NOT EXISTS idx_training_documents_created ON training_documents(created_at DESC);
CREATE INDEX IF NOT EXISTS idx_training_extractions_document ON training_extractions(document_id);
CREATE INDEX IF NOT EXISTS idx_training_extractions_type ON training_extractions(document_type);
CREATE INDEX IF NOT EXISTS idx_processing_queue_batch ON processing_queue(batch_id);
CREATE INDEX IF NOT EXISTS idx_processing_queue_status ON processing_queue(status);

-- Trigger for updated_at
CREATE OR REPLACE FUNCTION update_updated_at_column()
RETURNS TRIGGER AS $$
BEGIN
    NEW.updated_at = NOW();
    RETURN NEW;
END;
$$ language 'plpgsql';

DROP TRIGGER IF EXISTS update_training_documents_updated_at ON training_documents;
CREATE TRIGGER update_training_documents_updated_at
    BEFORE UPDATE ON training_documents
    FOR EACH ROW
    EXECUTE FUNCTION update_updated_at_column();
