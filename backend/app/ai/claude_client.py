"""Thin wrapper around the Anthropic API for intent parsing and result formatting."""
from __future__ import annotations

import json
import re
from typing import Any

import anthropic

from app.ai.system_prompt import SYSTEM_PROMPT

_MODEL = "claude-sonnet-4-20250514"
_MAX_TOKENS = 1024


class ClaudeClient:
    def __init__(self, api_key: str) -> None:
        self._client = anthropic.Anthropic(api_key=api_key)

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def parse_intent(
        self,
        user_message: str,
        history: list[dict[str, str]],
    ) -> tuple[dict[str, Any], str]:
        """
        Call Claude to extract intent from the user's message.

        Returns
        -------
        intent : dict
            Parsed JSON from Claude's response (action, params, flags).
        reply_text : str
            The conversational portion of Claude's response, shown to the user
            before the tool executes (or as the full reply when action="none").
        """
        messages = _build_messages(history, user_message)
        response = self._client.messages.create(
            model=_MODEL,
            max_tokens=_MAX_TOKENS,
            system=SYSTEM_PROMPT,
            messages=messages,
        )
        raw = response.content[0].text
        intent, reply_text = _parse_response(raw)
        return intent, reply_text

    def format_result(
        self,
        action: str,
        params: dict[str, Any],
        result: Any,
        error: str | None = None,
    ) -> str:
        """
        Given a tool result (or error), ask Claude to produce a friendly summary.
        Returns a plain-text string to show the user.
        """
        if error:
            prompt = (
                f"The action '{action}' failed with this error: {error}\n"
                "Write a brief, helpful explanation to the user in 1–2 sentences. "
                "Do not include a JSON block."
            )
        else:
            result_json = json.dumps(result, default=str, indent=2)
            prompt = (
                f"The action '{action}' with params {json.dumps(params)} completed successfully.\n"
                f"Result data:\n```json\n{result_json}\n```\n\n"
                "Write a clear, concise summary for the user (2–4 sentences). "
                "Highlight the most important numbers or findings. "
                "Do not include a JSON block in your response."
            )
        response = self._client.messages.create(
            model=_MODEL,
            max_tokens=512,
            system=(
                "You are the NyxCore AI assistant. Summarize tool results for the user "
                "in plain conversational language. Be specific about numbers and file paths. "
                "Never use markdown headers. Keep it to 2–4 sentences."
            ),
            messages=[{"role": "user", "content": prompt}],
        )
        return response.content[0].text.strip()


# ------------------------------------------------------------------
# Helpers
# ------------------------------------------------------------------

def _build_messages(
    history: list[dict[str, str]],
    user_message: str,
) -> list[dict[str, str]]:
    messages: list[dict[str, str]] = []
    for entry in history[-10:]:  # cap context window
        role = entry.get("role", "user")
        if role in ("user", "assistant"):
            messages.append({"role": role, "content": entry["content"]})
    messages.append({"role": "user", "content": user_message})
    return messages


def _parse_response(raw: str) -> tuple[dict[str, Any], str]:
    """
    Extract the JSON block and the conversational text from Claude's response.
    Falls back to action="none" if no valid JSON block is present.
    """
    json_match = re.search(r"```json\s*([\s\S]*?)```", raw, re.IGNORECASE)
    if json_match:
        json_str = json_match.group(1).strip()
        reply_text = raw[json_match.end():].strip()
        try:
            intent = json.loads(json_str)
            return intent, reply_text or raw[: json_match.start()].strip()
        except json.JSONDecodeError:
            pass

    # No parseable JSON block — treat as conversational
    return {
        "action": "none",
        "params": {},
        "requires_confirmation": False,
        "confirmation_summary": None,
        "clarification_needed": None,
    }, raw.strip()
