"""The shared link: nobody gets in without the password, and visitors never see each other's account."""

import io
import json
import zipfile
from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient

from app import visitors as v
from app.account.api import get_claude
from app.main import app as api
from app.server import create, extension_zip

PASSWORD = "a long test password"
URL = "https://demo.example"
REPO = Path(__file__).parents[2]


@pytest.fixture
def root(tmp_path: Path) -> Path:
    (tmp_path / "web/dist/assets").mkdir(parents=True)
    (tmp_path / "web/dist/index.html").write_text("<title>the site</title>")
    for name in ("mock-store", "extension"):
        (tmp_path / name).symlink_to(REPO / name)
    return tmp_path


@pytest.fixture
def shared(root: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[Path]:
    monkeypatch.setenv("DEMO_PASSWORD", PASSWORD)
    monkeypatch.setattr(v.visitors, "_visitors", {})
    v.visitors._used.clear()
    yield root
    v.visitors._used.clear()


def visitor(root: Path, password: str | None = PASSWORD) -> TestClient:
    client = TestClient(create(PASSWORD, URL, root), base_url=URL, follow_redirects=False)
    if password:
        client.post("/login", data={"password": password})
    return client


def test_nothing_is_shown_without_the_password(shared: Path) -> None:
    stranger = visitor(shared, password=None)
    for page in ("/", "/claims", "/store/", "/store/store.css", "/max-extension.zip", "/assets/x.js"):
        r = stranger.get(page)
        assert (r.status_code, r.headers["location"]) == (303, "/login"), page
    assert stranger.get("/api/account").status_code == 401
    assert stranger.post("/api/chat", json={"message": "hi"}).status_code == 401
    assert stranger.get("/api/docs").status_code == 401
    login = stranger.get("/login")
    assert login.status_code == 200 and "maximize" not in login.text.lower()
    assert "noindex" in login.headers["x-robots-tag"]


def test_the_recording_link_survives_signing_in(shared: Path) -> None:
    client = visitor(shared, password=None)
    assert client.get("/talk").headers["location"] == "/login?talk"
    assert client.post("/login?talk", data={"password": "nope"}).status_code == 401
    assert client.post("/login?talk", data={"password": PASSWORD}).headers["location"] == "/talk"
    assert client.get("/talk").status_code == 200


def test_a_wrong_password_or_made_up_cookie_does_not_work(shared: Path) -> None:
    client = visitor(shared, password=None)
    assert client.post("/login", data={"password": "nope"}).status_code == 401
    assert client.post("/login", data={"password": "x" * 5000}).status_code == 401
    assert not client.cookies
    for cookie in ("abc", "abc.def", ".", "", f"local.{'0' * 64}"):
        client.cookies.set(v.COOKIE, cookie)
        assert client.get("/api/account").status_code == 401, cookie


def test_visitors_do_not_share_anything(shared: Path) -> None:
    one, two = visitor(shared), visitor(shared)
    one.put("/api/account/protection/flipkart", json={"on": True})
    visit = one.post("/api/account/visits", json={"brand": "flipkart"}).json()["id"]
    one.post("/api/account/sample-order")
    assert len(one.get("/api/account").json()["orders"]) == 2
    assert len(two.get("/api/account").json()["orders"]) == 1
    assert two.get("/api/account").json()["protected"] == []
    assert two.get(f"/api/account/visits/{visit}").status_code == 404


def test_one_visitor_cannot_continue_anothers_chat(shared: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    for name in ("LIVEKIT_URL", "LIVEKIT_API_KEY", "LIVEKIT_API_SECRET"):
        monkeypatch.setenv(name, "x" * 40)
    one, two = visitor(shared), visitor(shared)
    chat = one.post("/api/voice/token", json={}).json()["conversation_id"]
    assert one.post("/api/voice/token", json={"conversation_id": chat}).status_code == 200
    assert two.post("/api/voice/token", json={"conversation_id": chat}).status_code == 404


def test_calls_run_out_for_one_visitor_and_then_for_everyone(
    shared: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    for name in ("LIVEKIT_URL", "LIVEKIT_API_KEY", "LIVEKIT_API_SECRET"):
        monkeypatch.setenv(name, "x" * 40)
    monkeypatch.setitem(v.FOR_ONE, "call", 2)
    monkeypatch.setitem(v.FOR_ALL, "call", 3)

    def call(client: TestClient) -> int:
        return client.post("/api/voice/token", json={}).status_code

    one, two = visitor(shared), visitor(shared)
    assert [call(one), call(one), call(one)] == [200, 200, 429]
    assert [call(two), call(two)] == [200, 429]


def test_messages_and_pictures_are_limited_before_anything_is_asked(
    shared: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setitem(v.FOR_ONE, "message", 0)
    monkeypatch.setitem(v.FOR_ONE, "picture", 0)
    asked: list[str] = []
    api.dependency_overrides[get_claude] = lambda: asked  # would fail if it were used
    try:
        client = visitor(shared)
        for path in ("/api/chat", "/api/chat/stream"):
            assert client.post(path, json={"message": "hi"}).status_code == 429
        picture = client.post(
            "/api/account/screenshot", content=b"png", headers={"content-type": "image/png"}
        )
        assert picture.status_code == 429
    finally:
        api.dependency_overrides.clear()


def test_the_voice_worker_speaks_for_the_visitor_on_the_call(shared: Path) -> None:
    caller = visitor(shared)
    caller.post("/api/account/sample-order")
    visitor_id = caller.cookies[v.COOKIE].split(".")[0]
    worker = visitor(shared, password=None)
    orders = worker.get("/api/account", headers=v.worker_headers(visitor_id)).json()["orders"]
    assert len(orders) == 2
    forged = {"X-Max-Visitor": visitor_id, "X-Max-Worker": "0" * 64}
    assert worker.get("/api/account", headers=forged).status_code == 401
    # Getting a route ready costs money and isn't counted, so a browser can't ask for it.
    body = {"message": "hi", "conversation_id": "x"}
    assert caller.post("/api/chat/prepare", json=body).status_code == 403


def test_the_extension_is_pointed_at_the_shared_link() -> None:
    archive = zipfile.ZipFile(io.BytesIO(extension_zip(REPO / "extension", URL)))
    text = {n: archive.read(n).decode() for n in archive.namelist() if not n.endswith(".png")}
    assert not [n for n, content in text.items() if "localhost" in content]
    manifest = json.loads(text["max-extension/manifest.json"])
    assert manifest["host_permissions"] == [f"{URL}/*"]
    assert manifest["content_scripts"][0]["matches"] == [f"{URL}/store/*"]
    assert manifest["content_scripts"][0]["exclude_matches"] == [f"{URL}/store/checkout*"]
    assert f'"{URL}/api/account"' in text["max-extension/background.js"]


def test_it_will_not_start_without_a_real_password_or_address(root: Path) -> None:
    with pytest.raises(RuntimeError, match="DEMO_PASSWORD"):
        create("short", URL, root)
    with pytest.raises(RuntimeError, match="PUBLIC_URL"):
        create(PASSWORD, "http://demo.example", root)


def test_signing_in_again_keeps_the_account_and_its_limits(shared: Path) -> None:
    client = visitor(shared)
    before = client.cookies[v.COOKIE]
    client.post("/login", data={"password": PASSWORD})
    assert client.cookies[v.COOKIE] == before


def test_a_call_is_refused_when_no_messages_are_left(shared: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    for name in ("LIVEKIT_URL", "LIVEKIT_API_KEY", "LIVEKIT_API_SECRET"):
        monkeypatch.setenv(name, "x" * 40)
    monkeypatch.setitem(v.FOR_ONE, "message", 0)
    assert visitor(shared).post("/api/voice/token", json={}).status_code == 429


def test_one_visitor_cannot_tie_up_the_server() -> None:
    book = v.Visitors()
    one, two = book.get("a"), book.get("b")
    for _ in range(v.WORKING_FOR_ONE):
        book.start_work(one)
    with pytest.raises(HTTPException) as busy:
        book.start_work(one)
    assert busy.value.status_code == 503
    with book.working(two):
        pass
    book.end_work(one)
    book.start_work(one)  # room again


def test_the_store_opens_without_its_slash(shared: Path) -> None:
    assert visitor(shared).get("/store").headers["location"] == "/store/"


def test_old_visitors_make_room_for_new_ones(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(v, "MAX_VISITORS", 2)
    book = v.Visitors()
    first = book.get("a")
    book.get("b")
    book.get("c")
    assert book.get("b") is not first and set(book._visitors) == {"b", "c"}
