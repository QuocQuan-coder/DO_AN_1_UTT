from ollama import chat
response = chat(
    model="qwen3:1.7b",
    messages=[
        {
        "role":"user",
        "content":"AI là gì"
    }
    ],
    stream=False
)
print(response.message.content)