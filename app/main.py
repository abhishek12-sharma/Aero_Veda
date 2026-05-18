from pathlib import Path

from fastapi import FastAPI, File, Header, HTTPException, Query, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from app.services.herbal_service import HerbalService
from app.services.image_service import ImageService
from app.services.user_service import UserService


BASE_DIR = Path(__file__).resolve().parent
STATIC_DIR = BASE_DIR / "static"
DATASET_DIR = BASE_DIR.parent / "dataset" / "herbel dataset"
METADATA_PATH = BASE_DIR / "data" / "plant_metadata.csv"
USER_DB_PATH = BASE_DIR / "data" / "aeroveda.db"


class RegisterPayload(BaseModel):
    name: str
    email: str
    password: str
    plan: str = "free"


class LoginPayload(BaseModel):
    email: str
    password: str


class UpgradePayload(BaseModel):
    plan: str


class AdminAccessPayload(BaseModel):
    plan: str | None = None
    role: str | None = None

app = FastAPI(
    title="Aero-Veda",
    description="Herbal dataset explorer powered by the provided image dataset and medicinal plant guides",
    version="1.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

herbal_service = HerbalService(DATASET_DIR, METADATA_PATH)
image_service = ImageService(herbal_service)
user_service = UserService(USER_DB_PATH)

app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")
app.mount("/dataset-media", StaticFiles(directory=DATASET_DIR.parent), name="dataset-media")


@app.get("/", include_in_schema=False)
async def root() -> FileResponse:
    return FileResponse(STATIC_DIR / "index.html")


@app.get("/plants", include_in_schema=False)
async def plants_page() -> FileResponse:
    return FileResponse(STATIC_DIR / "plants.html")


@app.get("/problems", include_in_schema=False)
async def problems_page() -> FileResponse:
    return FileResponse(STATIC_DIR / "problems.html")


@app.get("/identify", include_in_schema=False)
async def identify_page() -> FileResponse:
    return FileResponse(STATIC_DIR / "identify.html")


@app.get("/membership", include_in_schema=False)
async def membership_page() -> FileResponse:
    return FileResponse(STATIC_DIR / "membership.html")


@app.get("/plant", include_in_schema=False)
async def plant_page() -> FileResponse:
    return FileResponse(STATIC_DIR / "plant.html")


@app.get("/admin", include_in_schema=False)
async def admin_page() -> FileResponse:
    return FileResponse(STATIC_DIR / "admin.html")


@app.get("/api/health")
async def health() -> dict:
    return {
        "status": "ok",
        "project": "Aero-Veda",
        "dataset_root": str(DATASET_DIR),
        "metadata_path": str(METADATA_PATH),
        "user_db": str(USER_DB_PATH),
    }


@app.get("/api/plants")
async def get_plants() -> dict:
    return {"plants": herbal_service.list_plants()}


@app.get("/api/membership/plans")
async def membership_plans() -> dict:
    return {"plans": user_service.list_membership_plans()}


@app.get("/api/search")
async def search_plants(q: str = Query(..., min_length=1)) -> dict:
    return {"query": q, "results": herbal_service.search(q)}


@app.get("/api/plants/{plant_id}")
async def get_plant(plant_id: int) -> dict:
    plant = herbal_service.get_plant(plant_id)
    if plant is None:
        raise HTTPException(status_code=404, detail="Plant not found.")
    return {"plant": plant}


@app.get("/api/problems")
async def search_problems(q: str = Query(..., min_length=1)) -> dict:
    return {"query": q, "results": herbal_service.search_by_problem(q)}


@app.post("/api/identify")
async def identify_plant(file: UploadFile = File(...)) -> dict:
    return await image_service.identify(file)


@app.post("/api/auth/register")
async def register(payload: RegisterPayload) -> dict:
    try:
        return user_service.register_user(
            name=payload.name,
            email=payload.email,
            password=payload.password,
            plan=payload.plan if payload.plan in {"free", "premium"} else "free",
        )
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error)) from error


@app.post("/api/auth/login")
async def login(payload: LoginPayload) -> dict:
    try:
        return user_service.login_user(payload.email, payload.password)
    except ValueError as error:
        raise HTTPException(status_code=401, detail=str(error)) from error


@app.get("/api/auth/me")
async def auth_me(authorization: str | None = Header(default=None)) -> dict:
    token = _require_token(authorization)
    user = _require_user(token)
    return {"user": user}


@app.post("/api/auth/logout")
async def logout(authorization: str | None = Header(default=None)) -> dict:
    token = _extract_bearer_token(authorization)
    if token is not None:
        user_service.logout(token)
    return {"success": True}


@app.post("/api/auth/upgrade")
async def upgrade_membership(
    payload: UpgradePayload,
    authorization: str | None = Header(default=None),
) -> dict:
    token = _require_token(authorization)

    try:
        user = user_service.upgrade_to_plan(token, payload.plan)
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error)) from error

    return {
        "success": True,
        "message": f"{user['plan_details']['label']} activated.",
        "user": user,
    }


@app.get("/api/premium/insights")
async def premium_insights(
    q: str = Query(..., min_length=1),
    authorization: str | None = Header(default=None),
) -> dict:
    token = _extract_bearer_token(authorization)
    if token is None or not user_service.is_premium(token):
        raise HTTPException(status_code=403, detail="Premium membership required.")

    results = herbal_service.search_by_problem(q)[:3]
    premium_cards = [
        {
            "title": plant["name"],
            "scientific_name": plant["scientific_name"],
            "why_it_matches": plant["diseases"][:3],
            "care_plan": plant["how_to_prepare"][:2] + plant["first_aid"][:1],
            "risk_note": plant["specific_instructions"][:2] or ["Use carefully and verify dosage before personal use."],
            "pairing_match": [
                item for item in plant["diseases"][:1] + plant["first_aid"][:1]
            ] or ["Pair with guided dosage tracking for safer herbal use."],
            "timeline": [
                "Day 1-3: Observe tolerance and response.",
                "Day 4-10: Continue only if symptoms improve.",
                "Escalate to professional care if symptoms persist.",
            ],
            "best_window": "Morning or evening use depending on preparation method.",
            "confidence_score": min(98, 76 + len(plant["diseases"]) * 4),
        }
        for plant in results
    ]

    return {
        "query": q,
        "overview": {
            "summary": f"Aero-Veda analyzed {len(premium_cards)} stronger medicinal matches for '{q}'.",
            "regimen_window": "Recommended review cycle: 7 to 14 days.",
            "risk_level": "Moderate",
        },
        "insights": premium_cards,
        "member_features": [
            "AI treatment timeline",
            "Contraindication radar",
            "Plant pairing intelligence",
            "Priority preparation guidance",
        ],
    }


@app.get("/api/admin/users")
async def admin_users(authorization: str | None = Header(default=None)) -> dict:
    _require_admin(authorization)
    return {"users": user_service.list_users()}


@app.get("/api/admin/sessions")
async def admin_sessions(authorization: str | None = Header(default=None)) -> dict:
    _require_admin(authorization)
    return {"sessions": user_service.list_active_sessions()}


@app.post("/api/admin/users/{user_id}/ban")
async def admin_ban_user(user_id: int, authorization: str | None = Header(default=None)) -> dict:
    token = _require_admin(authorization)
    try:
        user = user_service.set_user_status(token, user_id, "banned")
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error)) from error
    return {"success": True, "user": user}


@app.post("/api/admin/users/{user_id}/unban")
async def admin_unban_user(user_id: int, authorization: str | None = Header(default=None)) -> dict:
    token = _require_admin(authorization)
    try:
        user = user_service.set_user_status(token, user_id, "active")
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error)) from error
    return {"success": True, "user": user}


@app.post("/api/admin/users/{user_id}/access")
async def admin_update_access(
    user_id: int,
    payload: AdminAccessPayload,
    authorization: str | None = Header(default=None),
) -> dict:
    token = _require_admin(authorization)
    try:
        user = user_service.update_user_access(
            token,
            user_id,
            plan=payload.plan,
            role=payload.role,
        )
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error)) from error
    return {"success": True, "user": user}


def _extract_bearer_token(authorization: str | None) -> str | None:
    if not authorization:
        return None
    prefix = "Bearer "
    if authorization.startswith(prefix):
        return authorization[len(prefix) :].strip()
    return None


def _require_token(authorization: str | None) -> str:
    token = _extract_bearer_token(authorization)
    if token is None:
        raise HTTPException(status_code=401, detail="Authentication required.")
    return token


def _require_user(token: str) -> dict:
    user = user_service.get_user_by_token(token)
    if user is None:
        raise HTTPException(status_code=401, detail="Invalid session.")
    return user


def _require_admin(authorization: str | None) -> str:
    token = _require_token(authorization)
    user = _require_user(token)
    if user["role"] != "admin":
        raise HTTPException(status_code=403, detail="Admin access required.")
    return token
