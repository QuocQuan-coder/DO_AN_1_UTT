import inspect
import logging
import time
import ollama
from backend.core.load_setting import load_settings
from backend.llm.promt import (
    SYSTEM_PROMPT,
    build_prompt,
    build_rewrite_prompt,
)

settings = load_settings()
logger = logging.getLogger("llm")
LLM_CONFIG = settings["llm"]
MODEL_PROVIDE = LLM_CONFIG.get("provider", "ollama")
MODEL_NAME = LLM_CONFIG.get("model_name", "qwen3:1.7b")
MODEL_BASE_URL = LLM_CONFIG.get("base_url", "http://localhost:11434")
MODEL_TEMPERATURE = LLM_CONFIG.get("temperature", 0.2)
MODEL_MAX_TOKENS = LLM_CONFIG.get("max_tokens", 1024)
MODEL_TIMEOUT = LLM_CONFIG.get("timeout", 60)

_client: ollama.Client | None = None


def get_ollama_client() -> ollama.Client:
    global _client
    if _client is None:
        _client = ollama.Client(host=MODEL_BASE_URL, timeout=MODEL_TIMEOUT)
    return _client


def _chat_with_think_disabled(
    engine: ollama.Client,
    messages: list[dict[str, str]],
    options: dict,
) -> dict:
    kwargs: dict = {
        "model": MODEL_NAME,
        "messages": messages,
        "options": options,
    }
    if "think" in inspect.signature(engine.chat).parameters:
        kwargs["think"] = False
    return engine.chat(**kwargs)


def _extract_clean_content(response: dict) -> str:
    msg = response.get("message", {}) if isinstance(response, dict) else getattr(response, "message", {})
    content = (msg.get("content") if isinstance(msg, dict) else getattr(msg, "content", "")) or ""
    content = content.strip()
    if "</think>" in content:
        content = content.split("</think>")[-1].strip()
    if content.startswith("<think>"):
        # Unclosed <think> block (model ran out of tokens while thinking)
        content = ""
    return content


def rewrite_query_with_history(
    question: str, history: list[dict[str, str]] | None = None
) -> str:
    """Rewrite a follow-up question into a standalone search query using chat history."""
    if not history or not question or not question.strip():
        return question
    if MODEL_PROVIDE != "ollama":
        return question

    prompt = build_rewrite_prompt(question, history)
    try:
        engine = get_ollama_client()
        response = _chat_with_think_disabled(
            engine,
            messages=[{"role": "user", "content": prompt}],
            options={"temperature": 0.0, "num_predict": 128},
        )
        rewritten = _extract_clean_content(response)
        if rewritten and len(rewritten) <= 500:
            logger.info("Rewrote follow-up query: '%s' -> '%s'", question, rewritten)
            return rewritten
    except Exception as exc:
        logger.warning("Query rewrite failed, falling back to original query: %s", exc)
    return question


def generate_answer(
    context: str,
    question: str,
    history: list[dict[str, str]] | None = None,
) -> str:
    if not context or not context.strip():
        logger.warning("Received empty context for answer generation")
        return "Dữ liệu ngữ cảnh không được để trống"
    if not question or not question.strip():
        logger.warning("Received empty question for answer generation")
        return "Câu hỏi không được để trống"
    prompt = build_prompt(context, question, history=history)
    start = time.time()

    try:
        if MODEL_PROVIDE == "ollama":
            engine = get_ollama_client()
            response = _chat_with_think_disabled(
                engine,
                messages=[
                    {"role": "system", "content": SYSTEM_PROMPT},
                    {"role": "user", "content": prompt},
                ],
                options={
                    "temperature": MODEL_TEMPERATURE,
                    "num_predict": MODEL_MAX_TOKENS,
                },
            )
            answer = _extract_clean_content(response)
            if not answer:
                logger.warning("Ollama returned empty content: %s", response)
                return "Xin lỗi, mô hình chưa tạo được câu trả lời hoàn chỉnh. Vui lòng thử lại hoặc tăng max_tokens trong cấu hình."
        else:
            logger.error(f"Unsupported model provider:{MODEL_PROVIDE}")
            return "Nhà cung cấp mô hình không được hỗ trợ"
        logger.info("Answer generation completed successfully")
        logger.info(f"Time taken for answer generation: {time.time()-start:.2f} seconds")
        return answer
    except ollama.ResponseError as e:
        logger.error(f"Ollama API error:{e}")
        return "Xin lỗi mô hình ngôn ngữ đang có vấn đề,Vui lòng thử lại sau"
    except ollama.RequestError as e:
        logger.error(f"Cannot connect to Ollama: {e}")
        return "Không thể kết nối đến dịch vụ AI,Vui lòng kiểm tra lại cấu hình"
    except TimeoutError:
        logger.error(f"Ollama request timeout after {MODEL_TIMEOUT} seconds.")
        return "Xin lỗi, đã xảy ra lỗi khi tạo câu trả lời. Vui lòng thử lại sau."
    except Exception as e:
        logger.error(f"Error during answer generation:{e}", exc_info=True)
        return "Đã có lỗi xảy ra trong quá trình tạo câu trả lời"
