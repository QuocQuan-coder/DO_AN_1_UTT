from __future__ import annotations

import asyncio
import base64
import hashlib
import hmac
import json
import logging
import os
import time
from pathlib import Path
from typing import Any

from aiohttp import web
from dotenv import load_dotenv

from backend.core.load_setting import load_settings
from backend.database import chat_repository as repo
from backend.llm.generator import generate_answer
from backend.retrieval.retrieval import retrieve

PROJECT_ROOT = Path(__file__).resolve().parent
FRONTEND_DIR = PROJECT_ROOT / "frontend"
load_dotenv(PROJECT_ROOT / ".env")

settings = load_settings()
logger = logging.getLogger("web_server")

MAX_QUERY_LENGTH = int(os.getenv("MAX_QUERY_LENGTH", "600"))
SESSION_SECRET = os.getenv(
    "SESSION_SECRET",
    os.getenv("POSTGRES_PASSWORD", "rag-chatbot-local-secret-key"),
).encode("utf-8")
SESSION_COOKIE_NAME = "rag_session"
SESSION_TTL_SECONDS = 60 * 60 * 24 * 7  # 7 days


def _b64_encode(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).decode("ascii").rstrip("=")


def _b64_decode(data: str) -> bytes:
    padding = "=" * (-len(data) % 4)
    return base64.urlsafe_b64decode(data + padding)


def create_session_token(user_id: int) -> str:
    payload = json.dumps(
        {"uid": user_id, "exp": int(time.time()) + SESSION_TTL_SECONDS},
        separators=(",", ":"),
    ).encode("utf-8")
    encoded = _b64_encode(payload)
    sig = hmac.new(SESSION_SECRET, encoded.encode("ascii"), hashlib.sha256).digest()
    return f"{encoded}.{_b64_encode(sig)}"


def verify_session_token(token: str | None) -> int | None:
    if not token or "." not in token:
        return None
    try:
        encoded, sig_b64 = token.split(".", 1)
        expected_sig = hmac.new(
            SESSION_SECRET, encoded.encode("ascii"), hashlib.sha256
        ).digest()
        actual_sig = _b64_decode(sig_b64)
        if not hmac.compare_digest(expected_sig, actual_sig):
            return None
        payload = json.loads(_b64_decode(encoded).decode("utf-8"))
        if int(payload.get("exp", 0)) < int(time.time()):
            return None
        return int(payload["uid"])
    except Exception:
        return None


def _extract_token(request: web.Request) -> str | None:
    auth_header = request.headers.get("Authorization", "")
    if auth_header.startswith("Bearer "):
        return auth_header[7:].strip()
    return request.cookies.get(SESSION_COOKIE_NAME)


async def _require_user(request: web.Request) -> dict[str, Any]:
    token = _extract_token(request)
    user_id = verify_session_token(token)
    if user_id is None:
        raise web.HTTPUnauthorized(
            text=json.dumps({"error": "Vui lòng đăng nhập để tiếp tục."}),
            content_type="application/json",
        )
    user = await asyncio.to_thread(repo.get_user_by_id, user_id)
    if user is None:
        raise web.HTTPUnauthorized(
            text=json.dumps({"error": "Phiên đăng nhập không hợp lệ."}),
            content_type="application/json",
        )
    return user


async def _read_json(request: web.Request) -> dict[str, Any]:
    try:
        data = await request.json()
        if not isinstance(data, dict):
            raise ValueError("Payload must be a JSON object")
        return data
    except Exception as exc:
        raise web.HTTPBadRequest(
            text=json.dumps({"error": "Dữ liệu gửi lên không hợp lệ."}),
            content_type="application/json",
        ) from exc


def _set_session_cookie(response: web.Response, token: str) -> None:
    response.set_cookie(
        SESSION_COOKIE_NAME,
        token,
        max_age=SESSION_TTL_SECONDS,
        httponly=True,
        samesite="Lax",
        path="/",
    )


async def handle_index(_request: web.Request) -> web.FileResponse:
    return web.FileResponse(FRONTEND_DIR / "index.html")


async def handle_health(_request: web.Request) -> web.Response:
    return web.json_response(
        {
            "status": "ok",
            "app_name": settings.get("app", {}).get("name", "chatbot_luat_doanh_nghiep"),
            "max_query_length": MAX_QUERY_LENGTH,
        }
    )


async def handle_register(request: web.Request) -> web.Response:
    data = await _read_json(request)
    username = str(data.get("username", ""))
    password = str(data.get("password", ""))
    try:
        user = await asyncio.to_thread(repo.register_user, username, password)
    except ValueError as exc:
        return web.json_response({"error": str(exc)}, status=400)

    token = create_session_token(user["id"])
    resp = web.json_response({"user": user, "token": token}, status=201)
    _set_session_cookie(resp, token)
    return resp


async def handle_login(request: web.Request) -> web.Response:
    data = await _read_json(request)
    username = str(data.get("username", ""))
    password = str(data.get("password", ""))
    user = await asyncio.to_thread(repo.authenticate_user, username, password)
    if user is None:
        return web.json_response(
            {"error": "Tên đăng nhập hoặc mật khẩu không đúng."}, status=401
        )
    token = create_session_token(user["id"])
    resp = web.json_response({"user": user, "token": token})
    _set_session_cookie(resp, token)
    return resp


async def handle_logout(_request: web.Request) -> web.Response:
    resp = web.json_response({"ok": True})
    resp.del_cookie(SESSION_COOKIE_NAME, path="/")
    return resp


async def handle_me(request: web.Request) -> web.Response:
    user = await _require_user(request)
    return web.json_response({"user": user, "max_query_length": MAX_QUERY_LENGTH})


async def handle_list_conversations(request: web.Request) -> web.Response:
    user = await _require_user(request)
    conversations = await asyncio.to_thread(repo.list_conversations, user["id"])
    return web.json_response({"conversations": conversations})


async def handle_create_conversation(request: web.Request) -> web.Response:
    user = await _require_user(request)
    title = None
    if request.can_read_body:
        try:
            body = await request.json()
            if isinstance(body, dict) and body.get("title"):
                title = str(body["title"])
        except Exception:
            pass
    conv = await asyncio.to_thread(repo.create_conversation, user["id"], title)
    return web.json_response({"conversation": conv}, status=201)


async def handle_update_conversation(request: web.Request) -> web.Response:
    user = await _require_user(request)
    conv_id = int(request.match_info["id"])
    data = await _read_json(request)
    title = str(data.get("title", ""))
    try:
        conv = await asyncio.to_thread(
            repo.update_conversation_title, conv_id, user["id"], title
        )
    except ValueError as exc:
        return web.json_response({"error": str(exc)}, status=400)
    if conv is None:
        return web.json_response({"error": "Không tìm thấy cuộc trò chuyện."}, status=404)
    return web.json_response({"conversation": conv})


async def handle_delete_conversation(request: web.Request) -> web.Response:
    user = await _require_user(request)
    conv_id = int(request.match_info["id"])
    deleted = await asyncio.to_thread(repo.delete_conversation, conv_id, user["id"])
    if not deleted:
        return web.json_response({"error": "Không tìm thấy cuộc trò chuyện."}, status=404)
    return web.json_response({"ok": True})


async def handle_get_messages(request: web.Request) -> web.Response:
    user = await _require_user(request)
    conv_id = int(request.match_info["id"])
    messages = await asyncio.to_thread(
        repo.get_messages_with_sources, conv_id, user["id"]
    )
    if messages is None:
        return web.json_response({"error": "Không tìm thấy cuộc trò chuyện."}, status=404)
    return web.json_response({"messages": messages})


def _make_auto_title(question: str) -> str:
    clean = " ".join(question.strip().split())
    if len(clean) <= 56:
        return clean
    return clean[:53].rstrip() + "..."


def _run_rag_pipeline(question: str) -> tuple[str, list[dict[str, Any]]]:
    documents = retrieve(question)
    if not documents:
        return (
            "Tôi không tìm thấy thông tin phù hợp trong dữ liệu hiện có. Bạn có thể diễn đạt cụ thể hơn về vấn đề pháp luật doanh nghiệp cần tra cứu.",
            [],
        )

    context = "\n\n".join(
        f"[{i + 1}] {doc.text}\n (Nguồn:{doc.metadata})"
        for i, doc in enumerate(documents)
    )
    answer = generate_answer(context, question)

    sources: list[dict[str, Any]] = []
    for idx, doc in enumerate(documents, start=1):
        meta = doc.metadata if isinstance(doc.metadata, dict) else {}
        sources.append(
            {
                "chunk_id": doc.chunk_id,
                "rank": idx,
                "score": round(float(doc.score), 4),
                "document_title": meta.get("title") or meta.get("source") or f"Tài liệu #{idx}",
                "document_number": meta.get("document_number") or meta.get("source"),
                "document_type": meta.get("type"),
                "content": doc.text,
                "metadata": meta,
            }
        )
    return answer, sources


async def handle_chat(request: web.Request) -> web.Response:
    user = await _require_user(request)
    conv_id = int(request.match_info["id"])
    conv = await asyncio.to_thread(repo.get_conversation, conv_id, user["id"])
    if conv is None:
        return web.json_response({"error": "Không tìm thấy cuộc trò chuyện."}, status=404)

    data = await _read_json(request)
    question = str(data.get("question", "")).strip()
    if not question:
        return web.json_response(
            {"error": "Câu hỏi không được để trống. Vui lòng nhập câu hỏi."},
            status=400,
        )
    if len(question) > MAX_QUERY_LENGTH:
        return web.json_response(
            {
                "error": f"Câu hỏi vượt quá độ dài tối đa cho phép là {MAX_QUERY_LENGTH} ký tự."
            },
            status=400,
        )

    auto_title = None
    if conv["title"] in ("", "Cuộc trò chuyện mới"):
        auto_title = _make_auto_title(question)

    user_msg = await asyncio.to_thread(
        repo.save_user_message, conv_id, question, auto_title
    )

    try:
        answer, sources = await asyncio.to_thread(_run_rag_pipeline, question)
    except Exception as exc:
        logger.error("RAG pipeline failed: %s", exc, exc_info=True)
        answer = "Đã có lỗi xảy ra trong quá trình truy xuất thông tin. Vui lòng thử lại sau."
        sources = []

    assistant_msg = await asyncio.to_thread(
        repo.save_assistant_message_with_sources, conv_id, answer, sources
    )
    updated_conv = await asyncio.to_thread(repo.get_conversation, conv_id, user["id"])

    # Re-fetch enriched sources from DB if chunk_ids were saved so document_code/title match DB
    all_messages = await asyncio.to_thread(
        repo.get_messages_with_sources, conv_id, user["id"]
    )
    if all_messages:
        for m in reversed(all_messages):
            if m["id"] == assistant_msg["id"]:
                assistant_msg = m
                break

    return web.json_response(
        {
            "conversation": updated_conv,
            "user_message": user_msg,
            "assistant_message": assistant_msg,
        }
    )


def create_app() -> web.Application:
    app = web.Application()
    app.router.add_get("/", handle_index)
    app.router.add_get("/api/health", handle_health)
    app.router.add_post("/api/auth/register", handle_register)
    app.router.add_post("/api/auth/login", handle_login)
    app.router.add_post("/api/auth/logout", handle_logout)
    app.router.add_get("/api/auth/me", handle_me)
    app.router.add_get("/api/conversations", handle_list_conversations)
    app.router.add_post("/api/conversations", handle_create_conversation)
    app.router.add_patch(r"/api/conversations/{id:\d+}", handle_update_conversation)
    app.router.add_delete(r"/api/conversations/{id:\d+}", handle_delete_conversation)
    app.router.add_get(r"/api/conversations/{id:\d+}/messages", handle_get_messages)
    app.router.add_post(r"/api/conversations/{id:\d+}/chat", handle_chat)
    app.router.add_static("/static", FRONTEND_DIR, show_index=False)
    return app


def main() -> None:
    host = os.getenv("WEB_HOST", "127.0.0.1")
    port = int(os.getenv("WEB_PORT", "8000"))
    print(f"Starting RAG Chatbot web server at http://{host}:{port}")
    web.run_app(create_app(), host=host, port=port)


if __name__ == "__main__":
    main()
