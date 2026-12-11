"""FastAPI entry point: uvicorn main:app --workers 1."""
from collections.abc import Callable
import logging
from typing import Any

from fastapi import FastAPI, File, Header, HTTPException, UploadFile
from pydantic import BaseModel, Field
from starlette.concurrency import run_in_threadpool

from icmr_qa.rag import ask
from icmr_qa.config import (APP_PASSCODE, UPLOAD_MAX_BATCH_BYTES, UPLOAD_MAX_FILE_BYTES,
                            UPLOAD_MAX_FILES)
from icmr_qa.ingestion import ingest_uploaded_pdfs
from icmr_qa.errors import UserFacingError


class QuestionRequest(BaseModel):
    question: str = Field(min_length=3, max_length=2000)
    top_k: int = Field(default=5, ge=1, le=10)
    use_graph: bool = True


def create_app(
    answer_service: Callable[..., dict[str, Any]] = ask,
    upload_service: Callable[..., dict[str, Any]] = ingest_uploaded_pdfs,
) -> FastAPI:
    """Create the API and allow an alternate answer service to be injected."""
    application = FastAPI(title="ICMR Knowledge Graph RAG", version="1.0.0")

    @application.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    @application.post("/ask")
    def ask_route(body: QuestionRequest) -> dict[str, Any]:
        try:
            return answer_service(body.question, body.top_k, body.use_graph)
        except UserFacingError as exc:
            raise HTTPException(status_code=exc.status_code, detail=exc.as_dict()) from exc
        except Exception as exc:
            logging.exception("API /ask request failed")
            raise HTTPException(status_code=500, detail={
                "code": "internal_error", "status_code": 500,
                "message": "The request could not be completed.",
                "action": "Check the server logs and try again.",
            }) from exc

    @application.post("/upload")
    async def upload_route(
        files: list[UploadFile] = File(...),
        app_passcode: str | None = Header(default=None, alias="X-App-Passcode"),
    ) -> dict[str, Any]:
        if APP_PASSCODE:
            import hmac
            if not hmac.compare_digest(app_passcode or "", APP_PASSCODE):
                raise HTTPException(status_code=401, detail="Invalid or missing upload passcode")
        if not files:
            raise HTTPException(status_code=400, detail="Upload at least one PDF")
        if len(files) > UPLOAD_MAX_FILES:
            raise HTTPException(status_code=413, detail=f"Upload at most {UPLOAD_MAX_FILES} PDFs at a time")

        payloads = []
        total_size = 0
        try:
            for upload in files:
                content = await upload.read(UPLOAD_MAX_FILE_BYTES + 1)
                if len(content) > UPLOAD_MAX_FILE_BYTES:
                    raise HTTPException(status_code=413, detail=f"{upload.filename} exceeds the per-file size limit")
                total_size += len(content)
                if total_size > UPLOAD_MAX_BATCH_BYTES:
                    raise HTTPException(status_code=413, detail="Selected files exceed the batch size limit")
                payloads.append((upload.filename or "guideline.pdf", content))
        finally:
            for upload in files:
                await upload.close()

        try:
            return await run_in_threadpool(upload_service, payloads)
        except UserFacingError as exc:
            raise HTTPException(status_code=exc.status_code, detail=exc.as_dict()) from exc
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        except Exception as exc:
            logging.exception("API /upload request failed")
            raise HTTPException(status_code=500, detail={
                "code": "upload_failed", "status_code": 500,
                "message": "Upload processing could not be completed.",
                "action": "Review the server logs and retry the upload.",
            }) from exc

    return application


app = create_app()
