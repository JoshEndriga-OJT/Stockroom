from django.apps import AppConfig


class SupportDeskConfig(AppConfig):
    default_auto_field = 'django.db.models.BigAutoField'
    name = 'supportdesk'
    verbose_name = 'SupportDesk'

    def ready(self):
        from . import signals  # noqa: F401
