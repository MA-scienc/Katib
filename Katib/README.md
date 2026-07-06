# Katib

Primary orchestrator agent for the Katib platform.

## Quick start

```powershell
# Activate virtualenv
.\.venv-win\Scripts\Activate.ps1   # Windows
# or
source .venv/bin/activate           # Linux / macOS

# Install dependencies
pip install -r requirements.txt

# Run the service
uvicorn katib.main:app --host 0.0.0.0 --port 8000 --reload
```

## Project structure

```
Katib/
  katib/                  # Service source code
    main.py               # FastAPI entry point
    config.py             # Pydantic settings
    api/                  # REST endpoints
    core/                 # Business logic (models, service)
    a2a/                  # A2A protocol layer
    utils/                # Utility modules
    prompts/              # Versioned prompt assets
  config/                 # JSON config at service root
  tests/                  # Test suite
  scripts/run.ps1         # Service launcher
  storage/                # Runtime storage (gitignored)
  pyproject.toml          # Build config and dependencies
  requirements.txt        # Pip requirements
```

## API endpoints

| Method | Path                       | Description                     |
| ------ | -------------------------- | ------------------------------- |
| GET    | `/api/health`              | Liveness probe                  |
| POST   | `/api/analyse`             | Primary analysis endpoint       |
| POST   | `/api/interact`            | Conversational interaction      |
| POST   | `/api/feedback`            | Governance issue-report          |
| GET    | `/.well-known/agent.json`  | A2A agent card                  |
| POST   | `/v1/message:send`         | A2A synchronous message         |
| POST   | `/v1/message:stream`       | A2A streaming message           |
| GET    | `/v1/tasks/{task_id}`      | A2A task retrieval              |
