from inventory import services

CUSTOMER = 'Customer'
AGENT = 'Agent'


def customer(user):
    return user.is_authenticated and user.is_active and not user.is_superuser and user.groups.filter(name=CUSTOMER).exists()


def staff(user):
    return services.can(user,(AGENT,))


def navigation(request):
    user = request.user
    return {'inventory_workspace':services.can(user), 'support_customer':customer(user),
            'support_staff':staff(user), 'settings_access':services.can(user,())}
