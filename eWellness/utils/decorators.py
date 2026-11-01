import logging
from functools import wraps

from rest_framework import status
from rest_framework.response import Response

from .exceptions import ServiceError

logger = logging.getLogger(__name__)


def handle_exceptions(view_func):
    """Decorator to handle exceptions in API views.

    ServiceError -> clean 4xx message. Anything else -> logged 500.
    """
    @wraps(view_func)
    def _wrapped_view(self, request, *args, **kwargs):
        try:
            return view_func(self, request, *args, **kwargs)
        except ServiceError as ex:
            payload = {
                "success": False,
                "user_not_logged_in": False,
                "user_unauthorized": ex.status_code == status.HTTP_403_FORBIDDEN,
                "data": None,
                "error": ex.message,
            }
            payload.update(ex.extra)
            return Response(payload, status=ex.status_code)
        except Exception as ex:
            logger.error(ex, exc_info=True)
            return Response(
                {
                    "success": False,
                    "user_not_logged_in": False,
                    "user_unauthorized": False,
                    "data": None,
                    "error": "Something went wrong. Please try again.",
                    "debug_error": str(ex),
                },
                status=status.HTTP_500_INTERNAL_SERVER_ERROR
            )
    return _wrapped_view


def check_authentication(required_role=None):
    '''Checks if user is logged in or not.
    If required_role is passed (as str or list), will check for that as well.'''
    def decorator(view_func):
        @wraps(view_func)
        def _wrapped_view(self, request, *args, **kwargs):
            user = request.user

            if not user.is_authenticated:
                return Response(
                    {
                        "success": False,
                        "user_not_logged_in": True,
                        "user_unauthorized": False,
                        "data": None,
                        "error": "User not authenticated"
                    }, status=status.HTTP_401_UNAUTHORIZED
                )

            if required_role:
                # Convert to list if it's a string
                allowed_roles = required_role if isinstance(required_role, (list, tuple, set)) else [required_role]

                if getattr(user, "role", None) not in allowed_roles:
                    return Response(
                        {
                            "success": False,
                            "user_not_logged_in": False,
                            "user_unauthorized": True,
                            "data": None,
                            "error": "You do not have access to this resource."
                        }, status=status.HTTP_403_FORBIDDEN
                    )

            return view_func(self, request, *args, **kwargs)

        return _wrapped_view
    return decorator
