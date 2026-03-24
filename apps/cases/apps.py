import os
import sys
import threading
import logging
from django.apps import AppConfig

logger = logging.getLogger(__name__)


class CasesConfig(AppConfig):
    default_auto_field = 'django.db.models.BigAutoField'
    name = 'apps.cases'
    verbose_name = 'QDR Cases'

    def ready(self):
        # Only start watcher in runserver, not in migrate/shell/etc.
        if not self._is_runserver():
            return

        # Avoid double start in runserver's auto-reloader
        if os.environ.get('QDR_WATCHER_STARTED'):
            return
        os.environ['QDR_WATCHER_STARTED'] = '1'

        thread = threading.Thread(target=self._start_watcher_and_import, daemon=True)
        thread.start()

    def _is_runserver(self):
        return 'runserver' in sys.argv

    def _start_watcher_and_import(self):
        import time
        # Wait for Django to fully initialize
        time.sleep(3)

        from django.conf import settings

        ini = settings.QDR_INI_CONFIG
        enable = ini.getboolean('file_watcher', 'enable_watcher', fallback=True)
        if not enable:
            logger.info('[QDR Watcher] Disabled in config.')
            return

        # Step 1: Initial import of existing files
        try:
            from apps.cases.services.import_service import run_import
            logger.info('[QDR Watcher] Running initial import scan...')
            new_cases = run_import()
            logger.info(f'[QDR Watcher] Initial import done. {new_cases} new case(s) created.')
        except Exception as e:
            logger.error(f'[QDR Watcher] Initial import failed: {e}')

        # Step 2: Start real-time file watcher
        try:
            from apps.cases.services.watcher_service import start_watching
            observer = start_watching()
            logger.info('[QDR Watcher] Real-time file monitoring started.')
        except Exception as e:
            logger.error(f'[QDR Watcher] Failed to start watcher: {e}')
            return

        # Step 3: Periodic fallback scan
        fallback_minutes = ini.getint('file_watcher', 'fallback_scan_interval_minutes', fallback=30)
        logger.info(f'[QDR Watcher] Fallback scan every {fallback_minutes} minutes.')

        while True:
            time.sleep(fallback_minutes * 60)
            try:
                from apps.cases.services.import_service import run_import
                new_cases = run_import()
                if new_cases > 0:
                    logger.info(f'[QDR Watcher] Fallback scan: {new_cases} new case(s).')
            except Exception as e:
                logger.error(f'[QDR Watcher] Fallback scan failed: {e}')
