from django.conf import settings


def app_urls(request):
    return {"react_app_url": settings.REACT_APP_URL}
