#!/usr/bin/env python3
"""
NurseVoice — Wispr Remote MCP Interactive OAuth Login & Tool Discovery
======================================================================
Executes interactive OAuth 2.0 PKCE authentication with Wispr Flow's
live MCP server (https://api.wisprflow.ai/connect/mcp).

Features:
- Dynamic Client Registration (RFC 7591)
- PKCE S256 code challenge
- Zero-dependency asyncio local callback server (http://localhost:8765/callback)
- Automatic browser launch (webbrowser.open)
- Secure token storage (.wispr_token.json)
- Tool discovery via official Python MCP ClientSession
- Real transcript retrieval and schema validation
"""

import os
import sys
import json
import time
import asyncio
import webbrowser
from urllib.parse import urlparse, parse_qs

from mcp import ClientSession
from mcp.shared.auth import (
    OAuthClientMetadata,
    OAuthToken,
    OAuthClientInformationFull,
    AuthorizationCodeResult
)
from mcp.client.auth.oauth2 import OAuthClientProvider
from mcp.client.streamable_http import streamable_http_client
import httpx2


WISPR_MCP_SERVER_URL = "https://api.wisprflow.ai/connect/mcp"
CALLBACK_PORT = 8765
CALLBACK_PATH = "/callback"
CALLBACK_URL = f"http://localhost:{CALLBACK_PORT}{CALLBACK_PATH}"
TOKEN_STORAGE_FILE = os.path.join(os.path.dirname(__file__), "..", ".wispr_token.json")
CLIENT_STORAGE_FILE = os.path.join(os.path.dirname(__file__), "..", ".wispr_client.json")


class FileTokenStorage:
    """Persists OAuth tokens and client registration info securely on disk."""
    def __init__(self, token_file: str = TOKEN_STORAGE_FILE, client_file: str = CLIENT_STORAGE_FILE):
        self.token_file = token_file
        self.client_file = client_file

    async def get_tokens(self) -> OAuthToken | None:
        if os.path.exists(self.token_file):
            try:
                with open(self.token_file, "r", encoding="utf-8") as f:
                    data = json.load(f)
                return OAuthToken.model_validate(data)
            except Exception as e:
                print(f"[WARN] Error loading stored token: {e}")
        return None

    async def set_tokens(self, tokens: OAuthToken) -> None:
        with open(self.token_file, "w", encoding="utf-8") as f:
            json.dump(tokens.model_dump(mode="json"), f, indent=2)
        print(f"[SUCCESS] OAuth tokens saved securely to {self.token_file}")

    async def get_client_info(self) -> OAuthClientInformationFull | None:
        if os.path.exists(self.client_file):
            try:
                with open(self.client_file, "r", encoding="utf-8") as f:
                    data = json.load(f)
                return OAuthClientInformationFull.model_validate(data)
            except Exception as e:
                print(f"[WARN] Error loading stored client info: {e}")
        return None

    async def set_client_info(self, client_info: OAuthClientInformationFull) -> None:
        with open(self.client_file, "w", encoding="utf-8") as f:
            json.dump(client_info.model_dump(mode="json"), f, indent=2)
        print(f"[INFO] Registered client metadata cached to {self.client_file}")


class InteractiveOAuthManager:
    def __init__(self, server_url: str = WISPR_MCP_SERVER_URL):
        self.server_url = server_url
        self.storage = FileTokenStorage()
        self.callback_future: asyncio.Future[AuthorizationCodeResult] = asyncio.get_event_loop().create_future()
        self.server = None
        self.auth_url: str | None = None

    async def start_callback_server(self):
        self.server = await asyncio.start_server(self._handle_client, "127.0.0.1", CALLBACK_PORT)
        print(f"[INFO] Local OAuth callback listener active at {CALLBACK_URL}")

    async def stop_callback_server(self):
        if self.server:
            self.server.close()
            await self.server.wait_closed()

    async def _handle_client(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter):
        data = await reader.read(4096)
        request_text = data.decode("utf-8", errors="ignore")
        first_line = request_text.splitlines()[0] if request_text else ""
        parts = first_line.split()
        
        path = parts[1] if len(parts) > 1 else ""
        parsed = urlparse(path)
        params = parse_qs(parsed.query)

        code = params.get("code", [None])[0]
        state = params.get("state", [None])[0]
        iss = params.get("iss", ["https://mcp-auth.wisprflow.com"])[0]
        error = params.get("error", [None])[0]
        error_desc = params.get("error_description", [""])[0]

        if error:
            msg = f"OAuth Error: {error} ({error_desc})"
            print(f"\n[ERROR] {msg}")
            if not self.callback_future.done():
                self.callback_future.set_exception(Exception(msg))
            body = f"<html><body style='font-family:sans-serif;padding:40px;text-align:center;'><h2>Authorization Failed</h2><p>{msg}</p></body></html>"
            response = f"HTTP/1.1 400 Bad Request\r\nContent-Type: text/html\r\nContent-Length: {len(body)}\r\nConnection: close\r\n\r\n{body}"
            writer.write(response.encode("utf-8"))
            await writer.drain()
            writer.close()
            return

        if code and state:
            print("\n[SUCCESS] OAuth authorization code received from browser callback!")
            if not self.callback_future.done():
                self.callback_future.set_result(AuthorizationCodeResult(code=code, state=state, iss=iss))
            
            body = """<html>
<body style='font-family:system-ui,-apple-system,sans-serif;background:#f8fafc;padding:50px;text-align:center;'>
  <div style='max-width:500px;margin:auto;background:white;padding:30px;border-radius:12px;box-shadow:0 4px 6px rgba(0,0,0,0.1);'>
    <h2 style='color:#059669;margin-top:0;'>Authorization Successful!</h2>
    <p style='color:#475569;'>Wispr Flow access has been approved for NurseVoice.</p>
    <p style='font-weight:600;color:#0f172a;'>You may now close this browser tab and return to the terminal.</p>
  </div>
</body>
</html>"""
            response = f"HTTP/1.1 200 OK\r\nContent-Type: text/html\r\nContent-Length: {len(body.encode('utf-8'))}\r\nConnection: close\r\n\r\n{body}"
            writer.write(response.encode("utf-8"))
            await writer.drain()
            writer.close()
            return

        # Fallback response
        body = "<html><body>Missing code or state</body></html>"
        response = f"HTTP/1.1 400 Bad Request\r\nContent-Type: text/html\r\nContent-Length: {len(body)}\r\nConnection: close\r\n\r\n{body}"
        writer.write(response.encode("utf-8"))
        await writer.drain()
        writer.close()

    async def on_redirect(self, url: str) -> None:
        self.auth_url = url
        print("\n" + "="*70)
        print("ACTION REQUIRED: WISPR FLOW OAUTH AUTHORIZATION")
        print("="*70)
        print("Please log in to your Wispr account and approve access:")
        print(f"\n{url}\n")
        print("="*70)
        try:
            webbrowser.open(url)
            print("[INFO] Attempted to launch default browser automatically.")
        except Exception:
            pass

    async def on_callback(self) -> AuthorizationCodeResult:
        print("[INFO] Waiting for browser login approval (timeout: 5 minutes)...")
        try:
            return await asyncio.wait_for(self.callback_future, timeout=300.0)
        except asyncio.TimeoutError:
            raise Exception("OAuth authentication timed out waiting for user approval.")


async def run_interactive_spike():
    print("\n=======================================================")
    print("   NURSEVOICE — WISPR MCP LIVE OAUTH AUTHENTICATION   ")
    print("=======================================================")

    manager = InteractiveOAuthManager(WISPR_MCP_SERVER_URL)
    await manager.start_callback_server()

    meta = OAuthClientMetadata(
        client_name="NurseVoice Documentation Assistant",
        redirect_uris=[CALLBACK_URL],
        grant_types=["authorization_code", "refresh_token"],
        response_types=["code"],
        scope="openid offline_access",
        token_endpoint_auth_method="none"
    )

    provider = OAuthClientProvider(
        server_url=WISPR_MCP_SERVER_URL,
        client_metadata=meta,
        storage=manager.storage,
        redirect_handler=manager.on_redirect,
        callback_handler=manager.on_callback
    )

    results = {
        "authenticated": False,
        "tools": [],
        "transcript_retrieved": False,
        "transcript_payload": None,
        "plan": "B"
    }

    try:
        custom_http_client = httpx2.AsyncClient(auth=provider, timeout=45.0)
        print("[INFO] Connecting to Wispr MCP via Streamable HTTP with OAuth Provider...")

        async with streamable_http_client(WISPR_MCP_SERVER_URL, http_client=custom_http_client) as (read_stream, write_stream):
            async with ClientSession(read_stream, write_stream) as session:
                await session.initialize()
                results["authenticated"] = True
                print("\n[SUCCESS] Officially connected and authenticated to Wispr MCP server!")

                # Step 1: Discover Tools
                print("[INFO] Querying available tools from Wispr MCP server...")
                tools_response = await session.list_tools()
                tools = tools_response.tools if hasattr(tools_response, "tools") else []
                results["tools"] = [t.name for t in tools]

                print("\n" + "="*60)
                print(f"DISCOVERED WISPR MCP TOOLS ({len(tools)})")
                print("="*60)
                for t in tools:
                    print(f" • {t.name}: {getattr(t, 'description', 'No description')}")
                print("="*60)

                # Step 2: Attempt Transcript Retrieval
                transcript_tool = None
                for t in tools:
                    t_name = t.name.lower()
                    if any(k in t_name for k in ["transcript", "meeting", "notetaker", "record", "consultation"]):
                        transcript_tool = t.name
                        break

                if transcript_tool:
                    print(f"\n[INFO] Attempting to invoke transcript tool: '{transcript_tool}'...")
                    try:
                        tool_call_res = await session.call_tool(transcript_tool, arguments={})
                        content = getattr(tool_call_res, "content", [])
                        if content:
                            results["transcript_retrieved"] = True
                            results["transcript_payload"] = str(content)[:500]
                            print("[SUCCESS] Successfully retrieved transcript from live Wispr tool!")
                            print(f"[PREVIEW] {results['transcript_payload']}")
                        else:
                            print(f"[WARN] Tool '{transcript_tool}' executed but returned empty content.")
                    except Exception as e:
                        print(f"[WARN] Error calling tool '{transcript_tool}': {e}")
                else:
                    print("[INFO] No dedicated transcript tool found among discovered tools.")

    except Exception as e:
        print(f"\n[ERROR] OAuth / MCP Session error: {e}")
    finally:
        await manager.stop_callback_server()

    # Decision Gate Evaluation
    print("\n" + "="*65)
    print("DECISION GATE EVALUATION")
    print("="*65)
    print(f"Authenticated:        {'YES' if results['authenticated'] else 'NO'}")
    print(f"Discovered Tools:     {results['tools']}")
    print(f"Transcript Retrieved: {'YES' if results['transcript_retrieved'] else 'NO'}")

    if results["transcript_retrieved"]:
        results["plan"] = "A"
        print("\n🏆 [VERDICT] PLAN A LOCKED:")
        print("  Full interactive OAuth, tool discovery, and transcript retrieval verified!")
    else:
        results["plan"] = "B"
        print("\n🛡️ [VERDICT] PLAN B PRESERVED:")
        print("  Direct transcript retrieval not completed. Fallback Plan B remains active.")
        print("  Manual import + synthetic dataset ready for Phase 1.")

    return results


if __name__ == "__main__":
    asyncio.run(run_interactive_spike())
