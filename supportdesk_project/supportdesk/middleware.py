from django.shortcuts import redirect
from .models import Profile


class PasswordChangeRequiredMiddleware:
    """Keep seeded accounts in the password-change flow until updated."""
    allowed = ('/supportdesk/password/change/', '/supportdesk/logout/', '/supportdesk/login/', '/supportdesk/register/', '/supportdesk/password-reset/')

    def __init__(self, get_response): self.get_response = get_response

    def __call__(self, request):
        if request.path.startswith('/supportdesk/') and request.user.is_authenticated and not request.path.startswith(self.allowed):
            profile, _ = Profile.objects.get_or_create(user=request.user)
            if profile.must_change_password:
                return redirect('supportdesk:password_change')
        return self.get_response(request)
