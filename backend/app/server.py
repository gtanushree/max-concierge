"""The shared link: the site, the made-up store and the API on one address, behind a password.

Run: DEMO_PASSWORD=... PUBLIC_URL=https://... uvicorn app.server:app
Only for hosting. On this computer, `app.main` and the site's own dev server are simpler.
"""

import asyncio
import io
import os
import zipfile
from collections.abc import Awaitable, Callable
from pathlib import Path
from urllib.parse import parse_qs

from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, RedirectResponse, Response
from fastapi.staticfiles import StaticFiles

from .main import app as api
from .visitors import COOKIE, COOKIE_DAYS, is_password, new_cookie, visitor_id

ROOT = Path(__file__).parents[2]
MIN_PASSWORD = 12
OPEN_TO_ALL = ("/login", "/health")
TALK = "/talk"  # the site opens with the order story set up and Max ready

# Nothing here names Maximize or Max: anyone who finds the link can see this page.
LOGIN = """<!doctype html>
<html lang="en">
<meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="robots" content="noindex"><title>Private demo</title>
<style>
  body { min-height: 100vh; margin: 0; display: grid; place-items: center; background: #eef3ef; color: #1f2937; font: 17px/1.5 system-ui, sans-serif; }
  form { width: min(340px, 100% - 48px); padding: 32px; border-radius: 20px; background: #fff; }
  h1 { margin: 0 0 20px; font-size: 24px; } label { display: block; font-weight: 600; }
  input, button { width: 100%; box-sizing: border-box; margin-top: 8px; padding: 12px; border-radius: 10px; font: inherit; }
  input { border: 1px solid #8a93a1; } button { margin-top: 16px; border: 0; background: #17704a; color: #fff; font-weight: 600; cursor: pointer; }
  p { margin: 12px 0 0; color: #a33d1f; }
</style>
<form method="post"><h1>Private demo</h1>
  <label for="password">Password</label>
  <input id="password" name="password" type="password" autocomplete="current-password" required autofocus>
  <button>Open</button>PROBLEM</form>
</html>"""  # noqa: E501


def create(password: str, public_url: str, root: Path = ROOT) -> FastAPI:
    if len(password) < MIN_PASSWORD:
        raise RuntimeError(f"Set DEMO_PASSWORD to at least {MIN_PASSWORD} characters before sharing the demo")
    if not public_url.startswith("https://") and not public_url.startswith("http://localhost"):
        raise RuntimeError("Set PUBLIC_URL to the demo's https address")
    public_url = public_url.rstrip("/")
    index = root / "web/dist/index.html"
    if not index.is_file():
        raise RuntimeError("Build the site first: npm run build in web/")

    site = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)

    @site.middleware("http")
    async def gate(request: Request, call_next: Callable[[Request], Awaitable[Response]]) -> Response:
        path = request.url.path
        if path in OPEN_TO_ALL or visitor_id(request) is not None:
            response = await call_next(request)
        elif path.startswith("/api/"):
            response = JSONResponse({"detail": "Open the demo link and sign in first"}, status_code=401)
        else:
            response = RedirectResponse("/login?talk" if path == TALK else "/login", status_code=303)
        response.headers["X-Robots-Tag"] = "noindex, nofollow"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "no-referrer"  # the logos come from Maximize's own servers
        if not path.startswith("/assets/"):
            response.headers["Cache-Control"] = "no-store"
        return response

    @site.get("/health")
    async def health() -> dict[str, str]:
        return {"status": "ok"}

    @site.get("/login")
    def login_page() -> HTMLResponse:
        return HTMLResponse(LOGIN.replace("PROBLEM", ""))

    @site.post("/login")
    async def login(request: Request) -> Response:
        body = b""
        async for chunk in request.stream():
            body += chunk
            if len(body) > 2000:
                break
        attempt = parse_qs(body[:2000].decode(errors="replace")).get("password", [""])[0]
        if not is_password(attempt):
            await asyncio.sleep(1)  # slows down guessing
            return HTMLResponse(LOGIN.replace("PROBLEM", '<p role="alert">That password is wrong.</p>'), 401)
        response = RedirectResponse(TALK if "talk" in request.query_params else "/", status_code=303)
        response.set_cookie(
            COOKIE,
            # Signing in again keeps the same account and the same daily limits.
            request.cookies[COOKIE] if visitor_id(request) else new_cookie(),
            max_age=COOKIE_DAYS * 86_400,
            httponly=True,
            samesite="lax",
            secure=public_url.startswith("https://"),
        )
        return response

    @site.get("/max-extension.zip")
    def extension() -> Response:
        return Response(extension_zip(root / "extension", public_url), media_type="application/zip")

    site.mount("/api", api)

    @site.get("/store")
    def store() -> Response:
        return RedirectResponse("/store/")

    site.mount("/store", StaticFiles(directory=root / "mock-store", html=True))
    site.mount("/assets", StaticFiles(directory=root / "web/dist/assets"))

    @site.get("/{page:path}")
    def page(page: str) -> FileResponse:
        return FileResponse(index)  # the site works out which page it is from the address

    return site


def extension_zip(folder: Path, public_url: str) -> bytes:
    """The extension, pointed at this link instead of at this computer."""
    addresses = {
        "http://localhost:8000/account": f"{public_url}/api/account",
        "http://localhost:8000/*": f"{public_url}/*",
        "http://localhost:5181/": f"{public_url}/store/",
        "http://localhost:5180/": f"{public_url}/",
    }
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as archive:
        for file in sorted(folder.iterdir()):
            if file.name.startswith("."):
                continue
            content = file.read_bytes()
            if file.suffix in (".js", ".json", ".html"):
                text = content.decode()
                for local, shared in addresses.items():
                    text = text.replace(local, shared)
                content = text.encode()
            archive.writestr(f"max-extension/{file.name}", content)
    return out.getvalue()


def __getattr__(name: str) -> FastAPI:
    """`app`, made only when a server asks for it, so tests can import this file without a password."""
    if name != "app":
        raise AttributeError(name)
    return create(os.environ.get("DEMO_PASSWORD", ""), os.environ.get("PUBLIC_URL", ""))
