import httpx
import asyncio

async def test():
    async with httpx.AsyncClient() as client:
        # We can just send transcription_prompt.v1.md as dummy audio
        with open("C:/Users/ahtes/Projects/Katib/Katib/katib/prompts/transcription_prompt.v1.md", "rb") as f:
            files = {"file": ("dummy.mp3", f, "audio/mpeg")}
            response = await client.post("http://localhost:8000/api/notes", files=files, timeout=60.0)
            print("Status code:", response.status_code)
            print("Response:", response.text)

asyncio.run(test())
