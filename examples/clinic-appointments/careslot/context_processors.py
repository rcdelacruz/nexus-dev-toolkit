from django.conf import settings

from accounts.mock_auth import HOME


def environment(request):
    """For every template: the environment name (base.html shows a badge and keeps search engines out) and the
    signed-in mock user (Day 0, accounts/mock_auth.py) with their home screen."""
    user = getattr(request, "mock_user", None)
    return {
        "app_environment": settings.APP_ENVIRONMENT,
        "mock_user": user,
        "home_url": HOME[user["role"]] if user else "accounts:sign_in",
    }
