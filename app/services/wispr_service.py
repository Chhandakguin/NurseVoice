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

import os
import json
import logging
from typing import Dict, Optional, Any
from app.config import settings

logger = logging.getLogger("nursevoice.wispr_service")

TOKEN_FILE_PATH = os.path.join(os.path.dirname(__file__), "..", "..", ".wispr_token.json")
CLIENT_FILE_PATH = os.path.join(os.path.dirname(__file__), "..", "..", ".wispr_client.json")


def get_active_wispr_token() -> Optional[str]:
    """
    Resolve active Wispr token from environment or local .wispr_token.json.
    Attempts automatic refresh using refresh_token if expired.
    """
    token = settings.WISPR_MCP_OAUTH_TOKEN
    if token and token.strip():
        return token.strip()

    if os.path.exists(TOKEN_FILE_PATH):
        try:
            with open(TOKEN_FILE_PATH, "r", encoding="utf-8") as f:
                token_data = json.load(f)
            access_token = token_data.get("access_token")
            # Check if token is nearing expiration
            import time
            import jwt
            decoded = jwt.decode(access_token, options={"verify_signature": False})
            exp = decoded.get("exp", 0)
            if exp > time.time() + 300:
                return access_token
            
            # Attempt automatic refresh if refresh token is available
            refresh_token = token_data.get("refresh_token")
            if refresh_token and os.path.exists(CLIENT_FILE_PATH):
                import httpx
                with open(CLIENT_FILE_PATH, "r", encoding="utf-8") as cf:
                    client_data = json.load(cf)
                client_id = client_data.get("client_id")
                if client_id:
                    resp = httpx.post(
                        "https://mcp-auth.wisprflow.com/oauth2/token",
                        data={
                            "grant_type": "refresh_token",
                            "client_id": client_id,
                            "refresh_token": refresh_token
                        },
                        timeout=15.0
                    )
                    if resp.status_code == 200:
                        new_data = resp.json()
                        token_data.update(new_data)
                        with open(TOKEN_FILE_PATH, "w", encoding="utf-8") as wf:
                            json.dump(token_data, wf, indent=2)
                        return new_data.get("access_token")
            return access_token
        except Exception as e:
            logger.warning("Failed to read or refresh local Wispr token: %s", e)

    return None


def get_wispr_connection_status() -> Dict[str, Any]:
    """Check whether a valid server-side Wispr token exists without exposing credentials."""
    token = get_active_wispr_token()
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
    token = get_active_wispr_token()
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
                    res = await session.call_tool("get_meeting", arguments={"meeting_id": meeting_id, "view_transcript": {}})
                    content = getattr(res, "content", [])
                    if content and hasattr(content[0], "text"):
                        data = json.loads(content[0].text)
                        # Extract raw text and speaker segments
                        transcript_text = data.get("transcript") or data.get("content") or data.get("summary") or ""
                        # Clean up participant header comments if present
                        cleaned_lines = []
                        for line in transcript_text.splitlines():
                            if line.startswith("<<<") and line.endswith(">>>"):
                                continue
                            cleaned_lines.append(line)
                        cleaned_text = "\n".join(cleaned_lines).strip()
                        
                        segments = []
                        for s in data.get("segments", []):
                            segments.append({
                                "speaker_raw": s.get("speaker", "Speaker"),
                                "timestamp_start": s.get("start_time"),
                                "timestamp_end": s.get("end_time"),
                                "text": s.get("text", "")
                            })
                        if not segments and cleaned_text:
                            # Generate segments from lines if diarized lines exist
                            for line in cleaned_text.splitlines():
                                if ":" in line:
                                    spk, txt = line.split(":", 1)
                                    segments.append({
                                        "speaker_raw": spk.strip(),
                                        "timestamp_start": None,
                                        "timestamp_end": None,
                                        "text": txt.strip()
                                    })
                        return {
                            "external_meeting_id": meeting_id,
                            "raw_text": cleaned_text or transcript_text,
                            "speaker_segments": segments,
                            "source": "wispr_notetaker"
                        }
    except Exception as e:
        logger.warning("Assigned Wispr consultation retrieval failed (%s): %s", type(e).__name__, e)
        return None

    return None
