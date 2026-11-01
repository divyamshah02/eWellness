from django.urls import reverse

# One user, one role. Each role has exactly one home (frontend url name).
ROLE_HOME_URL_NAME = {
    'customer': 'customer-home',
    'vendor': 'vendor-home',
    'staff': 'staff-home',
}

ROLE_LABELS = {
    'customer': 'Customer',
    'vendor': 'Vendor',
    'staff': 'Staff',
}


def home_url_for(user):
    """Where a logged in user belongs. `/app/` redirects here."""
    name = ROLE_HOME_URL_NAME.get(getattr(user, 'role', None))
    return reverse(name) if name else reverse('login')
