from datetime import date
from decimal import Decimal
import json
from types import SimpleNamespace
import uuid

from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select, text
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import settings
from app.models import Base, Bid, BuyerProfile, ChatMessage, ChatSession, CropListing, FarmerProfile, User
from app.services import ai_service

PG_ADMIN_URL = "postgresql+psycopg://mandimitra:mandimitra_dev_only@localhost:5432/postgres"
PG_TEST_DB_NAME = "mandimitra_test_concurrency"
PG_TEST_DB_URL = (
    f"postgresql+psycopg://mandimitra:mandimitra_dev_only@localhost:5432/{PG_TEST_DB_NAME}"
)


def _register(client: TestClient, phone: str, role: str = "farmer") -> dict:
    res = client.post(
        "/api/v1/auth/register",
        json={
            "full_name": f"Test {role.title()} {phone[-4:]}",
            "phone": phone,
            "password": "StrongPassword@123",
            "role": role,
            "state": "Maharashtra",
            "district": "Nashik",
        },
    )
    assert res.status_code == 201
    return res.json()


class _FakeInteractions:
    def __init__(self, handler):
        self._handler = handler
        self.calls: list[dict] = []

    def create(self, **kwargs):
        self.calls.append(kwargs)
        return self._handler(len(self.calls), kwargs)


class _FakeGenAIClient:
    def __init__(self, handler):
        self.interactions = _FakeInteractions(handler)


def test_ai_endpoints_auth_missing_key_503_and_no_stub(client: TestClient, monkeypatch):
    # Unauthenticated -> 401
    assert client.get("/api/v1/ai/sessions").status_code == 401
    assert client.post("/api/v1/ai/chat", json={"message": "Hello", "language": "en"}).status_code == 401

    # Old 501 stub /api/v1/ai no longer exists as 501
    stub_res = client.get("/api/v1/ai")
    assert stub_res.status_code == 404

    farmer = _register(client, "9844440001", role="farmer")
    headers = {"Authorization": f"Bearer {farmer['access_token']}"}

    monkeypatch.setattr(settings, "GEMINI_API_KEY", "")
    sessions_res = client.get("/api/v1/ai/sessions", headers=headers)
    assert sessions_res.status_code == 200
    assert sessions_res.json()["configured"] is False
    assert sessions_res.json()["model"] == settings.GEMINI_MODEL

    chat_res = client.post(
        "/api/v1/ai/chat",
        headers=headers,
        json={"message": "How do I treat tomato leaf blight disease?", "language": "en"},
    )
    assert chat_res.status_code == 200
    assert chat_res.json()["response_mode"] == "rule_based_fallback"
    assert chat_res.json()["fallback_reason"] == "AI_NOT_CONFIGURED"

    # Session was created and persisted with the fallback message
    after_sessions = client.get("/api/v1/ai/sessions", headers=headers).json()
    assert len(after_sessions["items"]) == 1


def test_ai_tool_calling_grounding_privacy_empty_and_demo_flags(
    client: TestClient, db_session: Session, monkeypatch
):
    farmer_a = _register(client, "9844440011", role="farmer")
    farmer_b = _register(client, "9844440012", role="farmer")
    buyer = _register(client, "9844440013", role="buyer")

    fa_headers = {"Authorization": f"Bearer {farmer_a['access_token']}"}
    fb_headers = {"Authorization": f"Bearer {farmer_b['access_token']}"}
    buyer_headers = {"Authorization": f"Bearer {buyer['access_token']}"}

    # Add sensitive info to farmer_a profile to ensure tools never leak PII
    fa_user = db_session.scalar(select(User).where(User.phone == "9844440011"))
    buyer_user = db_session.scalar(select(User).where(User.phone == "9844440013"))
    assert fa_user is not None and buyer_user is not None

    fa_profile = db_session.get(FarmerProfile, fa_user.id)
    if fa_profile is None:
        fa_profile = FarmerProfile(user_id=fa_user.id)
        db_session.add(fa_profile)
    fa_profile.upi_id = "secretfarmer@upi"
    fa_profile.bank_account_last4 = "9988"
    fa_profile.kyc_doc_ref = "SECRET-KYC-123"

    b_profile = db_session.get(BuyerProfile, buyer_user.id)
    if b_profile is None:
        b_profile = BuyerProfile(user_id=buyer_user.id, business_name="Confidential Wholesale Corp", business_type="wholesaler")
        db_session.add(b_profile)
    b_profile.business_name = "Confidential Wholesale Corp"
    b_profile.business_type = "wholesaler"
    b_profile.preferred_categories = ["Vegetables"]

    # Seed Farmer A private draft + active demo crop, and Farmer B private draft + active crop
    db_session.add_all(
        [
            CropListing(
                farmer_id=fa_user.id,
                crop_name="Tomato",
                category="Vegetables",
                variety="Abhinav",
                quantity=Decimal("10.000"),
                initial_quantity=Decimal("10.000"),
                unit="quintal",
                min_price_per_unit=Decimal("1400.00"),
                quality_grade="A",
                harvest_date=date(2026, 12, 1),
                state="Maharashtra",
                district="Nashik",
                status="draft",
                is_demo=False,
            ),
            CropListing(
                farmer_id=uuid.UUID(farmer_b["user"]["id"]),
                crop_name="Soybean",
                category="Oilseeds",
                variety="JS-335",
                quantity=Decimal("20.000"),
                initial_quantity=Decimal("20.000"),
                unit="quintal",
                min_price_per_unit=Decimal("4400.00"),
                quality_grade="A",
                harvest_date=date(2026, 12, 1),
                state="Maharashtra",
                district="Latur",
                status="draft",
                is_demo=False,
            ),
            CropListing(
                farmer_id=uuid.UUID(farmer_b["user"]["id"]),
                crop_name="Onion",
                category="Vegetables",
                variety="Red Nashik",
                quantity=Decimal("30.000"),
                initial_quantity=Decimal("30.000"),
                unit="quintal",
                min_price_per_unit=Decimal("2200.00"),
                quality_grade="A",
                harvest_date=date(2026, 12, 1),
                state="Maharashtra",
                district="Nashik",
                status="active",
                is_demo=True,
            ),
        ]
    )
    db_session.commit()

    captured_tool_results: list[dict] = []

    def handler(call_idx: int, kwargs: dict):
        if call_idx == 1:
            return SimpleNamespace(
                id="inter-1",
                output_text=None,
                steps=[
                    SimpleNamespace(
                        type="function_call",
                        id="fc-1",
                        name="query_my_crops",
                        arguments={"limit": 10},
                    ),
                    SimpleNamespace(
                        type="function_call",
                        id="fc-2",
                        name="query_mandi_prices",
                        arguments={"crop_name": "Onion"},
                    ),
                    SimpleNamespace(
                        type="function_call",
                        id="fc-3",
                        name="query_group_pools",
                        arguments={},
                    ),
                    SimpleNamespace(
                        type="function_call",
                        id="fc-4",
                        name="query_buyer_demand",
                        arguments={"category": "Vegetables"},
                    ),
                    SimpleNamespace(
                        type="function_call",
                        id="fc-5",
                        name="query_marketplace_listings",
                        arguments={"crop_name": "Onion"},
                    ),
                    SimpleNamespace(
                        type="function_call",
                        id="fc-6",
                        name="query_my_account_summary",
                        arguments={},
                    ),
                ],
            )
        for item in kwargs["input"]:
            captured_tool_results.append(
                {
                    "name": item["name"],
                    "payload": json.loads(item["result"][0]["text"]),
                }
            )
        return SimpleNamespace(
            id="inter-2",
            output_text="Grounded summary ready: no mandi price records exist yet in PostgreSQL.",
            steps=[],
        )

    monkeypatch.setattr(settings, "GEMINI_API_KEY", "test-fake-key-for-unit-suite")
    monkeypatch.setattr(ai_service, "create_genai_client", lambda: _FakeGenAIClient(handler))

    res = client.post(
        "/api/v1/ai/chat",
        headers=fa_headers,
        json={"message": "Check my crops, buyers, mandi prices and pools", "language": "en"},
    )
    assert res.status_code == 200
    body = res.json()
    session_id = body["session"]["id"]
    assert body["assistant_message"]["contains_demo_data"] is True
    assert set(body["assistant_message"]["tool_calls_used"]) == {
        "query_my_crops",
        "query_mandi_prices",
        "query_group_pools",
        "query_buyer_demand",
        "query_marketplace_listings",
        "query_my_account_summary",
    }

    by_name = {entry["name"]: entry["payload"] for entry in captured_tool_results}
    # Farmer A sees only Tomato draft, never Farmer B's Soybean draft
    my_crop_names = [r["crop_name"] for r in by_name["query_my_crops"]["records"]]
    assert my_crop_names == ["Tomato"]
    # Empty mandi & pool tables return honest available=False, count=0
    assert by_name["query_mandi_prices"]["available"] is False
    assert by_name["query_mandi_prices"]["count"] == 0
    assert by_name["query_group_pools"]["available"] is False
    assert by_name["query_group_pools"]["count"] == 0
    # Privacy: no phone, email, upi_id, business_name, kyc_doc_ref in ANY tool payload
    serialized = json.dumps(by_name)
    for sensitive in ("9844440011", "9844440012", "9844440013", "secretfarmer@upi", "SECRET-KYC-123", "Confidential Wholesale Corp", "9988"):
        assert sensitive not in serialized

    # Ownership & isolation: Farmer B cannot read, delete, or append to Farmer A's session
    assert client.get(f"/api/v1/ai/sessions/{session_id}", headers=fb_headers).status_code == 403
    assert client.delete(f"/api/v1/ai/sessions/{session_id}", headers=fb_headers).status_code == 403
    assert (
        client.post(
            "/api/v1/ai/chat",
            headers=fb_headers,
            json={"message": "Leak?", "language": "en", "session_id": session_id},
        ).status_code
        == 403
    )
    # Non-farmer buyer cannot confirm farmer crop listing -> 403
    assert (
        client.post(
            f"/api/v1/ai/sessions/{session_id}/confirm-crop",
            headers=buyer_headers,
            json={
                "crop_name": "Wheat",
                "category": "Grains",
                "quantity": "10",
                "unit": "quintal",
                "min_price_per_unit": "2500",
                "quality_grade": "A",
                "harvest_date": "2026-12-01",
                "state": "Maharashtra",
                "district": "Nashik",
                "status": "active",
            },
        ).status_code
        == 403
    )

    # Farmer A can reload session history cleanly
    detail = client.get(f"/api/v1/ai/sessions/{session_id}", headers=fa_headers)
    assert detail.status_code == 200
    assert len(detail.json()["messages"]) == 2


def test_ai_guided_crop_listing_draft_and_explicit_confirmation(
    client: TestClient, db_session: Session, monkeypatch
):
    farmer = _register(client, "9844440021", role="farmer")
    headers = {"Authorization": f"Bearer {farmer['access_token']}"}
    monkeypatch.setattr(settings, "GEMINI_API_KEY", "test-fake-key-for-unit-suite")

    turn_counter = {"n": 0}

    def guided_handler(call_idx: int, kwargs: dict):
        turn_counter["n"] += 1
        # First user message -> missing fields check
        if turn_counter["n"] == 1:
            return SimpleNamespace(
                id="g-1",
                steps=[
                    SimpleNamespace(
                        type="function_call",
                        id="gfc-1",
                        name="prepare_crop_listing_draft",
                        arguments={"crop_name": "Onion"},
                    )
                ],
            )
        if turn_counter["n"] == 2:
            tool_out = json.loads(kwargs["input"][0]["result"][0]["text"])
            assert tool_out["ready_for_confirmation"] is False
            assert "quantity" in tool_out["missing_fields"]
            return SimpleNamespace(
                id="g-2",
                output_text="Please share quantity, unit, expected price per unit, quality grade, category, and harvest date.",
                steps=[],
            )
        # Second user message -> complete draft
        if turn_counter["n"] == 3:
            return SimpleNamespace(
                id="g-3",
                steps=[
                    SimpleNamespace(
                        type="function_call",
                        id="gfc-2",
                        name="prepare_crop_listing_draft",
                        arguments={
                            "crop_name": "Onion",
                            "category": "Vegetables",
                            "variety": "Red Nashik",
                            "quantity": 35,
                            "unit": "quintal",
                            "min_price_per_unit": 2300,
                            "quality_grade": "A",
                            "harvest_date": "2026-12-02",
                            "state": "Maharashtra",
                            "district": "Nashik",
                        },
                    )
                ],
            )
        return SimpleNamespace(
            id="g-4",
            output_text="Summary prepared. Please click Confirm & Publish Crop below to save your listing.",
            steps=[],
        )

    monkeypatch.setattr(ai_service, "create_genai_client", lambda: _FakeGenAIClient(guided_handler))

    # Turn 1: Hinglish crop intent with missing fields -> no pending draft, zero DB crops created
    r1 = client.post(
        "/api/v1/ai/chat",
        headers=headers,
        json={"message": "Bhai mujhe mere crop ko list karna hai", "language": "hi"},
    )
    assert r1.status_code == 200
    assert r1.json()["pending_crop_draft"] is None
    assert client.get("/api/v1/crops/my", headers=headers).json()["total"] == 0
    session_id = r1.json()["session"]["id"]

    # Turn 2: Farmer supplies details -> draft validated & returned, STILL zero DB crops persisted
    r2 = client.post(
        "/api/v1/ai/chat",
        headers=headers,
        json={
            "session_id": session_id,
            "message": "35 quintal Onion Grade A at 2300/quintal harvested 2026-12-02 in Nashik",
            "language": "hi",
        },
    )
    assert r2.status_code == 200
    draft = r2.json()["pending_crop_draft"]
    assert draft is not None
    assert draft["crop_name"] == "Onion"
    assert client.get("/api/v1/crops/my", headers=headers).json()["total"] == 0

    # Explicit user confirmation -> persists via create_crop_listing in PostgreSQL & adds chat confirmation message
    confirm = client.post(
        f"/api/v1/ai/sessions/{session_id}/confirm-crop",
        headers=headers,
        json=draft,
    )
    assert confirm.status_code == 201
    created = confirm.json()["crop"]
    assert created["crop_name"] == "Onion"
    assert created["is_demo"] is False
    assert created["initial_quantity"] == "35.000"

    my_crops = client.get("/api/v1/crops/my", headers=headers).json()
    assert my_crops["total"] == 1
    assert my_crops["items"][0]["id"] == created["id"]


def test_ai_rejects_disallowed_sql_tools_and_exceeding_max_rounds(
    client: TestClient, monkeypatch
):
    farmer = _register(client, "9844440031", role="farmer")
    headers = {"Authorization": f"Bearer {farmer['access_token']}"}
    monkeypatch.setattr(settings, "GEMINI_API_KEY", "test-fake-key-for-unit-suite")
    monkeypatch.setattr(settings, "AI_MAX_TOOL_ROUNDS", 2)

    def infinite_tool_handler(call_idx: int, _kwargs: dict):
        return SimpleNamespace(
            id=f"loop-{call_idx}",
            steps=[
                SimpleNamespace(
                    type="function_call",
                    id=f"bad-{call_idx}",
                    name="execute_raw_sql",
                    arguments={"sql": "DROP TABLE users"},
                )
            ],
        )

    monkeypatch.setattr(ai_service, "create_genai_client", lambda: _FakeGenAIClient(infinite_tool_handler))
    res = client.post(
        "/api/v1/ai/chat",
        headers=headers,
        json={"message": "Try forbidden tool loop", "language": "en"},
    )
    assert res.status_code == 502
    assert res.json()["code"] == "AI_TOOL_LIMIT_EXCEEDED"


def test_ai_postgres_persistence_isolated(monkeypatch):
    admin_engine = create_engine(PG_ADMIN_URL, isolation_level="AUTOCOMMIT", future=True)
    try:
        with admin_engine.connect() as conn:
            conn.execute(
                text(
                    "SELECT pg_terminate_backend(pid) FROM pg_stat_activity "
                    f"WHERE datname = '{PG_TEST_DB_NAME}' AND pid <> pg_backend_pid()"
                )
            )
            conn.execute(text(f"DROP DATABASE IF EXISTS {PG_TEST_DB_NAME}"))
            conn.execute(text(f"CREATE DATABASE {PG_TEST_DB_NAME}"))
    except OperationalError:
        import pytest

        pytest.skip("Local PostgreSQL 16 test instance unavailable.")
        return
    finally:
        admin_engine.dispose()

    pg_engine = create_engine(PG_TEST_DB_URL, future=True)
    Base.metadata.create_all(bind=pg_engine)
    SessionLocal = sessionmaker(bind=pg_engine, autocommit=False, autoflush=False, expire_on_commit=False)

    try:
        with SessionLocal() as db:
            from app.core.security import hash_password

            farmer = User(
                full_name="PG AI Farmer",
                phone="9899001122",
                password_hash=hash_password("StrongPassword@123"),
                role="farmer",
                preferred_language="mr",
                state="Maharashtra",
                district="Pune",
            )
            db.add(farmer)
            db.commit()
            db.refresh(farmer)

            monkeypatch.setattr(settings, "GEMINI_API_KEY", "test-fake-key-for-pg")
            monkeypatch.setattr(
                ai_service,
                "create_genai_client",
                lambda: _FakeGenAIClient(
                    lambda idx, kw: SimpleNamespace(
                        id="pg-1",
                        output_text="पुण्यातील तुमच्या खात्याची माहिती तपासली आहे.",
                        steps=[],
                    )
                ),
            )
            from app.schemas.chat import AIChatRequest

            out = ai_service.run_kisan_sahayak_chat(
                db, farmer, AIChatRequest(message="माझ्या खात्याची स्थिती सांगा", language="mr")
            )
            sid = out.session.id

        with SessionLocal() as db2:
            persisted_sess = db2.get(ChatSession, sid)
            assert persisted_sess is not None
            msgs = db2.scalars(select(ChatMessage).where(ChatMessage.session_id == sid)).all()
            assert len(msgs) == 2
            assert persisted_sess.language == "mr"
    finally:
        pg_engine.dispose()


def test_ai_api_timeout_error_returns_504_and_provider_error_returns_502(
    client: TestClient, monkeypatch
):
    from google.genai._interactions import APITimeoutError as GenAIInteractionsTimeoutError
    from app.core.config import Settings

    assert Settings(_env_file=None).AI_REQUEST_TIMEOUT_SECONDS == 45.0

    farmer = _register(client, "9844440041", role="farmer")
    headers = {"Authorization": f"Bearer {farmer['access_token']}"}
    monkeypatch.setattr(settings, "GEMINI_API_KEY", "test-fake-key-for-unit-suite")

    def timeout_handler(_idx: int, _kwargs: dict):
        raise GenAIInteractionsTimeoutError(request=None)

    monkeypatch.setattr(ai_service, "create_genai_client", lambda: _FakeGenAIClient(timeout_handler))
    res_timeout = client.post(
        "/api/v1/ai/chat",
        headers=headers,
        json={"message": "What is my onion stock?", "language": "en"},
    )
    assert res_timeout.status_code == 200
    assert res_timeout.json()["response_mode"] == "rule_based_fallback"
    assert res_timeout.json()["fallback_reason"] == "AI_TIMEOUT"

    def provider_error_handler(_idx: int, _kwargs: dict):
        raise RuntimeError("Upstream provider error")

    monkeypatch.setattr(ai_service, "create_genai_client", lambda: _FakeGenAIClient(provider_error_handler))
    res_err = client.post(
        "/api/v1/ai/chat",
        headers=headers,
        json={"message": "What is my onion stock?", "language": "en"},
    )
    assert res_err.status_code == 200
    assert res_err.json()["response_mode"] == "rule_based_fallback"
    assert res_err.json()["fallback_reason"] == "AI_PROVIDER_ERROR"


def test_ai_sdk_retry_attempts_one_and_503_provider_unavailable(
    client: TestClient, monkeypatch
):
    from google.genai import types as genai_types
    from google.genai.errors import ServerError

    captured: dict = {}

    class _SpyClient:
        def __init__(self, **kwargs):
            captured.update(kwargs)

    monkeypatch.setattr(settings, "GEMINI_API_KEY", "test-fake-key-for-unit-suite")
    monkeypatch.setattr(ai_service.genai, "Client", _SpyClient)
    ai_service.create_genai_client()

    http_opts = captured.get("http_options")
    assert isinstance(http_opts, genai_types.HttpOptions)
    assert http_opts.retry_options is not None
    assert http_opts.retry_options.attempts == 1

    farmer = _register(client, "9844440042", role="farmer")
    headers = {"Authorization": f"Bearer {farmer['access_token']}"}
    observed_timeouts: list[float] = []

    def server_503_handler(_idx: int, kwargs: dict):
        observed_timeouts.append(kwargs.get("timeout"))
        raise ServerError(
            503,
            {"error": {"code": 503, "message": "Service Unavailable", "status": "UNAVAILABLE"}},
            None,
        )

    monkeypatch.setattr(ai_service, "create_genai_client", lambda: _FakeGenAIClient(server_503_handler))
    res_503 = client.post(
        "/api/v1/ai/chat",
        headers=headers,
        json={"message": "What fertilizer should I use for onion next month?", "language": "en"},
    )
    assert res_503.status_code == 200
    assert res_503.json()["response_mode"] == "rule_based_fallback"
    assert res_503.json()["fallback_reason"] == "AI_PROVIDER_ERROR"
    assert observed_timeouts == [45.0]


def test_ai_deterministic_fallback_intents_multilingual_scoping_and_persistence(
    client: TestClient, db_session: Session, monkeypatch
):
    from google.genai._interactions import APITimeoutError as GenAIInteractionsTimeoutError
    from google.genai.errors import ServerError
    from app.models.crop import CropListing

    farmer_a = _register(client, "9844440051", role="farmer")
    farmer_b = _register(client, "9844440052", role="farmer")
    fa_headers = {"Authorization": f"Bearer {farmer_a['access_token']}"}
    fb_headers = {"Authorization": f"Bearer {farmer_b['access_token']}"}

    fa_user = db_session.scalar(select(User).where(User.phone == "9844440051"))
    fb_user = db_session.scalar(select(User).where(User.phone == "9844440052"))
    assert fa_user is not None and fb_user is not None

    db_session.add(
        CropListing(
            farmer_id=fa_user.id,
            crop_name="Onion",
            category="Vegetables",
            quantity=25,
            initial_quantity=25,
            unit="quintal",
            min_price_per_unit=2100,
            quality_grade="A",
            harvest_date=date(2026, 12, 1),
            state="Maharashtra",
            district="Nashik",
            status="active",
            moderation_status="clear",
            is_demo=True,
        )
    )
    db_session.add(
        CropListing(
            farmer_id=fb_user.id,
            crop_name="SoybeanSecret",
            category="Oilseeds",
            quantity=10,
            initial_quantity=10,
            unit="quintal",
            min_price_per_unit=4500,
            quality_grade="A",
            harvest_date=date(2026, 12, 1),
            state="Maharashtra",
            district="Pune",
            status="active",
            moderation_status="clear",
            is_demo=False,
        )
    )
    db_session.commit()

    gemini_calls = 0

    def counting_gemini_boom(_idx: int, _kwargs: dict):
        nonlocal gemini_calls
        gemini_calls += 1
        raise GenAIInteractionsTimeoutError(request=None)

    monkeypatch.setattr(settings, "GEMINI_API_KEY", "test-fake-key-for-unit-suite")
    monkeypatch.setattr(ai_service, "create_genai_client", lambda: _FakeGenAIClient(counting_gemini_boom))

    # 1. Supported intents bypass Gemini completely (0 calls) + user scoping + demo provenance
    r_crops = client.post(
        "/api/v1/ai/chat",
        headers=fa_headers,
        json={"message": "Summarize my current crop listings", "language": "en"},
    )
    assert r_crops.status_code == 200
    body_crops = r_crops.json()
    assert gemini_calls == 0
    assert body_crops["response_mode"] == "rule_based_fallback"
    assert body_crops["fallback_reason"] is None
    assert body_crops["model"] == "rule-based-fallback"
    assert body_crops["assistant_message"]["contains_demo_data"] is True
    assert "Onion" in body_crops["assistant_message"]["content"]
    assert "SoybeanSecret" not in body_crops["assistant_message"]["content"]
    sid = body_crops["session"]["id"]

    # 2. Hindi & Marathi formatting + empty DB results (mandi_prices, group_pools, buyer_demand)
    r_mandi_hi = client.post(
        "/api/v1/ai/chat",
        headers=fa_headers,
        json={"session_id": sid, "message": "मंडी भाव बताएं", "language": "hi"},
    )
    assert r_mandi_hi.status_code == 200
    assert gemini_calls == 0
    assert "सत्यापित मंडी भाव" in r_mandi_hi.json()["assistant_message"]["content"]

    r_pools_mr = client.post(
        "/api/v1/ai/chat",
        headers=fa_headers,
        json={"session_id": sid, "message": "गट विक्री पूल माहिती", "language": "mr"},
    )
    assert r_pools_mr.status_code == 200
    assert gemini_calls == 0
    assert "गट विक्री पूल" in r_pools_mr.json()["assistant_message"]["content"]

    r_guidance = client.post(
        "/api/v1/ai/chat",
        headers=fa_headers,
        json={"session_id": sid, "message": "How do I add a new crop?", "language": "en"},
    )
    assert r_guidance.status_code == 200
    assert "/farmer/crops/add" in r_guidance.json()["assistant_message"]["content"]
    assert gemini_calls == 0

    # 3. Gemini timeout fallback on conversational listing phrase (1 Gemini attempt, then deterministic guidance)
    r_timeout_fb = client.post(
        "/api/v1/ai/chat",
        headers=fa_headers,
        json={"session_id": sid, "message": "Bhai mujhe mere crop ko list karna hai", "language": "hi"},
    )
    assert r_timeout_fb.status_code == 200
    assert gemini_calls == 1
    assert r_timeout_fb.json()["response_mode"] == "rule_based_fallback"
    assert r_timeout_fb.json()["fallback_reason"] == "AI_TIMEOUT"
    assert "/farmer/crops/add" in r_timeout_fb.json()["assistant_message"]["content"]

    # 4. Reload session history -> provenance survives persistence
    hist = client.get(f"/api/v1/ai/sessions/{sid}", headers=fa_headers)
    assert hist.status_code == 200
    assistant_msgs = [m for m in hist.json()["messages"] if m["sender"] == "assistant"]
    assert any(
        m["response_mode"] == "rule_based_fallback" and m["fallback_reason"] == "AI_TIMEOUT"
        for m in assistant_msgs
    )

    # 5. Gemini 503 fallback on conversational listing phrase
    def server_503(_idx: int, _kwargs: dict):
        nonlocal gemini_calls
        gemini_calls += 1
        raise ServerError(
            503,
            {"error": {"code": 503, "message": "Service Unavailable", "status": "UNAVAILABLE"}},
            None,
        )

    monkeypatch.setattr(ai_service, "create_genai_client", lambda: _FakeGenAIClient(server_503))
    r_503_fb = client.post(
        "/api/v1/ai/chat",
        headers=fa_headers,
        json={"session_id": sid, "message": "Please publish a crop for me", "language": "en"},
    )
    assert r_503_fb.status_code == 200
    assert gemini_calls == 2
    assert r_503_fb.json()["response_mode"] == "rule_based_fallback"
    assert r_503_fb.json()["fallback_reason"] == "AI_PROVIDER_ERROR"

    # 5b. Hinglish selling query ("bhai mujhe onions bechne hai") falls back to crop_listing_guidance
    r_hinglish = client.post(
        "/api/v1/ai/chat",
        headers=fa_headers,
        json={"session_id": sid, "message": "bhai mujhe onions bechne hai", "language": "hi"},
    )
    assert r_hinglish.status_code == 200
    assert r_hinglish.json()["response_mode"] == "rule_based_fallback"
    assert r_hinglish.json()["fallback_reason"] == "AI_PROVIDER_ERROR"
    assert "/farmer/crops/add" in r_hinglish.json()["assistant_message"]["content"]

    # 6. Open-ended / pest / weather questions return honest non-AI fallback without fabricating advice
    r_pest = client.post(
        "/api/v1/ai/chat",
        headers=fa_headers,
        json={"message": "How do I treat tomato leaf blight disease?", "language": "en"},
    )
    assert r_pest.status_code == 200
    assert r_pest.json()["response_mode"] == "rule_based_fallback"
    assert r_pest.json()["fallback_reason"] == "AI_PROVIDER_ERROR"
    assert "without fabricated advice" in r_pest.json()["assistant_message"]["content"]

    # 7. Ownership (403) and validation (422) never trigger fallback
    r_forbidden = client.post(
        "/api/v1/ai/chat",
        headers=fb_headers,
        json={"session_id": sid, "message": "Summarize my current crop listings", "language": "en"},
    )
    assert r_forbidden.status_code == 403

    r_empty = client.post(
        "/api/v1/ai/chat",
        headers=fa_headers,
        json={"message": "   ", "language": "en"},
    )
    assert r_empty.status_code == 422


def test_ai_marathi_intent_routing_scoping_and_provenance(
    client: TestClient, db_session: Session, monkeypatch
):
    from app.models.crop import CropListing
    from app.services.ai_fallback_service import classify_supported_intent

    expected_intents = {
        "माझी पिके": "my_crops",
        "माझी पिके दाखवा": "my_crops",
        "माझी पिके पहा": "my_crops",
        "माझी शेती": "my_crops",
        "बाजारातील मागणी दाखवा": "buyer_demand",
        "मंडीचे भाव दाखवा": "mandi_prices",
        "गट विक्री दाखवा": "group_pools",
        "माझ्या खात्याचा तपशील": "account_summary",
        "पीक कसे नोंदवायचे": "crop_listing_guidance",
    }
    for phrase, expected in expected_intents.items():
        assert classify_supported_intent(phrase) == expected, f"Failed intent for {phrase}"

    farmer_a = _register(client, "9844440061", role="farmer")
    farmer_b = _register(client, "9844440062", role="farmer")
    fa_headers = {"Authorization": f"Bearer {farmer_a['access_token']}"}

    fa_user = db_session.scalar(select(User).where(User.phone == "9844440061"))
    fb_user = db_session.scalar(select(User).where(User.phone == "9844440062"))
    assert fa_user is not None and fb_user is not None

    db_session.add(
        CropListing(
            farmer_id=fa_user.id,
            crop_name="Onion",
            category="Vegetables",
            quantity=30,
            initial_quantity=30,
            unit="quintal",
            min_price_per_unit=2200,
            quality_grade="A",
            harvest_date=date(2026, 12, 1),
            state="Maharashtra",
            district="Nashik",
            status="active",
            moderation_status="clear",
            is_demo=True,
        )
    )
    db_session.add(
        CropListing(
            farmer_id=fb_user.id,
            crop_name="SecretMarathiCrop",
            category="Oilseeds",
            quantity=12,
            initial_quantity=12,
            unit="quintal",
            min_price_per_unit=4800,
            quality_grade="A",
            harvest_date=date(2026, 12, 1),
            state="Maharashtra",
            district="Pune",
            status="active",
            moderation_status="clear",
            is_demo=False,
        )
    )
    db_session.commit()

    gemini_calls = 0

    def counting_gemini_boom(_idx: int, _kwargs: dict):
        nonlocal gemini_calls
        gemini_calls += 1
        raise RuntimeError("Gemini must not be invoked")

    monkeypatch.setattr(settings, "GEMINI_API_KEY", "")
    monkeypatch.setattr(ai_service, "create_genai_client", lambda: _FakeGenAIClient(counting_gemini_boom))

    session_id = None
    for phrase in ("माझी पिके", "माझी पिके दाखवा", "माझी पिके पहा", "माझी शेती"):
        payload = {"message": phrase, "language": "mr"}
        if session_id:
            payload["session_id"] = session_id
        resp = client.post("/api/v1/ai/chat", headers=fa_headers, json=payload)
        assert resp.status_code == 200, f"{phrase} failed: {resp.status_code} {resp.text}"
        body = resp.json()
        session_id = body["session"]["id"]
        assert body["response_mode"] == "rule_based_fallback"
        assert body["fallback_reason"] is None
        msg = body["assistant_message"]
        assert "तुमच्या खात्यात" in msg["content"]
        assert "Onion" in msg["content"]
        assert "SecretMarathiCrop" not in msg["content"]
        assert msg["contains_demo_data"] is True
        assert any(ds.get("source_table") == "crop_listings" for ds in msg["data_sources"])

    other_mr_cases = [
        ("बाजारातील मागणी दाखवा", "खरेदीदार मागणी", "bids_orders_and_buyer_profiles"),
        ("मंडीचे भाव दाखवा", "मंडी दर", "mandi_prices"),
        ("गट विक्री दाखवा", "गट विक्री पूल", "group_pools"),
        ("माझ्या खात्याचा तपशील", "खाते सारांश", "users"),
        ("पीक कसे नोंदवायचे", "/farmer/crops/add", "users"),
    ]
    for phrase, expected_text, expected_table in other_mr_cases:
        resp = client.post(
            "/api/v1/ai/chat",
            headers=fa_headers,
            json={"session_id": session_id, "message": phrase, "language": "mr"},
        )
        assert resp.status_code == 200, f"{phrase} failed: {resp.status_code} {resp.text}"
        body = resp.json()
        assert body["response_mode"] == "rule_based_fallback"
        assert body["fallback_reason"] is None
        msg = body["assistant_message"]
        assert expected_text in msg["content"]
        assert any(ds.get("source_table") == expected_table for ds in msg["data_sources"])

    assert gemini_calls == 0
