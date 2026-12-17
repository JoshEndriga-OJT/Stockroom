from pathlib import Path
from django.test import SimpleTestCase

SETTINGS = Path(__file__).resolve().parents[1] / 'stockroom' / 'settings.py'


class VercelSettings(SimpleTestCase):
    def test_vercel_does_not_fall_back_to_ephemeral_sqlite(self):
        import os, runpy
        from unittest.mock import patch
        from django.core.exceptions import ImproperlyConfigured
        with patch.dict(os.environ, {'VERCEL':'1','STOCKROOM_SECRET_KEY':'test-only'}, clear=True):
            with self.assertRaisesMessage(ImproperlyConfigured, 'DATABASE_URL'):
                runpy.run_path(str(SETTINGS))

    def test_postgres_connection_url_decodes_credentials_and_ssl(self):
        import os, runpy
        from unittest.mock import patch
        with patch.dict(os.environ, {'VERCEL':'1','VERCEL_URL':'stockroom-abc.vercel.app','STOCKROOM_SECRET_KEY':'test-only','DATABASE_URL':'postgresql://worker:p%40ss@db.example.com/stockroom?sslmode=require'}, clear=True):
            conf=runpy.run_path(str(SETTINGS))
            db=conf['DATABASES']['default']
            self.assertEqual((db['ENGINE'], db['PASSWORD'], db['OPTIONS']['sslmode']),('django.db.backends.postgresql','p@ss','require'))
            self.assertIn('stockroom-abc.vercel.app',conf['ALLOWED_HOSTS'])
            self.assertFalse(conf['DEBUG'])
