import httpx
import asyncio

async def test():
    async with httpx.AsyncClient() as client:
        with open("C:/Users/ahtes/Projects/Katib/Katib/katib/prompts/transcription_prompt.v1.md", "rb") as f:
            files = {"file": f}
            response = await client.post("http://localhost:8000/api/analyse", files=files, timeout=5)
            print(response.status_code)
            print(response.text)

asyncio.run(test())
