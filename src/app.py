"""
DOCSIER Training Agent - Flask Application
La Importadora de Entrenamiento
"""

import os
import uuid
import logging
from datetime import datetime
from functools import wraps

from flask import Flask, request, jsonify, render_template
from dotenv import load_dotenv
from supabase import create_client, Client

from document_loader import DocumentLoader, extract_text
from gemini_extractor import get_extractor
from background_processor import get_processor, get_status_tracker

load_dotenv()

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s"
)
logger = logging.getLogger(__name__)

app = Flask(
    __name__,
    template_folder="../templates",
    static_folder="../static"
)
app.config["SECRET_KEY"] = os.getenv("SECRET_KEY", "dev-secret-key")
app.config["MAX_CONTENT_LENGTH"] = 50 * 1024 * 1024

SUPABASE_URL = os.getenv("SUPABASE_URL")
SUPABASE_KEY = os.getenv("SUPABASE_KEY")

if not SUPABASE_URL or not SUPABASE_KEY:
    logger.warning("Supabase credentials not set. Database features will be unavailable.")
    supabase: Client = None
else:
    supabase: Client = create_client(SUPABASE_URL, SUPABASE_KEY)

STORAGE_BUCKET = "training-documents"


def require_supabase(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if supabase is None:
            return jsonify({
                "error": "Database not configured",
                "message": "Supabase credentials are not set"
            }), 503
        return f(*args, **kwargs)
    return decorated_function


def upload_to_storage(file_content: bytes, filename: str, document_id: str) -> str:
    ext = os.path.splitext(filename)[1]
    storage_path = f"{document_id}{ext}"
    supabase.storage.from_(STORAGE_BUCKET).upload(
        storage_path,
        file_content,
        {"content-type": "application/octet-stream"}
    )
    return storage_path


def get_file_from_storage(storage_path: str) -> bytes:
    response = supabase.storage.from_(STORAGE_BUCKET).download(storage_path)
    return response


def process_single_document(document_id: str) -> bool:
    try:
        result = supabase.table("training_documents").select("*").eq("id", document_id).single().execute()
        document = result.data
        if not document:
            logger.error(f"Document {document_id} not found")
            return False

        supabase.table("training_documents").update({
            "status": "processing",
            "updated_at": datetime.utcnow().isoformat()
        }).eq("id", document_id).execute()

        file_content = get_file_from_storage(document["storage_path"])
        raw_text = extract_text(file_content, document["filename"])

        if not raw_text or not raw_text.strip():
            raise ValueError("No text could be extracted from document")

        extractor = get_extractor()
        extraction_result = extractor.extract(raw_text, document["filename"])

        if extraction_result["success"]:
            supabase.table("training_extractions").insert({
                "document_id": document_id,
                "extracted_data": extraction_result["extracted_data"],
                "document_type": extraction_result["document_type"],
                "confidence": extraction_result["confidence"],
                "raw_text": raw_text[:10000],
                "model_version": "gemini-1.5-flash",
                "processing_time_ms": extraction_result["processing_time_ms"]
            }).execute()

            supabase.table("training_documents").update({
                "status": "completed",
                "processed_at": datetime.utcnow().isoformat(),
                "updated_at": datetime.utcnow().isoformat()
            }).eq("id", document_id).execute()

            logger.info(f"Successfully processed document {document_id}")
            return True
        else:
            supabase.table("training_extractions").insert({
                "document_id": document_id,
                "extracted_data": {},
                "raw_text": raw_text[:10000],
                "error_message": extraction_result["error"],
                "processing_time_ms": extraction_result["processing_time_ms"]
            }).execute()

            supabase.table("training_documents").update({
                "status": "failed",
                "updated_at": datetime.utcnow().isoformat()
            }).eq("id", document_id).execute()

            logger.error(f"Failed to process document {document_id}: {extraction_result['error']}")
            return False

    except Exception as e:
        logger.error(f"Error processing document {document_id}: {str(e)}")
        try:
            supabase.table("training_documents").update({
                "status": "failed",
                "updated_at": datetime.utcnow().isoformat()
            }).eq("id", document_id).execute()
        except:
            pass
        return False


@app.route("/")
def index():
    return render_template("index.html")


@app.route("/api/health", methods=["GET"])
def health_check():
    return jsonify({
        "status": "healthy",
        "service": "DOCSIER Training Agent",
        "version": "1.0.0",
        "database": "connected" if supabase else "not configured"
    })


@app.route("/api/training/upload", methods=["POST"])
@require_supabase
def upload_documents():
    if "files" not in request.files:
        return jsonify({"error": "No files provided"}), 400

    files = request.files.getlist("files")
    if not files or all(f.filename == "" for f in files):
        return jsonify({"error": "No files selected"}), 400

    batch_id = str(uuid.uuid4())
    document_ids = []
    errors = []

    for file in files:
        if file.filename == "":
            continue
        if not DocumentLoader.is_supported(file.filename):
            errors.append({"filename": file.filename, "error": "Unsupported file type"})
            continue
        try:
            document_id = str(uuid.uuid4())
            file_content = file.read()
            file_size = len(file_content)
            storage_path = upload_to_storage(file_content, file.filename, document_id)

            supabase.table("training_documents").insert({
                "id": document_id,
                "filename": file.filename,
                "file_path": storage_path,
                "file_type": DocumentLoader.get_file_type(file.filename),
                "file_size": file_size,
                "status": "pending",
                "storage_bucket": STORAGE_BUCKET,
                "storage_path": storage_path
            }).execute()

            document_ids.append(document_id)
            logger.info(f"Uploaded document {file.filename} with ID {document_id}")
        except Exception as e:
            logger.error(f"Error uploading {file.filename}: {str(e)}")
            errors.append({"filename": file.filename, "error": str(e)})

    if not document_ids:
        return jsonify({"error": "No documents were uploaded successfully", "details": errors}), 400

    try:
        supabase.table("processing_queue").insert({
            "batch_id": batch_id,
            "total_documents": len(document_ids),
            "processed_count": 0,
            "failed_count": 0,
            "status": "pending"
        }).execute()
    except Exception as e:
        logger.error(f"Error creating processing queue entry: {str(e)}")

    status_tracker = get_status_tracker()
    status_tracker.create_batch(batch_id, len(document_ids))

    def on_batch_complete(batch_id: str, processed: int, failed: int):
        status_tracker.complete_batch(batch_id, processed, failed)
        try:
            supabase.table("processing_queue").update({
                "status": "completed",
                "processed_count": processed,
                "failed_count": failed,
                "completed_at": datetime.utcnow().isoformat()
            }).eq("batch_id", batch_id).execute()
        except Exception as e:
            logger.error(f"Error updating batch status: {str(e)}")

    processor = get_processor()
    try:
        status_tracker.start_batch(batch_id)
        supabase.table("processing_queue").update({
            "status": "processing",
            "started_at": datetime.utcnow().isoformat()
        }).eq("batch_id", batch_id).execute()

        processor.start_batch_processing(
            batch_id=batch_id,
            document_ids=document_ids,
            process_document_func=process_single_document,
            on_complete=on_batch_complete
        )
    except RuntimeError as e:
        return jsonify({
            "error": "A batch is already being processed",
            "batch_id": batch_id,
            "document_ids": document_ids,
            "message": "Documents uploaded but processing will start after current batch completes"
        }), 202

    return jsonify({
        "success": True,
        "batch_id": batch_id,
        "document_ids": document_ids,
        "total_uploaded": len(document_ids),
        "errors": errors if errors else None,
        "message": f"Uploaded {len(document_ids)} documents. Background processing started."
    }), 201


@app.route("/api/training/extractions/<document_id>", methods=["GET"])
@require_supabase
def get_extraction(document_id: str):
    try:
        doc_result = supabase.table("training_documents").select("*").eq("id", document_id).single().execute()
        if not doc_result.data:
            return jsonify({"error": "Document not found"}), 404
        document = doc_result.data

        ext_result = supabase.table("training_extractions").select("*").eq("document_id", document_id).execute()
        extraction = ext_result.data[0] if ext_result.data else None

        return jsonify({
            "document": {
                "id": document["id"],
                "filename": document["filename"],
                "file_type": document["file_type"],
                "file_size": document["file_size"],
                "status": document["status"],
                "created_at": document["created_at"],
                "processed_at": document.get("processed_at")
            },
            "extraction": {
                "id": extraction["id"],
                "document_type": extraction.get("document_type"),
                "confidence": extraction.get("confidence"),
                "extracted_data": extraction.get("extracted_data"),
                "processing_time_ms": extraction.get("processing_time_ms"),
                "error_message": extraction.get("error_message"),
                "created_at": extraction["created_at"]
            } if extraction else None
        })
    except Exception as e:
        logger.error(f"Error getting extraction for {document_id}: {str(e)}")
        return jsonify({"error": str(e)}), 500


@app.route("/api/training/extractions", methods=["GET"])
@require_supabase
def list_extractions():
    try:
        status_filter = request.args.get("status")
        limit = int(request.args.get("limit", 100))
        offset = int(request.args.get("offset", 0))

        query = supabase.table("training_documents").select(
            "*, training_extractions(id, document_type, confidence, extracted_data, error_message, created_at)"
        ).order("created_at", desc=True).range(offset, offset + limit - 1)

        if status_filter:
            query = query.eq("status", status_filter)

        result = query.execute()

        documents = []
        for doc in result.data:
            extraction = doc.get("training_extractions")
            if isinstance(extraction, list):
                extraction = extraction[0] if extraction else None

            documents.append({
                "id": doc["id"],
                "filename": doc["filename"],
                "file_type": doc["file_type"],
                "file_size": doc["file_size"],
                "status": doc["status"],
                "created_at": doc["created_at"],
                "processed_at": doc.get("processed_at"),
                "extraction": {
                    "document_type": extraction.get("document_type"),
                    "confidence": extraction.get("confidence"),
                    "extracted_data": extraction.get("extracted_data"),
                    "error_message": extraction.get("error_message")
                } if extraction else None
            })

        return jsonify({
            "documents": documents,
            "total": len(documents),
            "limit": limit,
            "offset": offset
        })
    except Exception as e:
        logger.error(f"Error listing extractions: {str(e)}")
        return jsonify({"error": str(e)}), 500


@app.route("/api/training/batch/<batch_id>/status", methods=["GET"])
@require_supabase
def get_batch_status(batch_id: str):
    try:
        status_tracker = get_status_tracker()
        memory_status = status_tracker.get_batch_status(batch_id)
        result = supabase.table("processing_queue").select("*").eq("batch_id", batch_id).single().execute()

        if not result.data and not memory_status:
            return jsonify({"error": "Batch not found"}), 404

        db_status = result.data if result.data else {}

        return jsonify({
            "batch_id": batch_id,
            "status": memory_status.get("status") if memory_status else db_status.get("status"),
            "total_documents": memory_status.get("total_documents") if memory_status else db_status.get("total_documents"),
            "processed_count": memory_status.get("processed_count") if memory_status else db_status.get("processed_count"),
            "failed_count": memory_status.get("failed_count") if memory_status else db_status.get("failed_count"),
            "created_at": db_status.get("created_at"),
            "started_at": db_status.get("started_at"),
            "completed_at": db_status.get("completed_at")
        })
    except Exception as e:
        logger.error(f"Error getting batch status for {batch_id}: {str(e)}")
        return jsonify({"error": str(e)}), 500


@app.route("/api/training/stats", methods=["GET"])
@require_supabase
def get_stats():
    try:
        result = supabase.table("training_documents").select("status").execute()
        status_counts = {"pending": 0, "processing": 0, "completed": 0, "failed": 0}
        for doc in result.data:
            status = doc.get("status", "pending")
            if status in status_counts:
                status_counts[status] += 1

        ext_result = supabase.table("training_extractions").select("document_type").execute()
        type_counts = {}
        for ext in ext_result.data:
            doc_type = ext.get("document_type", "unknown")
            type_counts[doc_type] = type_counts.get(doc_type, 0) + 1

        return jsonify({
            "total_documents": sum(status_counts.values()),
            "status_breakdown": status_counts,
            "document_types": type_counts,
            "processing_active": get_processor().is_processing
        })
    except Exception as e:
        logger.error(f"Error getting stats: {str(e)}")
        return jsonify({"error": str(e)}), 500


if __name__ == "__main__":
    port = int(os.getenv("PORT", 5000))
    debug = os.getenv("FLASK_DEBUG", "0") == "1"
    logger.info(f"Starting DOCSIER Training Agent on port {port}")
    app.run(host="0.0.0.0", port=port, debug=debug)
