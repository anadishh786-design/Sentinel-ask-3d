# Sentinel Ask 3D

A minimal FastAPI starter app for the Sentinel Ask 3D project.

## Requirements

- Python 3.10 or newer
- Git

## Set up and run

Clone the repository and enter the project folder:

```powershell
git clone <repository-url>
cd sentinel-ask-3d
```

Create a virtual environment on Windows:

```powershell
py -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m uvicorn app:app --reload
```

On macOS or Linux, use:

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m uvicorn app:app --reload
```

Open [http://127.0.0.1:8000/](http://127.0.0.1:8000/) for the home page and
[http://127.0.0.1:8000/health](http://127.0.0.1:8000/health) for the health
check. The health endpoint responds with `{"status":"ok"}`.

Stop the server with `Ctrl+C`. When finished, leave the virtual environment with
`deactivate`.
