from fastapi import APIRouter

from app.api.routes import browsers, ws

api_router = APIRouter()
api_router.include_router(browsers.router)
api_router.include_router(ws.router)
