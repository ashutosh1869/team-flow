from fastapi import APIRouter

router = APIRouter()


@router.get("/health", tags=["Health"],summary="check API health",description="Check whether the TeamFlow API is running.")
def health_check():
    return {
        "status": "ok",
        "service": "TeamFlow API"
    }