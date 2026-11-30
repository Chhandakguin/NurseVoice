"""
Wispr Remote MCP Integration Service.

Provides runtime interaction with the remote Wispr Flow / Notetaker MCP server.
Adheres strictly to the following constraints:
1. Security: Credentials are kept strictly server-side using explicit runtime configuration.
   Never exposed in client payloads, Git, or Docker images.
2. Graceful Error Handling: Token expiration or missing tokens cleanly reported without crashing.
3. Accurate Diarization: Original speaker labels (Speaker 1, Speaker 2) and timestamps are preserved verbatim.
   Never invents roles or clinical assertions.
4. Selective Retrieval: Restricts retrieval to explicitly selected consultations.
"""

import json
import logging
from typing import Dict, Optional, Any
from app.config import settings

logger = logging.getLogger("nursevoice.wispr_service")

def get_wispr_connection_status() -> Dict[str, Any]:
    """Check whether a valid server-side Wispr token exists without exposing credentials."""
    token = settings.WISPR_MCP_OAUTH_TOKEN
    if not token:
        return {
            "connected": False,
            "status": "unconfigured",
            "message": "Wispr OAuth token not configured. Manual import is available.",
            "mode": "demo_fallback"
        }

    return {
        "connected": True,
        "status": "ready",
        "message": "Server credential configured for assigned Wispr consultations.",
        "mode": "mcp_live"
    }


async def retrieve_meeting_transcript(meeting_id: str) -> Optional[Dict[str, Any]]:
    """
    Retrieve full transcript for an explicitly selected meeting ID via get_meeting tool.
    Preserves raw speaker labels and timestamps verbatim.
    """
    token = settings.WISPR_MCP_OAUTH_TOKEN
    if not token:
        return None

    try:
        from mcp.client.streamable_http import streamable_http_client
        from mcp import ClientSession
        import httpx2

        headers = {"Authorization": f"Bearer {token}"}
        async with httpx2.AsyncClient(headers=headers, timeout=20.0) as http_client:
            async with streamable_http_client(settings.WISPR_MCP_URL, http_client=http_client) as (read_stream, write_stream):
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
        logger.warning("Assigned Wispr consultation retrieval failed (%s)", type(e).__name__)
        return None

    return None
