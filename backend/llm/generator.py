import logging
import time
import ollama
from backend.core.load_setting import load_settings
from backend.llm.promt import build_prompt

settings=load_settings()
logger=logging.getLogger("llm")
LLM_CONFIG=settings["llm"]
MODEL_PROVIDE=LLM_CONFIG.get("model_provide","ollama")
MODEL_NAME=LLM_CONFIG.get("model_name","bge-m3")
MODEL_BASE_URL=LLM_CONFIG.get("model_base_url","http://localhost:11434")
MODEL_TEMPERATURE=LLM_CONFIG.get("model_temperature",0.2)
MODEL_MAX_TOKENS=LLM_CONFIG.get("model_max_tokens",1024)
MODEL_TIMEOUT=LLM_CONFIG.get("model_timeout",60)

def generate_answer(context:str,question:str)->str:
    if not context or not context.strip():
        logger.warning(f"Received empty context for answer generation")
        return "Dữ liệu ngữ cảnh không được để trống"
    if not question or not question.strip():
        logger.warning(f"Received empty question for answer generation")
        return "Câu hỏi không được để trống"
    promt=build_prompt(context,question)
    start=time.time()

    try:
        if MODEL_PROVIDE=="ollama":
            engine=ollama.Client(host=MODEL_BASE_URL,timeout=MODEL_TIMEOUT)
            response=engine.chat(
                model=MODEL_NAME,
                messages={"role":"system","context":promt},
                options={
                    "temperature":MODEL_TEMPERATURE,
                    "max_tokens":MODEL_MAX_TOKENS
                }
            )
            answer=response["message"]["content"].strip()
        else:
            logger.error(f"Unsupported model provider:{MODEL_PROVIDE}")
            return "Nhà cung cấp mô hình không được hỗ trợ"
        logger.info(f"Answer generation completed successfully")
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
        logger.error(f"Error during answer generation:{e}",exc_info=True)
        return "Đã có lỗi xảy ra trong quá trình tạo câu trả lời"