# Sentinel Ask 3D

A minimal FastAPI starter app for the Sentinel Ask 3D project.

## Requirements

- Python 3.11 or newer
- Git

## Set up and run

Clone the repository and enter the project folder:

```powershell
git clone https://github.com/anadishh786-design/Sentinel-ask-3d.git sentinel-ask-3d
cd sentinel-ask-3d
```

Create a virtual environment on Windows:

```powershell
py -3.11 -m venv .venv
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

Stop the server with `Ctrl+C`. On Windows, the commands above use the virtual
environment's Python directly, so no activation or deactivation step is needed.
On macOS or Linux, run `deactivate` when finished.

## Day 05: reference registry

Initialize a local SQLite reference registry:

```powershell
.\\.venv\\Scripts\\python.exe -c "from reference_registry import initialize_database; initialize_database('demo.sqlite')"
```

Validate the Day 06 synthetic Dubai and US Medicare reference packs:

```powershell
.\.venv\Scripts\python.exe -c "from reference_registry import load_pack; print(load_pack('fixtures/references/dubai_v1.json')['pack_id'])"
.\.venv\Scripts\python.exe -c "from reference_registry import load_pack; print(load_pack('fixtures/references/us_v1.json')['pack_id'])"
```

Keep `demo.sqlite` and local databases out of the commit. Run the registry and
existing fixture tests with:

```powershell
.\\.venv\\Scripts\\python.exe -m unittest discover -s tests -v
```
