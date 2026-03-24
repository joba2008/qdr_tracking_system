import time
import logging
from django.core.management.base import BaseCommand
from django.conf import settings
from apps.cases.services.watcher_service import start_watching
from apps.cases.services.import_service import run_import

logger = logging.getLogger(__name__)


class Command(BaseCommand):
    help = 'Watch QDR source folders for new files and auto-import'

    def handle(self, *args, **options):
        ini = settings.QDR_INI_CONFIG
        enable = ini.getboolean('file_watcher', 'enable_watcher', fallback=True)
        fallback_minutes = ini.getint('file_watcher', 'fallback_scan_interval_minutes', fallback=30)

        if not enable:
            self.stdout.write(self.style.WARNING('File watcher is disabled in config.'))
            return

        self.stdout.write('Starting QDR folder watcher...')
        observer = start_watching()

        self.stdout.write(self.style.SUCCESS(
            f'Watcher started. Fallback scan every {fallback_minutes} minutes.'
        ))

        try:
            last_scan = time.time()
            while True:
                time.sleep(10)
                elapsed = time.time() - last_scan
                if elapsed >= fallback_minutes * 60:
                    self.stdout.write('Running fallback scan...')
                    try:
                        new_cases = run_import()
                        self.stdout.write(f'Fallback scan done. {new_cases} new case(s).')
                    except Exception as e:
                        logger.error(f'Fallback scan failed: {e}')
                    last_scan = time.time()
        except KeyboardInterrupt:
            self.stdout.write('Stopping watcher...')
            observer.stop()
        observer.join()
        self.stdout.write(self.style.SUCCESS('Watcher stopped.'))
