import os
import time
import logging
import threading

from django.conf import settings
from watchdog.observers import Observer
from watchdog.events import FileSystemEventHandler

logger = logging.getLogger(__name__)


class QdrFileHandler(FileSystemEventHandler):
    def __init__(self, keyword, stable_seconds=5):
        self.keyword = keyword
        self.stable_seconds = stable_seconds
        self._processing = set()
        self._lock = threading.Lock()

    def on_created(self, event):
        if event.is_directory:
            return
        file_path = event.src_path
        fname = os.path.basename(file_path)

        if not fname.lower().endswith(('.xls', '.xlsx')):
            return
        if self.keyword not in fname:
            return

        with self._lock:
            if file_path in self._processing:
                return
            self._processing.add(file_path)

        threading.Thread(target=self._process_file, args=(file_path,), daemon=True).start()

    def _process_file(self, file_path):
        try:
            self._wait_for_stable(file_path)
            logger.info(f"New QDR file detected: {file_path}")

            from apps.cases.services.import_service import run_import
            run_import(file_path=file_path)

        except Exception as e:
            logger.error(f"Error processing file {file_path}: {e}")
        finally:
            with self._lock:
                self._processing.discard(file_path)

    def _wait_for_stable(self, file_path):
        prev_size = -1
        while True:
            if not os.path.exists(file_path):
                raise FileNotFoundError(f"File disappeared: {file_path}")
            current_size = os.path.getsize(file_path)
            if current_size == prev_size:
                break
            prev_size = current_size
            time.sleep(self.stable_seconds)


class MappingFileHandler(FileSystemEventHandler):
    def __init__(self, mapping_file_name, stable_seconds=5):
        self.mapping_file_name = mapping_file_name
        self.stable_seconds = stable_seconds

    def on_created(self, event):
        self._handle(event)

    def on_modified(self, event):
        self._handle(event)

    def _handle(self, event):
        if event.is_directory:
            return
        fname = os.path.basename(event.src_path)
        if fname != self.mapping_file_name:
            return

        time.sleep(self.stable_seconds)
        logger.info(f"Mapping file updated: {event.src_path}")


def start_watching():
    ini = settings.QDR_INI_CONFIG

    qdr_folder = ini.get('data_source', 'qdr_source_folder', fallback='')
    mapping_folder = ini.get('data_source', 'mapping_source_folder', fallback='')
    keyword = ini.get('data_source', 'qdr_file_keyword', fallback='QDRAndCQDR')
    mapping_file = ini.get('data_source', 'mapping_file_name', fallback='ASM_Yield_Reference.xlsx')
    stable_seconds = ini.getint('file_watcher', 'file_stable_seconds', fallback=5)

    observer = Observer()

    if os.path.isdir(qdr_folder):
        qdr_handler = QdrFileHandler(keyword, stable_seconds)
        observer.schedule(qdr_handler, qdr_folder, recursive=False)
        logger.info(f"Watching QDR folder: {qdr_folder}")
    else:
        logger.warning(f"QDR source folder not accessible: {qdr_folder}")

    if os.path.isdir(mapping_folder):
        mapping_handler = MappingFileHandler(mapping_file, stable_seconds)
        observer.schedule(mapping_handler, mapping_folder, recursive=False)
        logger.info(f"Watching mapping folder: {mapping_folder}")
    else:
        logger.warning(f"Mapping source folder not accessible: {mapping_folder}")

    observer.start()
    return observer
