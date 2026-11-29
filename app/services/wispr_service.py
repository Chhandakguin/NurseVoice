"""
Wispr Remote MCP Integration Service.

Provides runtime interaction with the remote Wispr Flow / Notetaker MCP server.
Adheres strictly to the following constraints:
1. Security: Credentials are kept strictly server-side using runtime configuration or local token files.
   Never exposed in client payloads, Git, or Docker images.
2. Graceful Error Handling: Token expiration or missing tokens cleanly reported without crashing.
3. Accurate Diarization: Original speaker labels (Speaker 1, Speaker 2) and timestamps are preserved verbatim.
   Never invents roles or clinical assertions.
4. Selective Retrieval: Restricts retrieval to explicitly selected consultations.
"""

import json
import logging
import os
from typing import Dict, List, Optional, Any
from app.config import settings

logger = logging.getLogger("nursevoice.wispr_service")

SETTINGS = settings
WISPR_MCP_SERVER_URL = "https://api.wisprflow.ai/connect/mcp"
TOKEN_FILE_PATH = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", ".wispr_token.json"))


def get_stored_oauth_token() -> Optional[str]:
    """Retrieve OAuth access token from environment variable or local server token file."""
    # 1. Check runtime environment variable
    if SETTINGS.WISPR_MCP_OAUTH_TOKEN:
        return SETTINGS.WISPR_MCP_OAUTH_TOKEN

    # 2. Check local secure server-side token file (excluded from git/docker)
    if os.path.exists(TOKEN_FILE_PATH):
        try:
            with open(TOKEN_FILE_PATH, "r", encoding="utf-8") as f:
                data = json.load(f)
                token = data.get("access_token")
                if token:
                    return token
        except Exception as e:
            logger.warning(f"Failed to read local token file: {e}")

    return None


def get_wispr_connection_status() -> Dict[str, Any]:
    """Check whether a valid server-side Wispr token exists without exposing credentials."""
    token = get_stored_oauth_token()
    if not token:
        return {
            "connected": False,
            "status": "unconfigured",
            "message": "Wispr OAuth token not configured. Manual import and synthetic demo scenarios are available.",
            "mode": "demo_fallback"
        }

    return {
        "connected": True,
        "status": "ready",
        "message": "Wispr MCP service authenticated via runtime server-side token.",
        "mode": "mcp_live"
    }


async def list_available_consultations() -> List[Dict[str, Any]]:
    """
    Query available consultations.
    If server-side token is available, queries search_meetings on remote Wispr MCP server.
    Handles expired/invalid tokens gracefully and returns available synthetic scenarios.
    """
    token = get_stored_oauth_token()
    if not token:
        return []

    try:
        from mcp.client.streamable_http import streamable_http_client
        from mcp import ClientSession
        import httpx2

        headers = {"Authorization": f"Bearer {token}"}
        async with httpx2.AsyncClient(headers=headers, timeout=15.0) as http_client:
            async with streamable_http_client(WISPR_MCP_SERVER_URL, http_client=http_client) as (read_stream, write_stream):
                async with ClientSession(read_stream, write_stream) as session:
                    await session.initialize()
                    res = await session.call_tool("search_meetings", arguments={"limit": 10})
                    content = getattr(res, "content", [])
                    if content and hasattr(content[0], "text"):
                        parsed = json.loads(content[0].text)
                        # Normalize meeting list
                        meetings = []
                        raw_list = parsed if isinstance(parsed, list) else parsed.get("meetings", [])
                        for m in raw_list:
                            meetings.append({
                                "id": str(m.get("id", "")),
                                "title": m.get("title", "Bedside Consultation"),
                                "created_at": m.get("created_at") or m.get("start_time"),
                                "duration_seconds": m.get("duration_seconds", 0),
                                "source": "wispr_mcp_live"
                            })
                        return meetings
    except Exception as e:
        logger.warning(f"Live Wispr MCP query failed (token may be expired or unreachable): {e}")
        return []

    return []


async def retrieve_meeting_transcript(meeting_id: str) -> Optional[Dict[str, Any]]:
    """
    Retrieve full transcript for an explicitly selected meeting ID via get_meeting tool.
    Preserves raw speaker labels and timestamps verbatim.
    """
    token = get_stored_oauth_token()
    if not token:
        return None

    try:
        from mcp.client.streamable_http import streamable_http_client
        from mcp import ClientSession
        import httpx2

        headers = {"Authorization": f"Bearer {token}"}
        async with httpx2.AsyncClient(headers=headers, timeout=20.0) as http_client:
            async with streamable_http_client(WISPR_MCP_SERVER_URL, http_client=http_client) as (read_stream, write_stream):
                async with ClientSession(read_stream, write_stream) as session:
                    await session.initialize()
                    res = await session.call_tool("get_meeting", arguments={"meeting_id": meeting_id})
                    content = getattr(res, "content", [])
                    if content and hasattr(content[0], "text"):
                        data = json.loads(content[0].text)
                        # Extract raw text and speaker segments
                        transcript_text = data.get("transcript") or data.get("text") or ""
                        segments = []
                        for s in data.get("segments", []):
                            segments.append({
                                "speaker_raw": s.get("speaker", "Speaker"),
                                "timestamp_start": s.get("start_time"),
                                "timestamp_end": s.get("end_time"),
                                "text": s.get("text", "")
                            })
                        return {
                            "external_meeting_id": meeting_id,
                            "raw_text": transcript_text,
                            "speaker_segments": segments,
                            "source": "wispr_notetaker"
                        }
    except Exception as e:
        logger.error(f"Failed to retrieve meeting {meeting_id} via Wispr MCP: {e}")
        return None

    return None
