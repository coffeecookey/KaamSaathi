# FastAPI app entrypoint: CORS, the AppError -> JSON handler, startup banner
# and route registration. No business logic lives here.
import logging
import uuid

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app import config
from app.core import chroma_store, demo_mode, embeddings, passwords, user_store
from app.core.errors import ERROR_CATALOGUE, AppError
from app.core.messages import t
from app.pipeline import safety
from app.routes.auth import router as auth_router
from app.routes.chat import router as chat_router
from app.routes.check_manual import router as check_manual_router
from app.routes.ingest import router as ingest_router
from app.schemas import ProfileUpdateRequest

logger = logging.getLogger(__name__)

app = FastAPI(title="KaamSaathi backend")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth_router)
app.include_router(chat_router)
app.include_router(ingest_router)
app.include_router(check_manual_router)


@app.exception_handler(AppError)
async def handle_app_error(_request: Request, error: AppError) -> JSONResponse:
    """Turn an AppError raised before streaming into the A.5 error JSON
    shape, with `retryable` from the error catalogue."""
    message = t(error.message_key, **error.vars)
    _, retryable = ERROR_CATALOGUE.get(error.code, (error.http_status, False))
    body = {"error": {"code": error.code, "message": message, "retryable": retryable}, "demo_mode": config.DEMO_MODE}
    return JSONResponse(status_code=error.http_status, content=body)


@app.on_event("startup")
async def warm_embedder() -> None:
    """Load the e5 embedding model once at startup so the first retrieval
    isn't slowed down by a cold load (UC-04)."""
    embeddings.warm()


@app.on_event("startup")
async def check_safety_keywords() -> None:
    """Load data/safety_keywords.json once at startup; a missing or invalid
    file must crash the app immediately, not on the first chat turn (UC-07)."""
    safety.load_keywords()


@app.on_event("startup")
async def load_demo_cache_at_startup() -> None:
    """Load data/demo_cache.json once at startup (UC-16); a missing or
    invalid cache logs a warning instead of crashing, so DEMO_MODE still
    starts and every demo turn falls through to `demo_not_cached`."""
    demo_mode.load_cache()


@app.on_event("startup")
async def init_user_store() -> None:
    """Create the accounts tables and drop any sessions that have expired
    while the server was down."""
    user_store.init_db()
    user_store.purge_expired_sessions()


@app.on_event("startup")
async def seed_demo_technician() -> None:
    """Create the demo account if it is missing, so a fresh clone with no .env
    can reach the chat screen in two taps (Appendix H.3 item 1)."""
    if user_store.email_exists(config.DEMO_TECHNICIAN_EMAIL):
        return
    technician = user_store.create_technician(
        str(uuid.uuid4()),
        config.DEMO_TECHNICIAN_EMAIL,
        passwords.hash_password(config.DEMO_TECHNICIAN_PASSWORD),
    )
    user_store.update_profile(
        technician.id,
        ProfileUpdateRequest(
            name=config.DEMO_TECHNICIAN_NAME,
            age=config.AGE_MIN,
            preferred_language=config.DEMO_TECHNICIAN_LANGUAGE,
            other_languages=["en"],
        ),
    )


@app.on_event("startup")
async def log_startup_banner() -> None:
    """UC-18 startup banner: mode, web fallback, and how many chunks are in
    each committed company collection, so a judge can see the app is ready."""
    mode = "DEMO" if config.DEMO_MODE else "LIVE"
    web = "ON" if config.WEB_ENABLED else "OFF"
    logger.warning("MODE=%s (GROQ_API_KEY %s): /chat serves %s", mode, "unset" if config.DEMO_MODE else "set", "cached answers" if config.DEMO_MODE else "live answers")
    logger.warning("WEB=%s (TAVILY_API_KEY %s): web fallback %s", web, "set" if config.WEB_ENABLED else "not set", "enabled" if config.WEB_ENABLED else "skipped")
    logger.warning("LOGIN: /chat needs an account; demo login is %s / %s", config.DEMO_TECHNICIAN_EMAIL, config.DEMO_TECHNICIAN_PASSWORD)
    collections = ", ".join(f"company_{slug} ({chroma_store.get_collection(slug).count()} chunks)" for slug in chroma_store.list_companies())
    logger.warning("KaamSaathi backend ready · MODE=%s · WEB=%s · collections: %s", mode, web, collections or "none")


@app.get("/health")
async def health() -> dict[str, bool]:
    """Liveness probe used by Docker/compose; no dependencies touched."""
    return {"ok": True}
