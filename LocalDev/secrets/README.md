# LocalDev Secrets (CSI Simulation)

This directory simulates Container Secret Interface (CSI) mounted secrets for local development.

## Purpose

- **Production**: Secrets will be mounted at `/mnt/secrets/` by the container runtime.
- **LocalDev**: Secrets are read from `LocalDev/secrets/` to match production behavior without using environment variables for sensitive data.
- **Non-sensitive config**: Regular configuration, endpoints, and feature flags stay in `LocalDev/local-dev.env`.

## Security Benefits

Avoids environment variable security smells:

- No secrets in `.env` files that could be accidentally committed.
- No secrets visible in process listings or `printenv`.
- No secrets leaked via logging or error traces.
- Matches the production security model exactly.

---

# Setup Instructions

## 1. Create Secret Files

Manually create text files in this directory with secret values. **Do not add newlines or quotes.**

```powershell
# Example: Create secret files (one value per file, no quotes)
cd LocalDev\secrets

# Gemini API Key (Primary STT/Transcription)
Set-Content -NoNewline -Path gemini-api-key -Value "your-gemini-api-key"

# OpenAI API Key (Alternative STT)
Set-Content -NoNewline -Path openai-api-key -Value "your-openai-api-key"

# ElevenLabs API Key (Alternative STT)
Set-Content -NoNewline -Path elevenlabs-api-key -Value "your-elevenlabs-api-key"
```

---

## 2. File Naming Convention

**Secret file names must use kebab-case** (lowercase with hyphens). This matches standard container secret naming conventions.

| Service | Secret File Name | Description |
|----------|----------|----------|
| Katib | `gemini-api-key` | Google Gemini API Key |
| Katib | `openai-api-key` | OpenAI API Key |
| Katib | `elevenlabs-api-key` | ElevenLabs API Key |

---

## 3. File Format

- **Plain text**: One secret value per file.
- **No newlines**: Ensure there are no trailing newlines (e.g., use `Set-Content -NoNewline` in PowerShell).
- **Encoding**: UTF-8 without BOM.
- **Permissions**: Readable by your user account.

---

## 4. How It Works

The secret reading utility (to be implemented in `common/config.py`) will check for secrets in this order:

1. **Production**: `/mnt/secrets/<secret-name>`
2. **LocalDev**: `<repo-root>/LocalDev/secrets/<secret-name>`

**Zero code changes between environments** — the same file-based loading logic works everywhere.

---

# Security Notes

## Safe Practices

- **Git Ignored**: The `LocalDev/secrets/` directory is excluded via the repo root `.gitignore`.
- **Local Only**: Secret files never leave your workstation.
- **No Env Vars**: Secrets are not exposed in the process environment.

## Important

- **Never commit secret files**: The `.gitignore` at the repository root explicitly ignores `LocalDev/secrets/*` (with an exception for this `README.md`).
- **Use real values**: Do not use placeholder values in your active local secret files; the application will fail to authenticate with external APIs.

---

# Troubleshooting

## Error: "Secret not found" or Authentication Failed

**Solution:**

1. Check that the file exists and has the exact kebab-case name (e.g., `gemini-api-key`, not `GEMINI_API_KEY`).
2. Verify the file contents have no trailing newlines.
3. Ensure the file is saved in the `LocalDev/secrets/` directory.
