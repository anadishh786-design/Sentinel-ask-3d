from fastapi import FastAPI
from fastapi.responses import HTMLResponse

app = FastAPI(title="Sentinel Ask 3D")


@app.get("/", response_class=HTMLResponse)
async def home() -> str:
    return """<!doctype html>
<html lang="en">
  <head>
    <meta charset="utf-8">
    <meta name="viewport" content="width=device-width, initial-scale=1">
    <title>Sentinel Ask 3D</title>
  </head>
  <body>
    <h1>Sentinel Ask 3D</h1>
  </body>
</html>"""


@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}
