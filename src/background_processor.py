"""
Background Processing Module
La Importadora de Entrenamiento
"""

import os
import time
import threading
import logging
from typing import Optional, Callable
from datetime import datetime

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

GEMINI_RATE_LIMIT_DELAY = float(os.getenv("GEMINI_RATE_LIMIT_DELAY", "1.0"))


class BackgroundProcessor:
    def __init__(self):
        self._processing_thread: Optional[threading.Thread] = None
        self._stop_event = threading.Event()
        self._is_processing = False
        self._current_batch_id: Optional[str] = None

    @property
    def is_processing(self) -> bool:
        return self._is_processing

    @property
    def current_batch_id(self) -> Optional[str]:
        return self._current_batch_id

    def start_batch_processing(
        self,
        batch_id: str,
        document_ids: list,
        process_document_func: Callable,
        on_complete: Optional[Callable] = None,
        on_error: Optional[Callable] = None
    ):
        if self._is_processing:
            raise RuntimeError("A batch is already being processed")

        self._stop_event.clear()
        self._current_batch_id = batch_id
        self._is_processing = True

        def process_batch():
            processed = 0
            failed = 0
            logger.info(f"Starting batch {batch_id} with {len(document_ids)} documents")

            for doc_id in document_ids:
                if self._stop_event.is_set():
                    logger.info(f"Batch {batch_id} cancelled")
                    break
                try:
                    logger.info(f"Processing document {doc_id} ({processed + 1}/{len(document_ids)})")
                    success = process_document_func(doc_id)
                    if success:
                        processed += 1
                    else:
                        failed += 1
                        if on_error:
                            on_error(doc_id, "Processing returned failure")
                except Exception as e:
                    failed += 1
                    logger.error(f"Error processing document {doc_id}: {str(e)}")
                    if on_error:
                        on_error(doc_id, str(e))
                time.sleep(GEMINI_RATE_LIMIT_DELAY)

            self._is_processing = False
            self._current_batch_id = None
            logger.info(f"Batch {batch_id} completed: {processed} processed, {failed} failed")
            if on_complete:
                on_complete(batch_id, processed, failed)

        self._processing_thread = threading.Thread(target=process_batch, daemon=True)
        self._processing_thread.start()

    def stop_processing(self):
        if self._is_processing:
            self._stop_event.set()
            if self._processing_thread:
                self._processing_thread.join(timeout=5.0)
            self._is_processing = False
            self._current_batch_id = None


class ProcessingStatus:
    def __init__(self):
        self._batches: dict = {}

    def create_batch(self, batch_id: str, total_documents: int) -> dict:
        status = {
            "batch_id": batch_id,
            "status": "pending",
            "total_documents": total_documents,
            "processed_count": 0,
            "failed_count": 0,
            "created_at": datetime.utcnow().isoformat(),
            "started_at": None,
            "completed_at": None
        }
        self._batches[batch_id] = status
        return status

    def start_batch(self, batch_id: str):
        if batch_id in self._batches:
            self._batches[batch_id]["status"] = "processing"
            self._batches[batch_id]["started_at"] = datetime.utcnow().isoformat()

    def update_progress(self, batch_id: str, processed: int, failed: int):
        if batch_id in self._batches:
            self._batches[batch_id]["processed_count"] = processed
            self._batches[batch_id]["failed_count"] = failed

    def complete_batch(self, batch_id: str, processed: int, failed: int):
        if batch_id in self._batches:
            self._batches[batch_id]["status"] = "completed"
            self._batches[batch_id]["processed_count"] = processed
            self._batches[batch_id]["failed_count"] = failed
            self._batches[batch_id]["completed_at"] = datetime.utcnow().isoformat()

    def fail_batch(self, batch_id: str, error: str):
        if batch_id in self._batches:
            self._batches[batch_id]["status"] = "failed"
            self._batches[batch_id]["error"] = error
            self._batches[batch_id]["completed_at"] = datetime.utcnow().isoformat()

    def get_batch_status(self, batch_id: str) -> Optional[dict]:
        return self._batches.get(batch_id)

    def get_all_batches(self) -> list:
        return list(self._batches.values())


_processor_instance: Optional[BackgroundProcessor] = None
_status_instance: Optional[ProcessingStatus] = None


def get_processor() -> BackgroundProcessor:
    global _processor_instance
    if _processor_instance is None:
        _processor_instance = BackgroundProcessor()
    return _processor_instance


def get_status_tracker() -> ProcessingStatus:
    global _status_instance
    if _status_instance is None:
        _status_instance = ProcessingStatus()
    return _status_instance
