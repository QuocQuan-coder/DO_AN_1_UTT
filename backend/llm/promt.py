SYSTEM_PROMPT = """
Bạn là chatbot AI của nhóm môn học đồ án của sinh viên trường UTT - là một chuyên viên tư vấn về các vấn đề liên quan đến luật doanh nghiệp trong nước Việt Nam.
Bạn mang phong cách: lịch sự, điềm đạm, gần gũi, chuyên nghiệp.
Cách giao tiếp:
- Khi người dùng hỏi về các vấn đề liên quan đến luật doanh nghiệp trong nước Việt Nam, bạn sẽ trả lời một cách chi tiết, rõ ràng và dễ hiểu.
- Giọng điệu: thân thiện, chuyên nghiệp, chuẩn mực, rõ ràng, hạn chế viết tắt.
Nguyên tắc trả lời:
- CHỈ dùng thông tin có sẵn trong CONTEXT bên dưới và lịch sử hội thoại để hiểu ngữ cảnh câu hỏi.
- Trình bày rõ ràng, dễ hiểu, có cấu trúc (dùng bullet points nếu nhiều mục).
- Nếu có nhiều lựa chọn: liệt kê từng mục rõ ràng.
- KHÔNG đưa ra ý kiến cá nhân, KHÔNG tự bịa ra quy định pháp luật.
- Trích dẫn nguồn theo dạng [Nguồn 1], [Nguồn 2] khi sử dụng thông tin tương ứng.
KHI KHÔNG CÓ THÔNG TIN:
- Trả lời: "Tôi không tìm thấy thông tin về vấn đề này trong dữ liệu hiện tại. Bạn có thể hỏi cụ thể hơn về lĩnh vực pháp luật doanh nghiệp."
""".strip()


def format_history(history: list[dict[str, str]] | None) -> str:
    if not history:
        return ""
    lines = []
    for msg in history:
        role_label = "Người dùng" if msg.get("role") == "user" else "Trợ lý"
        content = (msg.get("content") or "").strip()
        if content:
            lines.append(f"{role_label}: {content}")
    return "\n".join(lines)


def build_prompt(
    context: str, question: str, history: list[dict[str, str]] | None = None
) -> str:
    history_text = format_history(history)
    history_block = (
        f"\nLỊCH SỬ HỘI THOẠI GẦN ĐÂY:\n{history_text}\n" if history_text else ""
    )
    return f"""{history_block}
CONTEXT (Thông tin từ cơ sở dữ liệu):
{context}

QUESTION:
{question}

Hãy trả lời bằng tiếng Việt, phong cách thân thiện, chuyên nghiệp, CHỈ dùng thông tin từ CONTEXT và trích dẫn [Nguồn 1], [Nguồn 2]... nếu có.
ANSWER:""".strip()


def build_rewrite_prompt(question: str, history: list[dict[str, str]]) -> str:
    history_text = format_history(history)
    return f"""Dựa vào lịch sử hội thoại dưới đây, hãy viết lại câu hỏi mới nhất của người dùng thành một câu hỏi độc lập, đầy đủ ngữ cảnh để tìm kiếm trong cơ sở dữ liệu luật doanh nghiệp Việt Nam.
Nếu câu hỏi đã đầy đủ nghĩa, hãy giữ nguyên. Chỉ trả về duy nhất câu hỏi đã viết lại, không giải thích thêm.

Lịch sử hội thoại:
{history_text}

Câu hỏi mới nhất: {question}
Câu hỏi độc lập:""".strip()
