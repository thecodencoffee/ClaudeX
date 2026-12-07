from __future__ import annotations

import json
import threading
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

import app as claudex


@pytest.fixture
def client(tmp_path, monkeypatch):
    data_dir = tmp_path / "data"
    data_dir.mkdir()
    env_file = tmp_path / ".env"
    env_file.write_text("", encoding="utf-8")
    monkeypatch.setattr(claudex, "DATA", data_dir)
    monkeypatch.setattr(claudex, "DB_FILE", data_dir / "claudex.sqlite3")
    monkeypatch.setattr(claudex, "ENV_FILE", env_file)
    monkeypatch.setenv("CLAUDEX_ACCESS_TOKEN", "t" * 40)
    for key in (
        "NVIDIA_API_KEY",
        "NVIDIA_MODEL",
        "NVIDIA_REASONING_EFFORT",
        "AUTO_THINK",
        "AUTO_MEMORY",
        "COUNCIL_REVIEWER_LOGIC_MODEL",
        "COUNCIL_REVIEWER_SYSTEMS_MODEL",
    ):
        monkeypatch.delenv(key, raising=False)
    with TestClient(
        claudex.app, base_url="http://localhost", client=("127.0.0.1", 50000)
    ) as test_client:
        test_client.headers.update({"Authorization": "Bearer " + "t" * 40})
        yield test_client


def test_config_separates_model_names_descriptions_and_effort_options(client):
    response = client.get("/api/config")
    assert response.status_code == 200
    config = response.json()
    model = config["models"][claudex.DEFAULT_MODEL]
    assert model["name"] == "Nemotron 3.5 Lightning"
    assert "Fast responses" in model["description"]
    assert model["efforts"] == ["Low", "Medium", "High", "Extra", "Max"]
    assert config["effort"] == "Medium"


def test_cloud_environment_value_wins_over_legacy_alias(monkeypatch, caplog):
    monkeypatch.setattr(claudex, "_legacy_aliases_logged", set())
    monkeypatch.setenv("CLOUD_ACCESS_TOKEN", "new-token")
    monkeypatch.setenv("CLAUDEX_ACCESS_TOKEN", "old-token")
    assert claudex.get_env("CLOUD_ACCESS_TOKEN") == "new-token"
    assert "Legacy environment alias" not in caplog.text


def test_legacy_only_environment_value_works_and_logs_once(monkeypatch, caplog):
    monkeypatch.setattr(claudex, "_legacy_aliases_logged", set())
    monkeypatch.delenv("CLOUD_BASE_URL", raising=False)
    monkeypatch.setenv("CLAUDEX_BASE_URL", "http://localhost:11434/v1")
    assert claudex.get_env("CLOUD_BASE_URL") == "http://localhost:11434/v1"
    assert claudex.get_env("CLOUD_BASE_URL") == "http://localhost:11434/v1"
    assert caplog.text.count("Legacy environment alias CLAUDEX_BASE_URL") == 1
    assert "localhost:11434" not in caplog.text


def test_assistant_identity_and_configured_model_are_explicit(client):
    conversation = client.post("/api/conversations").json()["id"]
    messages = claudex.build_context(
        conversation,
        "What model powers you?",
        auto_think=False,
        model="configured/vendor-model",
    )
    system = messages[0]["content"]
    assert "You are CLOUD" in system
    assert "not a human" in system
    assert "Never claim to be human, Claude, or made by Anthropic" in system
    assert "Selected model ID: configured/vendor-model" in system
    assert "say that you are unsure" in system


@pytest.mark.parametrize(
    ("model", "effort", "expected"),
    [
        (
            "nvidia/nemotron-3.5-lightning-30b-a3b",
            "Low",
            {"extra_body": {"reasoning_budget": 2048}},
        ),
        (
            "nvidia/nemotron-3.5-lightning-30b-a3b",
            "Max",
            {"extra_body": {"reasoning_budget": 32768}},
        ),
        ("nvidia/nemotron-3-ultra-550b-a55b", "Off", {"reasoning_effort": "none"}),
        ("nvidia/nemotron-3-ultra-550b-a55b", "Medium", {"reasoning_effort": "medium"}),
        ("nvidia/nemotron-3.5-super-vl-120b-a12b", "Low", {"reasoning_effort": "low"}),
        (
            "nvidia/nemotron-3.5-bolt-e4b",
            "On",
            {"extra_body": {"chat_template_kwargs": {"enable_thinking": True}}},
        ),
        (
            "nvidia/nemotron-3.5-bolt-e4b",
            "Off",
            {"extra_body": {"chat_template_kwargs": {"enable_thinking": False}}},
        ),
    ],
)
def test_effort_maps_to_documented_nvidia_parameters(model, effort, expected):
    assert claudex.reasoning_parameters(model, effort) == expected


def test_settings_persist_valid_model_effort_and_reject_unsupported_effort(client):
    model = "nvidia/nemotron-3-ultra-550b-a55b"
    valid = client.post("/api/settings", json={"model": model, "effort": "High"})
    assert valid.status_code == 200
    assert valid.json()["effort"] == "High"
    assert client.get("/api/config").json()["effort"] == "High"

    invalid = client.post("/api/settings", json={"model": model, "effort": "Extra"})
    assert invalid.status_code == 400
    assert "not supported" in invalid.json()["detail"]


def test_selected_effort_reaches_single_final_inference_call(client, monkeypatch):
    model = "nvidia/nemotron-3.5-lightning-30b-a3b"
    saved = client.post("/api/settings", json={"model": model, "effort": "Extra"})
    assert saved.status_code == 200
    monkeypatch.setenv("NVIDIA_API_KEY", "nvapi-test-key-which-is-not-real")
    conversation = client.post("/api/conversations").json()["id"]
    calls = []

    def create(**kwargs):
        calls.append(kwargs)
        delta = SimpleNamespace(content="Grounded test response.", tool_calls=None)
        return iter([SimpleNamespace(choices=[SimpleNamespace(delta=delta)])])

    fake_client = SimpleNamespace(
        chat=SimpleNamespace(completions=SimpleNamespace(create=create))
    )
    monkeypatch.setattr(claudex, "nvidia_client", lambda: fake_client)
    response = client.post(
        "/api/chat",
        json={
            "conversation_id": conversation,
            "message": "Explain the test.",
            "auto_think": False,
            "auto_memory": False,
        },
    )
    assert response.status_code == 200
    assert "Grounded test response." in response.text
    assert len(calls) == 1
    assert calls[0]["extra_body"]["reasoning_budget"] == 24576
    assert calls[0]["stream"] is True


def test_composer_has_live_model_effort_menus_and_typed_send_state():
    html = (claudex.STATIC / "index.html").read_text(encoding="utf-8")
    script = (claudex.STATIC / "app.js").read_text(encoding="utf-8")
    assert 'id="modelPicker"' in html
    assert 'id="effortPicker"' in html
    assert 'id="modelEffortLabel"' in html
    assert '<svg viewBox="0 0 20 20"' in html
    assert '<svg viewBox="0 0 24 24"' in html
    assert "setSelectedEffort" in script
    assert "updateSendState" in script
    assert "model-option-description" in script


def test_plus_menu_is_upload_only_and_files_are_attached_to_model_context(
    client, monkeypatch
):
    html = (claudex.STATIC / "index.html").read_text(encoding="utf-8")
    assert 'id="uploadFiles"' in html
    assert html.count('id="uploadFiles"') == 1
    assert 'id="fileInput" type="file" hidden multiple' in html

    conversation = client.post("/api/conversations").json()["id"]
    uploaded = client.post(
        f"/api/conversations/{conversation}/attachments",
        files=[
            (
                "files",
                (
                    "notes.md",
                    b"# Project\n\nThe launch date is 12 June.",
                    "text/markdown",
                ),
            )
        ],
    )
    assert uploaded.status_code == 200
    attachment = uploaded.json()["attachments"][0]
    assert attachment["filename"] == "notes.md"

    monkeypatch.setenv("NVIDIA_API_KEY", "nvapi-test-key-which-is-not-real")
    captured = []

    def create(**kwargs):
        captured.append(kwargs)
        delta = SimpleNamespace(content="The file says 12 June.", tool_calls=None)
        return iter([SimpleNamespace(choices=[SimpleNamespace(delta=delta)])])

    fake_client = SimpleNamespace(
        chat=SimpleNamespace(completions=SimpleNamespace(create=create))
    )
    monkeypatch.setattr(claudex, "nvidia_client", lambda: fake_client)
    response = client.post(
        "/api/chat",
        json={
            "conversation_id": conversation,
            "message": "When is launch?",
            "attachment_ids": [attachment["id"]],
            "auto_think": False,
            "auto_memory": False,
        },
    )
    assert response.status_code == 200
    assert "The file says 12 June." in response.text
    user_turn = next(
        message for message in captured[0]["messages"] if message["role"] == "user"
    )
    assert "[Attached file: notes.md]" in user_turn["content"]
    assert "The launch date is 12 June." in user_turn["content"]


def test_upload_rejects_unsupported_files(client):
    conversation = client.post("/api/conversations").json()["id"]
    response = client.post(
        f"/api/conversations/{conversation}/attachments",
        files=[
            (
                "files",
                (
                    "archive.exe",
                    b"not a supported document",
                    "application/octet-stream",
                ),
            )
        ],
    )
    assert response.status_code == 415
    assert "Unsupported file type" in response.json()["detail"]


def test_pdf_tool_creates_downloadable_formatted_pdf(client):
    from io import BytesIO

    from pypdf import PdfReader

    conversation = client.post("/api/conversations").json()["id"]
    _, summary = claudex.run_tool(
        "create_pdf",
        {
            "title": "Launch Brief",
            "content": "## Key dates\n\n- **Launch:** 12 June\n- Review $x^2$ before release.",
        },
        conversation_id=conversation,
    )
    response = client.get(summary["download_url"])
    assert response.status_code == 200
    assert response.headers["content-type"] == "application/pdf"
    reader = PdfReader(BytesIO(response.content))
    text = "\n".join(page.extract_text() or "" for page in reader.pages)
    assert "Launch Brief" in text
    assert "Key dates" in text
    assert "Launch:" in text
    assert "12 June" in text
    assert reader.pages[0]["/Resources"].get("/XObject")


def _council_chat(client, monkeypatch, reviewer_fn):
    monkeypatch.setenv("NVIDIA_API_KEY", "nvapi-test-key-which-is-not-real")
    conversation = client.post("/api/conversations").json()["id"]
    lead_calls = []

    def create(**kwargs):
        lead_calls.append(kwargs)
        delta = SimpleNamespace(content="Synthesized test answer.", tool_calls=None)
        return iter([SimpleNamespace(choices=[SimpleNamespace(delta=delta)])])

    monkeypatch.setattr(
        claudex,
        "nvidia_client",
        lambda: SimpleNamespace(
            chat=SimpleNamespace(completions=SimpleNamespace(create=create))
        ),
    )
    monkeypatch.setattr(claudex, "run_council_reviewer", reviewer_fn)
    response = client.post(
        "/api/chat",
        json={
            "conversation_id": conversation,
            "message": "Design a reliable file indexer.",
            "auto_think": True,
            "auto_memory": False,
            "council_mode": True,
        },
    )
    events = [
        json.loads(line[6:])
        for line in response.text.splitlines()
        if line.startswith("data: {")
    ]
    first_lead = next(call for call in lead_calls if call.get("stream"))
    return response, events, first_lead["messages"]


def test_council_runs_both_reviewers_in_parallel_and_synthesizes_consensus(
    client, monkeypatch
):
    barrier = threading.Barrier(2, timeout=3)

    def review(model, role, context):
        barrier.wait()
        return json.dumps(
            {
                "proposed_approach": "Index files by normalized path.",
                "key_assumptions": ["The index is local."],
                "blind_spots": ["Symlinks need a policy."],
                "checks": ["Test duplicate paths."],
            }
        )

    response, events, messages = _council_chat(client, monkeypatch, review)
    assert response.status_code == 200
    assert "Synthesized test answer." in response.text
    assert (
        len(
            [
                event
                for event in events
                if event["type"] == "council_reviewer" and event["status"] == "complete"
            ]
        )
        == 2
    )
    system = messages[0]["content"]
    assert "COUNCIL REVIEW BRIEFS" in system
    assert "Index files by normalized path." in system
    assert "not evidence" in system.lower()


def test_council_passes_disagreement_to_lead_for_resolution(client, monkeypatch):
    def review(model, role, context):
        approach = (
            "Use SQLite transactions." if role == "logic" else "Use append-only JSONL."
        )
        return json.dumps(
            {
                "proposed_approach": approach,
                "key_assumptions": [],
                "blind_spots": [],
                "checks": [],
            }
        )

    response, events, messages = _council_chat(client, monkeypatch, review)
    assert response.status_code == 200
    assert "Use SQLite transactions." in messages[0]["content"]
    assert "Use append-only JSONL." in messages[0]["content"]
    assert "disagreements" in messages[0]["content"].lower()
    assert (
        next(event for event in events if event["type"] == "council_complete")[
            "partial"
        ]
        is False
    )


def test_council_degrades_cleanly_when_reviewer_endpoint_is_unavailable(
    client, monkeypatch
):
    class EndpointUnavailable(Exception):
        status_code = 403

    def review(model, role, context):
        if role == "logic":
            raise EndpointUnavailable("not enabled for test key")
        return json.dumps(
            {
                "proposed_approach": "Proceed with bounded batches.",
                "key_assumptions": [],
                "blind_spots": [],
                "checks": [],
            }
        )

    response, events, messages = _council_chat(client, monkeypatch, review)
    assert response.status_code == 200
    failed = next(
        event
        for event in events
        if event["type"] == "council_reviewer" and event["status"] == "unavailable"
    )
    assert "HTTP 403" in failed["summary"]
    complete = next(event for event in events if event["type"] == "council_complete")
    assert complete["partial"] is True and complete["completed"] == 1
    assert "PARTIAL COUNCIL" in messages[0]["content"]
    assert "Proceed with bounded batches." in messages[0]["content"]


def test_composer_exposes_council_mode_without_replacing_effort_picker():
    html = (claudex.STATIC / "index.html").read_text(encoding="utf-8")
    script = (claudex.STATIC / "app.js").read_text(encoding="utf-8")
    assert 'id="councilMode"' in html
    assert "council_mode:councilMode" in script
    assert 'id="effortPicker"' in html
    assert "COUNCIL REVIEW BRIEFS" not in script


def test_council_reviewer_models_are_configurable_and_timeout_is_reported(
    client, monkeypatch
):
    monkeypatch.setenv(
        "COUNCIL_REVIEWER_LOGIC_MODEL", "qwen/qwen3-next-80b-a3b-thinking"
    )
    monkeypatch.setenv("COUNCIL_REVIEWER_SYSTEMS_MODEL", "qwen/qwen3.5-122b-a10b")
    config = client.get("/api/config").json()
    assert [reviewer["model"] for reviewer in config["council_reviewers"]] == [
        "qwen/qwen3-next-80b-a3b-thinking",
        "qwen/qwen3.5-122b-a10b",
    ]
    status, explanation = claudex._council_error_status(
        TimeoutError("request timed out")
    )
    assert status == "timeout"
    assert "timed out" in explanation


def test_lightning_reasoning_budget_uses_supported_sdk_extra_body():
    import httpx
    from openai import OpenAI

    captured = {}

    def handle(request):
        captured.update(json.loads(request.content))
        return httpx.Response(
            200,
            json={
                "id": "chatcmpl-test",
                "object": "chat.completion",
                "created": 0,
                "model": "nvidia/nemotron-3.5-lightning-30b-a3b",
                "choices": [
                    {
                        "index": 0,
                        "message": {"role": "assistant", "content": "ok"},
                        "finish_reason": "stop",
                    }
                ],
            },
        )

    transport = httpx.MockTransport(handle)
    with httpx.Client(transport=transport) as http_client:
        client = OpenAI(
            api_key="nvapi-test-key",
            base_url=claudex.NVIDIA_BASE_URL,
            http_client=http_client,
        )
        client.chat.completions.create(
            model="nvidia/nemotron-3.5-lightning-30b-a3b",
            messages=[{"role": "user", "content": "test"}],
            **claudex.reasoning_parameters(
                "nvidia/nemotron-3.5-lightning-30b-a3b", "High"
            ),
        )
    assert captured["reasoning_budget"] == 16384


def test_remote_auth_requires_token_even_when_proxy_appears_local(client, monkeypatch):
    token = "a" * 40
    monkeypatch.setenv("CLAUDEX_ACCESS_TOKEN", token)
    no_token = client.get("/api/config")
    assert no_token.status_code == 401
    valid = client.get("/api/config", headers={"Authorization": f"Bearer {token}"})
    assert valid.status_code == 200


def test_remote_auth_does_not_treat_testclient_as_production_local(client, monkeypatch):
    monkeypatch.delenv("CLAUDEX_ACCESS_TOKEN", raising=False)
    response = client.get("/api/config", headers={"host": "testclient"})
    assert response.status_code == 400


def test_remote_client_is_denied_when_token_is_unset(monkeypatch):
    from fastapi.testclient import TestClient

    monkeypatch.delenv("CLAUDEX_ACCESS_TOKEN", raising=False)
    with TestClient(
        claudex.app, base_url="http://localhost", client=("203.0.113.10", 50000)
    ) as remote_client:
        assert remote_client.get("/api/config").status_code == 503


def test_trusted_host_rejects_unrecognized_host(client):
    response = client.get("/api/config", headers={"host": "attacker.example"})
    assert response.status_code == 400


def test_public_url_guard_blocks_private_and_loopback_addresses(monkeypatch):
    from tools import research

    monkeypatch.setattr(
        research.socket,
        "getaddrinfo",
        lambda *a, **k: [(None, None, None, None, ("127.0.0.1", 80))],
    )
    with pytest.raises(ValueError, match="Private, local"):
        research.validate_public_url("http://example.test/")


def test_configured_allowed_hosts_reads_comma_separated_environment(monkeypatch):
    monkeypatch.setenv("CLAUDEX_ALLOWED_HOSTS", "app.example.com, api.example.com, ")
    assert claudex.configured_allowed_hosts() == ["app.example.com", "api.example.com"]


def test_long_conversation_reports_omitted_history_in_stream(client, monkeypatch):
    monkeypatch.setenv("NVIDIA_API_KEY", "nvapi-test-key-which-is-not-real")
    conversation = client.post("/api/conversations").json()["id"]
    for index in range(26):
        claudex.save_message(
            conversation,
            "user" if index % 2 == 0 else "assistant",
            f"Prior message {index}",
        )

    def create(**kwargs):
        delta = SimpleNamespace(content="Answer with recent context.", tool_calls=None)
        return iter([SimpleNamespace(choices=[SimpleNamespace(delta=delta)])])

    fake_client = SimpleNamespace(
        chat=SimpleNamespace(completions=SimpleNamespace(create=create))
    )
    monkeypatch.setattr(claudex, "nvidia_client", lambda: fake_client)
    response = client.post(
        "/api/chat",
        json={
            "conversation_id": conversation,
            "message": "Newest question",
            "auto_think": False,
            "auto_memory": False,
        },
    )
    events = [
        json.loads(line[6:])
        for line in response.text.splitlines()
        if line.startswith("data: {")
    ]
    notice = next(event for event in events if event["type"] == "context_truncated")
    assert notice["omitted_messages"] == 1
    assert "1 older messages were left out" in notice["label"]


def test_browser_has_local_access_token_prompt_and_session_storage():
    script = (claudex.STATIC / "app.js").read_text(encoding="utf-8")
    assert "cloud_local_access_token" in script
    assert "server requires an access token" in script
    assert "Messages can contain up to 32,000 characters" in script


def test_auth_requires_configured_token_and_rejects_bad_token(client, monkeypatch):
    monkeypatch.setenv("CLAUDEX_ACCESS_TOKEN", "t" * 40)
    assert (
        client.get(
            "/api/config", headers={"authorization": "Bearer " + "x" * 40}
        ).status_code
        == 401
    )
    monkeypatch.delenv("CLAUDEX_ACCESS_TOKEN")
    assert client.get("/api/config", headers={"authorization": ""}).status_code == 200


def test_healthz_is_open_and_security_headers_are_present(client):
    response = client.get("/healthz", headers={"authorization": ""})
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}
    assert "frame-ancestors 'none'" in response.headers["content-security-policy"]
    assert response.headers["x-content-type-options"] == "nosniff"


def test_state_changing_api_rejects_foreign_origin(client):
    response = client.post(
        "/api/conversations", headers={"Origin": "https://attacker.example"}
    )
    assert response.status_code == 403


def test_head_and_tail_context_truncation_preserves_middle_notice(client):
    conversation = client.post("/api/conversations").json()["id"]
    body = "BEGIN" + ("x" * 14_001) + "END"
    claudex.save_message(conversation, "user", body)
    context = claudex.build_context(conversation, body, False)
    included = context[-1]["content"]
    assert included.startswith("[Middle part omitted:")
    assert "BEGIN" in included
    assert "END" in included
    assert "… omitted …" in included


def test_math_rejects_unbounded_chained_exponents():
    from tools.research import safe_expression

    with pytest.raises(ValueError, match="Chained exponentiation"):
        safe_expression("9**9**9")


def test_dns_rebinding_redirect_is_rejected_before_second_connection(monkeypatch):
    from types import SimpleNamespace

    from tools import research

    class FakeResponse:
        is_redirect = True
        is_permanent_redirect = False

        def __init__(self):
            self.headers = {"Location": "http://private.example/secret"}

        def close(self):
            pass

    class FakeSession:
        def __init__(self):
            self.trust_env = True
            self.calls = 0

        def mount(self, *args):
            pass

        def get(self, *args, **kwargs):
            self.calls += 1
            return FakeResponse()

        def close(self):
            pass

    sessions = []

    def create_session():
        session = FakeSession()
        sessions.append(session)
        return session

    answers = iter(["8.8.8.8", "8.8.8.8"])

    def resolve(url):
        if "private.example" in url:
            raise ValueError("Private destination blocked")
        return next(answers)

    monkeypatch.setattr(research, "_public_address", resolve)
    monkeypatch.setattr(
        research, "lazy_import", lambda name: SimpleNamespace(Session=create_session)
    )
    with pytest.raises(ValueError, match="Private destination blocked"):
        research.safe_get("http://public.example/")
    assert len(sessions) == 1
    assert sessions[0].calls == 1


def test_pinned_connection_uses_validated_ip(monkeypatch):
    from tools import research

    connected = []
    marker = object()
    monkeypatch.setattr(
        research,
        "create_connection",
        lambda address, *a, **k: connected.append(address) or marker,
    )
    connection = research._PinnedHTTPConnection(
        "public.example", 80, pinned_ip="8.8.8.8"
    )
    assert connection._new_conn() is marker
    assert connected == [("8.8.8.8", 80)]


def test_sse_error_does_not_expose_provider_exception(client, monkeypatch):
    monkeypatch.setenv("NVIDIA_API_KEY", "nvapi-test-key-which-is-not-real")
    conversation = client.post("/api/conversations").json()["id"]

    class Completions:
        def create(self, **kwargs):
            raise RuntimeError("secret-provider-response")

    fake_client = SimpleNamespace(chat=SimpleNamespace(completions=Completions()))
    monkeypatch.setattr(claudex, "nvidia_client", lambda: fake_client)
    response = client.post(
        "/api/chat",
        json={
            "conversation_id": conversation,
            "message": "Hello",
            "auto_think": False,
            "auto_memory": False,
        },
    )
    assert "response could not be completed" in response.text
    assert "secret-provider-response" not in response.text


@pytest.mark.parametrize("address", ["127.0.0.1", "169.254.169.254", "::1"])
def test_public_url_guard_blocks_private_and_metadata_addresses(monkeypatch, address):
    from tools import research

    monkeypatch.setattr(
        research.socket,
        "getaddrinfo",
        lambda *a, **k: [(None, None, None, None, (address, 80))],
    )
    with pytest.raises(ValueError, match="Private, local"):
        research.validate_public_url("http://public.example/")


def test_custom_openai_compatible_model_and_ollama_endpoint(monkeypatch):
    monkeypatch.setenv("NVIDIA_MODEL", "llama3.2")
    monkeypatch.delenv("CLOUD_MODEL", raising=False)
    monkeypatch.delenv("CLOUD_BASE_URL", raising=False)
    monkeypatch.setenv("CLAUDEX_BASE_URL", "http://localhost:11434/v1")
    monkeypatch.delenv("NVIDIA_API_KEY", raising=False)
    monkeypatch.delenv("CLAUDEX_API_KEY", raising=False)
    calls = {}

    def fake_openai(**kwargs):
        calls.update(kwargs)
        return object()

    monkeypatch.setattr(claudex, "OpenAI", fake_openai)
    assert claudex.get_model() == "llama3.2"
    assert claudex.reasoning_parameters("llama3.2", "Medium") == {}
    claudex.nvidia_client()
    assert calls["api_key"] == "ollama"
    assert calls["base_url"] == "http://localhost:11434/v1"


def test_database_schema_is_versioned_and_unused_settings_table_is_removed(client):
    with claudex.connection() as con:
        version = con.execute("PRAGMA user_version").fetchone()[0]
        settings_table = con.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='settings'"
        ).fetchone()
    assert version == 3
    assert settings_table is None


def test_research_citations_and_quotes_are_checked_against_saved_source(client):
    conversation = client.post("/api/conversations").json()["id"]
    url = "https://example.org/report"
    claudex.record_source(
        conversation,
        url,
        "Report",
        "inspected",
        content="The validated report says Earth orbits the Sun once per year.",
    )
    with claudex.connection() as con:
        sources = con.execute(
            "SELECT url,status,content FROM research_sources WHERE conversation_id=?",
            (conversation,),
        ).fetchall()
    result, changed = claudex.validate_research_citations(
        "Evidence [report](https://example.org/report). [invented](https://evil.example) "
        "and “Earth orbits the Sun once per year” plus “a fabricated long quotation here.”",
        sources,
    )
    assert changed
    assert "[report](https://example.org/report)" in result
    assert "[invented](https://evil.example)" not in result
    assert "Earth orbits the Sun once per year" in result
    assert "[unverified quotation omitted]" in result


def test_memory_context_ranks_shared_keywords_and_obeys_character_cap(client):
    conversation = client.post("/api/conversations").json()["id"]
    with claudex.connection() as con:
        con.execute(
            "INSERT INTO memories(content,category,created_at) VALUES(?,?,?)",
            ("I use PostgreSQL for the research project", "project", claudex.utc_now()),
        )
        for index in range(60):
            con.execute(
                "INSERT INTO memories(content,category,created_at) VALUES(?,?,?)",
                (
                    f"Unrelated preference number {index}",
                    "preference",
                    claudex.utc_now(),
                ),
            )
    context = claudex.build_context(
        conversation, "Help with my PostgreSQL research project", False
    )
    system = context[0]["content"]
    assert "I use PostgreSQL for the research project" in system
    assert len(system) < claudex.MAX_CONTEXT_TOKENS_ESTIMATE * 4


def test_streamed_tool_call_is_reassembled_before_single_synthesis(client, monkeypatch):
    monkeypatch.setenv("NVIDIA_API_KEY", "nvapi-test-key-which-is-not-real")
    conversation = client.post("/api/conversations").json()["id"]
    calls = []

    def create(**kwargs):
        calls.append(kwargs)
        if len(calls) == 1:
            first = SimpleNamespace(
                index=0,
                id="tool-call-1",
                function=SimpleNamespace(
                    name="symbolic_", arguments='{"operation":"simplify",'
                ),
            )
            second = SimpleNamespace(
                index=0,
                id=None,
                function=SimpleNamespace(name="math", arguments='"expression":"2+2"}'),
            )
            return iter(
                [
                    SimpleNamespace(
                        choices=[
                            SimpleNamespace(
                                delta=SimpleNamespace(content=None, tool_calls=[first])
                            )
                        ]
                    ),
                    SimpleNamespace(
                        choices=[
                            SimpleNamespace(
                                delta=SimpleNamespace(content=None, tool_calls=[second])
                            )
                        ]
                    ),
                ]
            )
        delta = SimpleNamespace(content="The result is 4.", tool_calls=None)
        return iter([SimpleNamespace(choices=[SimpleNamespace(delta=delta)])])

    monkeypatch.setattr(
        claudex,
        "nvidia_client",
        lambda: SimpleNamespace(
            chat=SimpleNamespace(completions=SimpleNamespace(create=create))
        ),
    )
    executed = []
    monkeypatch.setattr(
        claudex,
        "run_tool",
        lambda name, args, history, conversation_id=None: (
            executed.append((name, args)) or "4",
            {"operation": "simplify", "result": "4"},
        ),
    )
    response = client.post(
        "/api/chat",
        json={
            "conversation_id": conversation,
            "message": "What is 2+2?",
            "auto_think": False,
            "auto_memory": False,
        },
    )
    assert response.status_code == 200
    assert "The result is 4." in response.text
    assert executed == [
        ("symbolic_math", {"operation": "simplify", "expression": "2+2"})
    ]
    assert len(calls) == 2
    assert all(call["stream"] is True for call in calls)


def test_cdn_dependencies_have_sri_and_inline_scripts_are_hash_pinned():
    import base64
    import hashlib
    import re

    html = (claudex.STATIC / "index.html").read_text(encoding="utf-8")
    cdn_tags = re.findall(r'<script[^>]+src="https://cdn\.jsdelivr\.net[^>]+>', html)
    assert len(cdn_tags) == 3
    for tag in cdn_tags:
        assert re.search(r'integrity="sha384-[^"]+"', tag)
    inline_hashes = {
        "sha256-" + base64.b64encode(hashlib.sha256(script.encode()).digest()).decode()
        for script in re.findall(r"<script>(.*?)</script>", html, re.DOTALL)
    }
    expected = {
        "sha256-wQQVJN/8lLXc3LhL0w0BYpqufR8uBJ6TZQdoRtKrHT8=",
        "sha256-FgO5Nzpp9FlSq4Q/UhXvaoOmfCbXbLaV0xhmqYloo/E=",
    }
    assert inline_hashes == expected


def test_structured_logs_redact_tokens():
    import logging

    formatter = claudex.JsonLogFormatter()
    record = logging.LogRecord(
        "claudex",
        logging.ERROR,
        __file__,
        1,
        "Request failed Bearer %s",
        ("nvapi-supersecret",),
        None,
    )
    result = formatter.format(record)
    assert "nvapi-supersecret" not in result
    assert "Bearer [REDACTED]" in result


def test_robots_four_hundred_status_is_allowed_and_cached(monkeypatch):
    from types import SimpleNamespace

    import requests

    from tools import research

    research._robots_cache.clear()
    calls = []

    def unavailable(*args, **kwargs):
        calls.append(args[0])
        error = requests.HTTPError("robots unavailable")
        error.response = SimpleNamespace(status_code=403)
        raise error

    monkeypatch.setattr(research, "safe_get", unavailable)
    assert research.robots_allowed("https://example.org/one")[0] is True
    assert research.robots_allowed("https://example.org/two")[0] is True
    assert calls == ["https://example.org/robots.txt"]


def test_request_body_limit_returns_413_without_buffering_over_limit():
    import asyncio

    events = []
    incoming = iter(
        [
            {"type": "http.request", "body": b"123456", "more_body": False},
            {"type": "http.disconnect"},
        ]
    )

    async def receive():
        return next(incoming)

    async def send(message):
        events.append(message)

    async def app(scope, receive, send):
        await receive()
        await send({"type": "http.response.start", "status": 200, "headers": []})
        await send({"type": "http.response.body", "body": b"ok"})

    middleware = claudex.RequestBodyLimitMiddleware(app, max_bytes=5)
    asyncio.run(middleware({"type": "http", "headers": []}, receive, send))
    assert events[0]["status"] == 413
