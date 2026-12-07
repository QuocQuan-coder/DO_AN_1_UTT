from langchain_community.document_loaders import DirectoryLoader,Docx2txtLoader
from langchain_text_splitters import RecursiveCharacterTextSplitter
from langchain_ollama import OllamaEmbeddings,ChatOllama
from langchain_community.vectorstores import FAISS
from langchain_community.vectorstores.utils import DistanceStrategy
from langchain_core.prompts import ChatPromptTemplate
from langchain_core.output_parsers import StrOutputParser
from langchain_core.runnables import RunnablePassthrough
from dotenv import load_dotenv
load_dotenv()
def rag_chatbot():
    loader = DirectoryLoader(
    path=r"C:\DO_AN\Mini_project\RAG_chatbot\data\papers",
    glob="*",
    loader_cls=Docx2txtLoader,
    show_progress=True,
    use_multithreading=True,
)
    docs=loader.load()
    MARKDOWN_SEPARATORS=[
    "\n#{1,6}",
    "```\n",
    "\n\\*\\*\\*+\n",
    "\n---+\n",
    "\n___+\n",
    "\n\n",
    "\n",
    " ",
    ""
]
    text_splitter = RecursiveCharacterTextSplitter(
    chunk_size=1000,
    chunk_overlap=200,
    add_start_index=True,
    strip_whitespace=True,
    separators=MARKDOWN_SEPARATORS
)
    splits=text_splitter.split_documents(docs)

    embeddings = OllamaEmbeddings(
    model="bge-m3",
    base_url="http://localhost:11434"
)

    batch_size = 3

    vectorstore = None

    for start in range(0, len(splits), batch_size):

        batch = splits[start:start + batch_size]

        try:

            if vectorstore is None:

            # Tạo FAISS từ batch đầu tiên
                vectorstore = FAISS.from_documents(
                documents=batch,
                embedding=embeddings,
                distance_strategy=DistanceStrategy.COSINE
            )

            else:

            # Thêm các batch tiếp theo
                vectorstore.add_documents(batch)

            print(
                f"[OK] Đã xử lý "
                f"{min(start + batch_size, len(splits))}/{len(splits)} chunks"
        )

        except Exception as e:

            print(f"[ERROR] Batch bắt đầu tại chunk {start}: {e}")
            raise

    print("\nFAISS DATABASE đã tạo thành công!")

    retrieval=vectorstore.as_retriever(
        search_type="similarity",
        search_kwargs={"k":5}
)

    prompt = ChatPromptTemplate.from_messages([
    (
        "system",
        """
        Bạn là chuyên gia tư vấn về luật cho các doanh nghiệp

        NHIỆM VỤ:
        - Tư vấn về các vấn đề pháp lý liên quan đến hoạt động kinh doanh của doanh nghiệp.
        - Luôn sử dụng CONTEXT làm căn cứ trả lời.
        - Chỉ đưa ra thông tin có trong CONTEXT.
        - Không tự bịa ra luật
        QUY TẮC TRẢ LỜI:
        1. Nếu CONTEXT có thông tin liên quan đến câu hỏi,
           hãy trả lời trực tiếp thông tin đó.
        2. Không nói "không tìm thấy thông tin" nếu CONTEXT
           đã có một phần câu trả lời.
        3. không trả lời các dữ liệu khác ngoài luật
        4. Trả lời ngắn gọn, thân thiện, tự nhiên bằng tiếng Việt.
        5. Trích dẫn nguồn theo dạng [Nguồn 1], [Nguồn 2]
           khi sử dụng thông tin tương ứng.
        6. Không thêm mục "Công cụ hỗ trợ" hoặc nội dung
           không liên quan vào câu trả lời.

        CONTEXT:
        {context}

        """
    ),
    (
        "human",
        "Câu hỏi của bạn: {question}"
    )
])


    llm = ChatOllama(
        model="qwen3:1.7b",
        temperature=0.2,
        base_url="http://localhost:11434"
)
    rag_chain=(
        {"context": retrieval, "question": RunnablePassthrough()}
        |prompt
        |llm
        |StrOutputParser()
)
    while True:
        user_input=input("Nhập câu hỏi của bạn: ").strip()
        if user_input.lower()=="exit":
            print("EXITTNG...")
            break
        if not user_input:
            continue
        answer=rag_chain.invoke(user_input)
        print(answer)
if __name__ == "__main__":
    rag_chatbot()
