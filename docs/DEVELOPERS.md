# Developer Onboarding Guide

Welcome to the Katib project! This guide will help you set up your local development environment.

## 1. Clone the Repository

First, clone the repository to your local machine:

```powershell
git clone <repository_url>
cd Katib
```

## 2. Create a Virtual Environment

We use Python 3.13 for this project. To create a local virtual environment named `.venv-win`, run the following command from the root of the repository:

```powershell
py -3.13 -m venv .venv-win
```

*Note: If you are not on Windows, you can use `python3.13 -m venv .venv`.*

## 3. Activate the Virtual Environment

Before installing dependencies or running the application, you must activate the virtual environment.

**On Windows (PowerShell):**
```powershell
.\.venv-win\Scripts\Activate.ps1
```

*(You should see `(.venv-win)` appear in your command prompt.)*

## 4. Install Dependencies

Once the virtual environment is activated, install the required dependencies for the Katib service:

```powershell
pip install --upgrade pip
pip install -r Katib\requirements.txt
```

## Next Steps

- For details on the project's architecture and layout, see [CODE_STRUCTURE.md](CODE_STRUCTURE.md).
- To run the Katib service locally, refer to the [Katib README](../Katib/README.md).
