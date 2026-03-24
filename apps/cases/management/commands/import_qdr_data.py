import logging
from django.core.management.base import BaseCommand
from apps.cases.services.import_service import run_import

logger = logging.getLogger(__name__)


class Command(BaseCommand):
    help = 'Scan QDR source folder and import new Excel files'

    def handle(self, *args, **options):
        self.stdout.write('Starting QDR data import...')
        try:
            new_cases = run_import()
            self.stdout.write(self.style.SUCCESS(
                f'Import completed. {new_cases} new case(s) created.'
            ))
        except Exception as e:
            self.stdout.write(self.style.ERROR(f'Import failed: {e}'))
            logger.error(f'Import command failed: {e}', exc_info=True)
