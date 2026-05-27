"""
/chat router — AI-powered natural language interface.

POST /chat/message   Parse user intent, execute read-only actions immediately,
                     return a confirmation prompt for destructive actions.
POST /chat/confirm   Execute a previously confirmed destructive action.
"""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request

from app.ai import ClaudeClient, IntentRouter
from app.api.deps import (
    get_alert_store,
    get_duplicate_service,
    get_quarantine_service,
    get_scan_service,
    get_startup_analyzer,
)
from app.api.schemas.chat import (
    ChatRequest,
    ChatResponse,
    ConfirmRequest,
    PendingAction,
)
from app.api.services.duplicate_service import DuplicateService
from app.api.services.scan_service import ScanService
from app.quarantine import QuarantineService
from app.startup_analyzer import StartupAnalyzer

router = APIRouter(prefix="/chat", tags=["chat"])

_SAFE_ACTIONS = {
    "scan_start", "scan_list", "scan_get",
    "quarantine_list", "quarantine_get", "quarantine_restore",
    "duplicates_scan", "duplicates_get",
    "startup_analyze", "startup_results", "startup_heavy", "startup_suspicious",
    "alerts_list", "alerts_dismiss", "alerts_dismiss_all",
    "scheduler_list", "scheduler_get", "scheduler_trigger", "scheduler_create",
    "none",
}


def _get_claude(request: Request) -> ClaudeClient:
    client: ClaudeClient | None = getattr(request.app.state, "claude_client", None)
    if client is None:
        raise HTTPException(
            status_code=503,
            detail="AI chat is not available — set ANTHROPIC_API_KEY in your .env file.",
        )
    return client


def _build_router(request: Request) -> IntentRouter:
    # Scheduler and alert store are optional (require DB)
    scheduler = getattr(request.app.state, "scheduler_service", None)
    alert_store = getattr(request.app.state, "alert_store", None)
    return IntentRouter(
        scan_service=get_scan_service(request),
        duplicate_service=get_duplicate_service(request),
        quarantine_service=get_quarantine_service(request),
        scheduler_service=scheduler,
        startup_analyzer=get_startup_analyzer(request),
        alert_store=alert_store,
    )


@router.post("/message", response_model=ChatResponse)
async def chat_message(
    body: ChatRequest,
    request: Request,
) -> ChatResponse:
    """
    Send a natural language message. The AI parses intent and either:
    - Executes a read-only action and returns a formatted summary.
    - Returns a confirmation prompt (requires_confirmation=True) for destructive actions.
    - Responds conversationally when no tool call is needed.
    """
    claude = _get_claude(request)
    history = [m.model_dump() for m in body.history]

    # Step 1: parse intent
    intent, reply_text = claude.parse_intent(body.message, history)

    action: str = intent.get("action", "none") or "none"
    params: dict = intent.get("params") or {}
    needs_confirm: bool = bool(intent.get("requires_confirmation", False))
    confirm_summary: str | None = intent.get("confirmation_summary")
    clarification: str | None = intent.get("clarification_needed")

    # Conversational / clarification — no tool execution
    if action == "none" or clarification:
        return ChatResponse(reply=reply_text or clarification or "How can I help?")

    # Destructive action — return confirmation card, don't execute yet
    if needs_confirm or action not in _SAFE_ACTIONS:
        summary = confirm_summary or f"Execute {action} with params: {params}"
        return ChatResponse(
            reply=reply_text or "Please confirm this action before I proceed.",
            requires_confirmation=True,
            pending_action=PendingAction(
                action=action,
                params=params,
                confirmation_summary=summary,
            ),
        )

    # Step 2: execute safe action
    intent_router = _build_router(request)
    result, error = await _run(intent_router, action, params)

    # Step 3: format result with Claude
    formatted = claude.format_result(action, params, result, error)
    return ChatResponse(
        reply=formatted,
        action_taken=action,
        result_data=result,
    )


@router.post("/confirm", response_model=ChatResponse)
async def chat_confirm(
    body: ConfirmRequest,
    request: Request,
) -> ChatResponse:
    """
    Execute a previously confirmed destructive action and return a summary.
    """
    claude = _get_claude(request)
    pa = body.pending_action
    intent_router = _build_router(request)

    result, error = await _run(intent_router, pa.action, pa.params)
    formatted = claude.format_result(pa.action, pa.params, result, error)
    return ChatResponse(
        reply=formatted,
        action_taken=pa.action,
        result_data=result,
    )


async def _run(router: IntentRouter, action: str, params: dict):
    """Execute action, returning (result, error_str)."""
    try:
        result = await router.execute(action, params)
        return result, None
    except Exception as exc:
        return None, str(exc)
