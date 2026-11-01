from django.contrib.auth.views import redirect_to_login
from django.shortcuts import render

from utils.roles import ROLE_LABELS, home_url_for


def render_not_accessible(request, required_roles=None, status=403):
    """The shared 'not accessible' page. Shown whenever a user opens a page that
    is not under their responsibility."""
    user = request.user
    context = {
        'variant': 'forbidden',
        'code': status,
        'required_roles': [ROLE_LABELS.get(r, r.title()) for r in (required_roles or [])],
        'current_role_label': ROLE_LABELS.get(getattr(user, 'role', ''), '') if user.is_authenticated else '',
        'home_url': home_url_for(user) if user.is_authenticated else '/login/',
    }
    return render(request, 'errors/not_accessible.html', context, status=status)


class RoleRequiredMixin:
    """Guard for FrontEnd pages.

    - anonymous         -> login page (with ?next=)
    - wrong role        -> not accessible page (403)
    - staff w/o permission code -> not accessible page (403)
    """
    allowed_roles = ()
    required_permission = None  # staff permission code, e.g. StaffProfile.PERM_FINANCE

    def dispatch(self, request, *args, **kwargs):
        user = request.user
        if not user.is_authenticated:
            return redirect_to_login(request.get_full_path(), login_url='/login/')

        if self.allowed_roles and user.role not in self.allowed_roles:
            return render_not_accessible(request, self.allowed_roles)

        if self.required_permission and user.role == 'staff':
            profile = getattr(user, 'staff_profile', None)
            if not user.is_superuser and not (profile and profile.has_permission(self.required_permission)):
                return render_not_accessible(request, self.allowed_roles)

        return super().dispatch(request, *args, **kwargs)
