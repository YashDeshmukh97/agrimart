from pathlib import Path

from fastapi.testclient import TestClient

from app.core.config import settings


def _register_user(client: TestClient, phone: str, role: str = "farmer") -> dict:
    res = client.post(
        "/api/v1/auth/register",
        json={
            "full_name": f"Test {role.title()}",
            "phone": phone,
            "password": "Password123!",
            "role": role,
            "preferred_language": "en",
            "state": "Maharashtra",
            "district": "Nashik",
        },
    )
    assert res.status_code == 201, res.text
    return res.json()


def test_profile_email_add_update_and_uniqueness(client: TestClient):
    u1 = _register_user(client, "9855550001", role="farmer")
    u2 = _register_user(client, "9855550002", role="buyer")
    h1 = {"Authorization": f"Bearer {u1['access_token']}"}
    h2 = {"Authorization": f"Bearer {u2['access_token']}"}

    # Add email to user 1
    r1 = client.put(
        "/api/v1/profile",
        headers=h1,
        json={
            "full_name": "Test Farmer",
            "email": "FarmerOne@Example.com",
            "preferred_language": "en",
            "state": "Maharashtra",
            "district": "Nashik",
        },
    )
    assert r1.status_code == 200, r1.text
    assert r1.json()["email"] == "farmerone@example.com"

    # Duplicate email on user 2 is rejected with 409
    r2 = client.put(
        "/api/v1/profile",
        headers=h2,
        json={
            "full_name": "Test Buyer",
            "email": "farmerone@example.com",
            "preferred_language": "en",
            "state": "Maharashtra",
            "district": "Pune",
        },
    )
    assert r2.status_code == 409
    assert r2.json()["code"] == "EMAIL_ALREADY_EXISTS"

    # Clearing email to empty string sets email to None
    r3 = client.put(
        "/api/v1/profile",
        headers=h1,
        json={
            "full_name": "Test Farmer",
            "email": "",
            "preferred_language": "en",
            "state": "Maharashtra",
            "district": "Nashik",
        },
    )
    assert r3.status_code == 200
    assert r3.json()["email"] is None


def test_crop_image_upload_validation_serving_and_listing(
    client: TestClient, tmp_path: Path, monkeypatch
):
    monkeypatch.setattr(settings, "UPLOAD_DIR", str(tmp_path / "uploads"))

    farmer = _register_user(client, "9855550003", role="farmer")
    buyer = _register_user(client, "9855550004", role="buyer")
    f_headers = {"Authorization": f"Bearer {farmer['access_token']}"}
    b_headers = {"Authorization": f"Bearer {buyer['access_token']}"}

    # Buyer cannot upload crop images (403)
    png_bytes = b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR"
    r_buyer = client.post(
        "/api/v1/crops/upload-image",
        headers=b_headers,
        files={"file": ("onion.png", png_bytes, "image/png")},
    )
    assert r_buyer.status_code == 403

    # Spoofed/invalid magic bytes rejected (415)
    r_bad = client.post(
        "/api/v1/crops/upload-image",
        headers=f_headers,
        files={"file": ("fake.jpg", b"not-an-image", "image/jpeg")},
    )
    assert r_bad.status_code == 415

    # Oversized file (> 5 MB) rejected (413)
    oversized = b"\xff\xd8\xff" + (b"0" * (settings.MAX_CROP_IMAGE_UPLOAD_BYTES + 1))
    r_big = client.post(
        "/api/v1/crops/upload-image",
        headers=f_headers,
        files={"file": ("huge.jpg", oversized, "image/jpeg")},
    )
    assert r_big.status_code == 413

    # Valid PNG upload succeeds and is served back
    r_ok = client.post(
        "/api/v1/crops/upload-image",
        headers=f_headers,
        files={"file": ("onion.png", png_bytes, "image/png")},
    )
    assert r_ok.status_code == 201, r_ok.text
    body = r_ok.json()
    assert body["url"].startswith("/api/v1/crops/uploads/")
    assert body["url"].endswith(".png")
    assert body["content_type"] == "image/png"
    assert body["size_bytes"] == len(png_bytes)

    r_get = client.get(body["url"])
    assert r_get.status_code == 200
    assert r_get.content == png_bytes

    # Path traversal / invalid filename returns 404
    assert client.get("/api/v1/crops/uploads/..%2Fsecret.png").status_code == 404

    # Farmer can create a crop listing referencing the uploaded image URL
    r_crop = client.post(
        "/api/v1/crops",
        headers=f_headers,
        json={
            "crop_name": "Red Onion",
            "category": "Vegetables",
            "quantity": 15,
            "unit": "quintal",
            "min_price_per_unit": 2200,
            "quality_grade": "A",
            "harvest_date": "2026-12-15",
            "state": "Maharashtra",
            "district": "Nashik",
            "image_urls": [body["url"]],
            "status": "active",
        },
    )
    assert r_crop.status_code == 201, r_crop.text
    assert r_crop.json()["image_urls"] == [body["url"]]
