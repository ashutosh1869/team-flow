from app.core.config import get_settings


def get_app_info():
    settings=get_settings()

    return{
        "app_name": settings.app_name,
        "environment": settings.environment,
        "api_version": settings.api_version
    }