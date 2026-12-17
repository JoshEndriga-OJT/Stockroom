import os
from pathlib import Path
from urllib.parse import parse_qsl, unquote, urlsplit
from django.core.exceptions import ImproperlyConfigured

BASE_DIR = Path(__file__).resolve().parent.parent
ON_VERCEL = os.environ.get('VERCEL') == '1'
DEBUG = not ON_VERCEL and os.environ.get('STOCKROOM_DEBUG', '1') == '1'
SECRET_KEY = os.environ.get('STOCKROOM_SECRET_KEY') or ('django-insecure-local-development-only-stockroom' if DEBUG else '')
if not SECRET_KEY:
    raise ImproperlyConfigured('Set STOCKROOM_SECRET_KEY in production.')
ALLOWED_HOSTS = os.environ.get('STOCKROOM_HOSTS', 'localhost,127.0.0.1').split(',')
if ON_VERCEL:
    ALLOWED_HOSTS += [os.environ[k] for k in ('VERCEL_URL','VERCEL_PROJECT_PRODUCTION_URL','VERCEL_BRANCH_URL') if os.environ.get(k)]
INSTALLED_APPS = ['django.contrib.auth','django.contrib.contenttypes','django.contrib.sessions','django.contrib.messages','django.contrib.staticfiles','inventory']
MIDDLEWARE = ['django.middleware.security.SecurityMiddleware','django.contrib.sessions.middleware.SessionMiddleware','django.middleware.common.CommonMiddleware','django.middleware.csrf.CsrfViewMiddleware','django.contrib.auth.middleware.AuthenticationMiddleware','django.contrib.messages.middleware.MessageMiddleware','django.middleware.clickjacking.XFrameOptionsMiddleware']
ROOT_URLCONF = 'stockroom.urls'
WSGI_APPLICATION = 'stockroom.wsgi.application'
TEMPLATES = [{'BACKEND':'django.template.backends.django.DjangoTemplates','DIRS':[BASE_DIR/'templates'],'APP_DIRS':True,'OPTIONS':{'context_processors':['django.template.context_processors.request','django.contrib.auth.context_processors.auth','django.contrib.messages.context_processors.messages']}}]
DATABASES = {'default': {'ENGINE':'django.db.backends.sqlite3','NAME':os.environ.get('STOCKROOM_DB') or BASE_DIR/'stockroom.sqlite3','OPTIONS':{'transaction_mode':'IMMEDIATE','timeout':20}}}
if db_url := os.environ.get('DATABASE_URL'):
    url = urlsplit(db_url)
    if url.scheme not in ('postgres','postgresql') or not url.hostname or not url.path.lstrip('/'):
        raise ImproperlyConfigured('DATABASE_URL must point to a PostgreSQL database.')
    options = dict(parse_qsl(url.query))
    options.setdefault('sslmode', 'require')
    options.setdefault('connect_timeout', '10')
    DATABASES['default'] = {
        'ENGINE':'django.db.backends.postgresql', 'NAME':unquote(url.path.lstrip('/')),
        'USER':unquote(url.username or ''), 'PASSWORD':unquote(url.password or ''),
        'HOST':url.hostname, 'PORT':url.port or 5432, 'OPTIONS':options,
        'CONN_MAX_AGE':0, 'DISABLE_SERVER_SIDE_CURSORS':True,
    }
elif ON_VERCEL:
    raise ImproperlyConfigured('Set DATABASE_URL for Vercel; SQLite storage is not persistent there.')
DEFAULT_AUTO_FIELD = 'django.db.models.BigAutoField'
TEST_RUNNER = 'inventory.runner.FileDatabaseRunner'
USE_TZ = True
TIME_ZONE = 'UTC'
STATIC_URL = '/static/'
STATIC_ROOT = BASE_DIR/'collected-static'
STATICFILES_DIRS = [BASE_DIR/'static']
LOGIN_URL = '/login/'
LOGIN_REDIRECT_URL = '/'
LOGOUT_REDIRECT_URL = '/login/'
AUTH_PASSWORD_VALIDATORS = [{'NAME':'django.contrib.auth.password_validation.'+name} for name in ['UserAttributeSimilarityValidator','MinimumLengthValidator','CommonPasswordValidator','NumericPasswordValidator']]
SESSION_COOKIE_SECURE = CSRF_COOKIE_SECURE = not DEBUG
SECURE_SSL_REDIRECT = not DEBUG
SECURE_HSTS_SECONDS = 0 if DEBUG else 86400
if ON_VERCEL or os.environ.get('STOCKROOM_TRUST_PROXY') == '1':
    SECURE_PROXY_SSL_HEADER = ('HTTP_X_FORWARDED_PROTO', 'https')
DATA_UPLOAD_MAX_MEMORY_SIZE = 2_000_000
FILE_UPLOAD_MAX_MEMORY_SIZE = 1_000_000
