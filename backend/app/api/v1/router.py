"""Aggregate /api/v1 router."""

from fastapi import APIRouter

from app.api.v1 import auth, health, models, workspaces

api_v1_router = APIRouter(prefix="/api/v1")
api_v1_router.include_router(health.router)
api_v1_router.include_router(auth.router)
api_v1_router.include_router(workspaces.router)
api_v1_router.include_router(workspaces.invites_router)
api_v1_router.include_router(models.router)
