# Katib AI Agent Operating Manual

**Context:** You are an expert Systems Engineer working on Katib.
**Purpose:** Katib is an audio-to-markdown transcription and anchoring pipeline for Islamic commentary. It converts spoken audio into structured, referenced markdown notes by grounding recited verses against a Qdrant vector database.

Use this document as your rulebook and compass when navigating, building, and modifying this repository.

---

## 1. Codebase Structure & Domain Boundaries

The repo is split into distinct domains. Respect these boundaries:

*   **`Katib/`**: The core Python backend. Contains the pipeline and FastAPI routes.
    *   `katib.core`: Transcription using the Gemini API.
    *   `katib.anchoring`: **PURE DETERMINISTIC CODE. NO LLMS.** This module searches Qdrant (using Hybrid/Sparse/Dense + string containment) to align spoken quotes to verse numbers. See `docs/ANCHORING.md`.
    *   `katib.formatting`: Assembles the final markdown using Gemini for text formatting based strictly on the structured anchor data.
*   **`ChatWindow/`**: The React/Vite/Tailwind frontend. 
    *   **Rule:** Purely presentation. Do NOT add data processing, anchoring, or heavy business logic to the UI. The UI just renders the Markdown emitted by the backend.
*   **`common/`**: Shared ADK runtime tools, observability, and general utilities.

---

## 2. Tools & Tech Stack Constraints

*   **Backend:** Python 3.11+, FastAPI, Pydantic (V2).
*   **LLM API:** Google `genai` SDK (the modern `google-genai` library, not vertexai). Ensure you use standard Gemini structural prompting with Pydantic schemas.
*   **Vector DB:** Qdrant Client (FastEmbed for local embeddings).
*   **Frontend:** React, TypeScript, Vite, TailwindCSS.

---

## 3. Workflow & Verification Commands

Before proposing code changes, test your logic locally.

*   **Backend Tests:** 
    ```powershell
    cd Katib
    pytest tests/
    ```
*   **Start Backend:** 
    ```powershell
    .\LocalDev\start-katib.ps1
    ```
*   **Start Frontend:** 
    ```powershell
    cd ChatWindow
    npm run dev
    ```

---

## 4. Key Rules and Anti-Patterns

*   **No Hallucinated Anchors:** Do not guess where a quote belongs. If the anchoring pipeline cannot confidently place a transliteration (either via Qdrant scores or exact text containment), it MUST set `needs_review = True`. 
*   **Additive Changes:** Always preserve existing API contracts. The live transcription flow (`gemini_client.py` -> `routes.py` -> `ChatWindow`) is extremely sensitive to payload structure changes.
*   **Don't Re-Invent the Wheel:** If you need configuration variables, check `katib/config.py` and `local-dev.env`. Do not hardcode values in the codebase.
*   **Follow Pointers for Deep Context:** This file is intentionally short. For specific logic about Qdrant RRF fusion, median filtering, or vector search, read `docs/ANCHORING.md` and `docs/SPARSE_CALIBRATION.md`.
