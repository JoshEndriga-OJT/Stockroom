from pathlib import Path
from tempfile import TemporaryDirectory
from django.db import connections
from django.test.runner import DiscoverRunner
from django.test.utils import override_settings


class FileDatabaseRunner(DiscoverRunner):
    """Exercise SQLite's file locking and busy timeout across connections."""
    def run_tests(self, test_labels, **kwargs):
        connection = connections['default']
        if connection.vendor != 'sqlite':
            with override_settings(SECURE_SSL_REDIRECT=False, SESSION_COOKIE_SECURE=False, CSRF_COOKIE_SECURE=False):
                return super().run_tests(test_labels, **kwargs)
        original = connection.settings_dict['TEST']['NAME']
        from django.conf import settings
        scratch = settings.BASE_DIR / '.stockroom-tests'
        scratch.mkdir(exist_ok=True)
        with TemporaryDirectory(prefix='test-', dir=scratch) as directory:
            connection.settings_dict['TEST']['NAME'] = str(Path(directory)/'test.sqlite3')
            try:
                with override_settings(SECURE_SSL_REDIRECT=False, SESSION_COOKIE_SECURE=False, CSRF_COOKIE_SECURE=False):
                    return super().run_tests(test_labels, **kwargs)
            finally:
                connection.settings_dict['TEST']['NAME'] = original
