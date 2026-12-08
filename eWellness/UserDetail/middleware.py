from urllib.parse import quote, urlparse

from django.http import JsonResponse
from django.shortcuts import redirect

from . import services

# Paths a customer may reach before entering the passcode. Payment links sign the owner in with
# their own secret token, so the payment page and its api stay reachable.
EXEMPT_PREFIXES = (
    '/static/', '/media/', '/admin/', '/login/', '/admin-login/', '/logout/', '/passcode/',
    '/auth-api/', '/payment-api/', '/pay/', '/not-accessible/', '/favicon',
)


def _came_from_inside_app(request):
    """True when the request follows a link or redirect from one of our own pages."""
    referer = request.META.get('HTTP_REFERER', '')
    return bool(referer) and urlparse(referer).netloc == request.get_host()


class CustomerPasscodeMiddleware:
    """Server side passcode gate for customers.

    A customer session only counts as unlocked when the session itself holds a recent passcode
    check, so editing the url or replaying an api call cannot skip the passcode screen.
    Opening /app/ from outside the app (a fresh launch, bookmark or typed address) asks for the passcode
    again. Reaching /app/ from inside the app, such as the logo, must not: the customer has just entered
    it, and clearing it here sent them back to the passcode screen a second time.
    """

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        user = request.user
        path = request.path

        if services.needs_passcode(user) and not path.startswith(EXEMPT_PREFIXES):
            if path == '/app/' and not _came_from_inside_app(request):
                services.clear_passcode_verified(request)

            if not services.is_passcode_verified(request, user):
                first_segment = path.split('/')[1] if path.count('/') > 1 else ''
                if first_segment.endswith('-api'):
                    return JsonResponse({
                        'success': False,
                        'user_not_logged_in': False,
                        'user_unauthorized': False,
                        'passcode_required': True,
                        'data': None,
                        'error': 'Enter your passcode to continue.',
                        'redirect_url': '/passcode/',
                    }, status=403)
                target = request.get_full_path() if path != '/app/' else ''
                return redirect('/passcode/' + (f'?next={quote(target)}' if target else ''))

        return self.get_response(request)
