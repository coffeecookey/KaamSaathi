# FastAPI app entrypoint: CORS, the AppError -> JSON handler, and route
# registration. No business logic lives here.
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.core import embeddings
from app.core.errors import AppError
from app.core.messages import t
from app.routes.chat import router as chat_router

app = FastAPI(title="KaamSaathi backend")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(chat_router)


@app.exception_handler(AppError)
async def handle_app_error(_request: Request, error: AppError) -> JSONResponse:
    message = t(error.message_key, **error.vars)
    return JSONResponse(status_code=error.http_status, content={"code": error.code, "message": message})


@app.on_event("startup")
async def warm_embedder() -> None:
    """Load the e5 embedding model once at startup so the first retrieval
    isn't slowed down by a cold load (UC-04)."""
    embeddings.warm()


@app.get("/health")
async def health() -> dict[str, bool]:
    """Liveness probe used by Docker/compose; no dependencies touched."""
    return {"ok": True}
