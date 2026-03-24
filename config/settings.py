import os
import configparser
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent

# --- Read INI config ---
INI_PATH = BASE_DIR / 'config' / 'qdr_tracking.ini'
ini_config = configparser.ConfigParser()
ini_config.read(str(INI_PATH), encoding='utf-8')

SECRET_KEY = 'django-insecure-qdr-tracking-change-in-production-!@#$%^&*()'

DEBUG = True

ALLOWED_HOSTS = ['*']

INSTALLED_APPS = [
    'django.contrib.contenttypes',
    'django.contrib.sessions',
    'django.contrib.messages',
    'django.contrib.staticfiles',
    'apps.users',
    'apps.cases',
]

MIDDLEWARE = [
    'django.middleware.security.SecurityMiddleware',
    'whitenoise.middleware.WhiteNoiseMiddleware',
    'django.contrib.sessions.middleware.SessionMiddleware',
    'django.middleware.common.CommonMiddleware',
    'django.middleware.csrf.CsrfViewMiddleware',
    'django.contrib.messages.middleware.MessageMiddleware',
    'django.middleware.clickjacking.XFrameOptionsMiddleware',
]

ROOT_URLCONF = 'config.urls'

TEMPLATES = [
    {
        'BACKEND': 'django.template.backends.django.DjangoTemplates',
        'DIRS': [BASE_DIR / 'templates'],
        'APP_DIRS': True,
        'OPTIONS': {
            'context_processors': [
                'django.template.context_processors.debug',
                'django.template.context_processors.request',
                'django.contrib.messages.context_processors.messages',
            ],
        },
    },
]

WSGI_APPLICATION = 'config.wsgi.application'

# --- Database from INI ---
db_engine = ini_config.get('database', 'engine', fallback='postgresql')
db_name = ini_config.get('database', 'name', fallback='budget_system')
db_host = ini_config.get('database', 'host', fallback='192.168.56.101')
db_port = ini_config.get('database', 'port', fallback='5432')
db_user = ini_config.get('database', 'user', fallback='postgres')
db_password = ini_config.get('database', 'password', fallback='0000')

if db_engine == 'postgresql':
    django_engine = 'django.db.backends.postgresql'
elif db_engine in ('mssql', 'sqlserver'):
    django_engine = 'mssql'
else:
    django_engine = 'django.db.backends.postgresql'

db_schema = ini_config.get('database', 'schema', fallback='public')

DATABASES = {
    'default': {
        'ENGINE': django_engine,
        'NAME': db_name,
        'USER': db_user,
        'PASSWORD': db_password,
        'HOST': db_host,
        'PORT': db_port,
    }
}

LANGUAGE_CODE = 'en-us'
TIME_ZONE = 'Asia/Shanghai'
USE_I18N = True
USE_TZ = True

STATIC_URL = '/static/'
STATICFILES_DIRS = [BASE_DIR / 'static']
STATIC_ROOT = BASE_DIR / 'staticfiles'
if DEBUG:
    STATICFILES_STORAGE = 'django.contrib.staticfiles.storage.StaticFilesStorage'
else:
    STATICFILES_STORAGE = 'whitenoise.storage.CompressedManifestStaticFilesStorage'

DEFAULT_AUTO_FIELD = 'django.db.models.BigAutoField'

# --- Session settings (cookie-based, no database table needed) ---
SESSION_ENGINE = 'django.contrib.sessions.backends.signed_cookies'
SESSION_COOKIE_AGE = 86400  # 24 hours

# --- Login URL ---
LOGIN_URL = '/users/login/'

# --- Email from INI ---
EMAIL_HOST = ini_config.get('email', 'smtp_host', fallback='localhost')
EMAIL_PORT = ini_config.getint('email', 'smtp_port', fallback=25)
EMAIL_USE_TLS = ini_config.getboolean('email', 'smtp_use_tls', fallback=False)
DEFAULT_FROM_EMAIL = ini_config.get('email', 'from_email', fallback='qdr-system@company.com')

# --- QDR data source config (expose for services) ---
QDR_INI_CONFIG = ini_config

# --- Logging ---
LOGGING = {
    'version': 1,
    'disable_existing_loggers': False,
    'formatters': {
        'verbose': {
            'format': '{asctime} {levelname} {name} {message}',
            'style': '{',
        },
    },
    'handlers': {
        'console': {
            'class': 'logging.StreamHandler',
            'formatter': 'verbose',
        },
        'file': {
            'class': 'logging.FileHandler',
            'filename': str(BASE_DIR / 'logs' / 'qdr_system.log'),
            'formatter': 'verbose',
            'encoding': 'utf-8',
        },
    },
    'root': {
        'handlers': ['console'],
        'level': 'INFO',
    },
    'loggers': {
        'apps': {
            'handlers': ['console'],
            'level': 'DEBUG',
            'propagate': False,
        },
    },
}

# Create logs directory
(BASE_DIR / 'logs').mkdir(exist_ok=True)
