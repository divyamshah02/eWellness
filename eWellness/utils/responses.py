from rest_framework import status
from rest_framework.response import Response


def success_response(data=None, status_code=status.HTTP_200_OK, **extra):
    """Every JSON API returns the same envelope: success / data / error flags."""
    payload = {
        "success": True,
        "user_not_logged_in": False,
        "user_unauthorized": False,
        "data": data,
        "error": None,
    }
    payload.update(extra)
    return Response(payload, status=status_code)


def error_response(message, status_code=status.HTTP_400_BAD_REQUEST, **extra):
    payload = {
        "success": False,
        "user_not_logged_in": False,
        "user_unauthorized": False,
        "data": None,
        "error": message,
    }
    payload.update(extra)
    return Response(payload, status=status_code)


def first_serializer_error(serializer):
    """Flatten DRF serializer errors into one readable sentence."""
    for field, messages in serializer.errors.items():
        message = messages[0] if isinstance(messages, (list, tuple)) else messages
        if field in ("non_field_errors", "detail"):
            return str(message)
        return f"{field.replace('_', ' ').capitalize()}: {message}"
    return "Invalid request."
