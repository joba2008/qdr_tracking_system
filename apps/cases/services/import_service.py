import os
import hashlib
import logging
from datetime import datetime
from decimal import Decimal, InvalidOperation

import pandas as pd
from django.conf import settings
from django.utils import timezone

from apps.cases.models import SourceFile, RawQdrRecord

logger = logging.getLogger(__name__)


def load_data_source_config():
    ini = settings.QDR_INI_CONFIG
    return {
        'qdr_source_folder': ini.get('data_source', 'qdr_source_folder', fallback=''),
        'qdr_file_keyword': ini.get('data_source', 'qdr_file_keyword', fallback='QDRAndCQDR'),
        'mapping_source_folder': ini.get('data_source', 'mapping_source_folder', fallback=''),
        'mapping_file_name': ini.get('data_source', 'mapping_file_name', fallback='ASM_Yield_Reference.xlsx'),
        'mapping_sheet_name': ini.get('data_source', 'mapping_sheet_name', fallback='Reject_Code'),
    }


def compute_file_hash(file_path):
    h = hashlib.sha256()
    with open(file_path, 'rb') as f:
        for chunk in iter(lambda: f.read(8192), b''):
            h.update(chunk)
    return h.hexdigest()


def scan_qdr_source_files(source_folder, keyword):
    if not os.path.isdir(source_folder):
        logger.warning(f"Source folder does not exist: {source_folder}")
        return []

    files = []
    for fname in os.listdir(source_folder):
        if keyword in fname and fname.lower().endswith(('.xls', '.xlsx')):
            full_path = os.path.join(source_folder, fname)
            if os.path.isfile(full_path):
                files.append(full_path)
    return sorted(files)


def load_mapping_excel(config):
    mapping_folder = config['mapping_source_folder']
    mapping_file = config['mapping_file_name']
    sheet_name = config['mapping_sheet_name']
    full_path = os.path.join(mapping_folder, mapping_file)

    if not os.path.isfile(full_path):
        logger.warning(f"Mapping file not found: {full_path}")
        return {}, {}

    df = pd.read_excel(full_path, sheet_name=sheet_name, dtype=str)
    df = df.fillna('')

    # Step 1 mapping: Stage -> (Station, Type.S)
    stage_mapping = {}
    # Step 2 mapping: (Stage, PTI Defect Code) -> Defect Mode
    defect_mapping = {}

    for _, row in df.iterrows():
        stage = str(row.get('Stage', '')).strip()
        station = str(row.get('Station', '')).strip()
        type_s = str(row.get('Type.S', '')).strip()
        pti_code = str(row.get('PTI Defect Code', '')).strip()
        defect_mode = str(row.get('Defect Mode', '')).strip()

        if stage and stage not in stage_mapping:
            stage_mapping[stage] = {'station': station, 'type_s': type_s}

        if stage and pti_code:
            defect_mapping[(stage, pti_code)] = defect_mode

    logger.info(f"Mapping loaded: {len(stage_mapping)} stages, {len(defect_mapping)} defect codes")
    return stage_mapping, defect_mapping


def parse_qdr_excel(file_path):
    try:
        if file_path.lower().endswith('.xls'):
            df = pd.read_excel(file_path, engine='xlrd', dtype=str)
        else:
            df = pd.read_excel(file_path, engine='openpyxl', dtype=str)
        df = df.fillna('')
        return df
    except Exception as e:
        logger.error(f"Failed to parse Excel file {file_path}: {e}")
        raise


def normalize_raw_record(code_value):
    code = str(code_value).strip()
    if 'CQHD' in code:
        return 'CQDR'
    elif 'CRHD' in code:
        return 'QDR'
    return ''


def apply_reject_code_mapping(record_dict, stage_mapping, defect_mapping):
    location = str(record_dict.get('mes_scrap_location', '')).strip()
    scrap_code = str(record_dict.get('mes_scrap_code', '')).strip()

    result = {'station': '', 'type_s': '', 'defect_mode': ''}

    # Step 1: MES_Scrap_Location -> Stage -> Station + Type.S
    if location in stage_mapping:
        result['station'] = stage_mapping[location]['station']
        result['type_s'] = stage_mapping[location]['type_s']

    # Step 2: (MES_Scrap_Location, MES_Scrap_Code) -> (Stage, PTI Defect Code) -> Defect Mode
    defect_key = (location, scrap_code)
    if defect_key in defect_mapping:
        result['defect_mode'] = defect_mapping[defect_key]

    return result


def safe_decimal(value):
    try:
        v = str(value).strip()
        if not v:
            return None
        return Decimal(v)
    except (InvalidOperation, ValueError):
        return None


def safe_datetime(value):
    v = str(value).strip()
    if not v:
        return None
    for fmt in ('%Y/%m/%d %H:%M:%S', '%Y-%m-%d %H:%M:%S', '%Y/%m/%d %H:%M', '%Y-%m-%d %H:%M'):
        try:
            dt = datetime.strptime(v, fmt)
            return timezone.make_aware(dt) if timezone.is_naive(dt) else dt
        except ValueError:
            continue
    logger.warning(f"Cannot parse datetime: {value}")
    return None


def save_raw_records(df, source_file, stage_mapping, defect_mapping):
    success_count = 0
    failed_count = 0
    records_for_case = []

    for idx, row in df.iterrows():
        row_no = idx + 2  # Excel row (header = row 1)
        try:
            true_trigger = str(row.get('TrueTrigger', '')).strip()
            has_true = 'True' in true_trigger
            code_raw = str(row.get('Code', '')).strip()
            code_normalized = normalize_raw_record(code_raw)

            record_dict = {
                'mes_scrap_location': str(row.get('MES_Scrap_Location', '')).strip(),
                'mes_scrap_code': str(row.get('MES_Scrap_Code', '')).strip(),
            }
            mapped = apply_reject_code_mapping(record_dict, stage_mapping, defect_mapping)

            record = RawQdrRecord(
                source_file=source_file,
                row_no=row_no,
                design_id=str(row.get('DesignID', row.get('Design_ID', ''))).strip() or None,
                device=str(row.get('Device', '')).strip() or None,
                lot_id=str(row.get('LotID', '')).strip() or None,
                npi=str(row.get('NPI', '')).strip() or None,
                automotive=str(row.get('Automotive', '')).strip() or None,
                package_type=str(row.get('PackageType', '')).strip() or None,
                die_in_complete=str(row.get('DieInComplete', '')).strip() or None,
                product_family=str(row.get('ProductFamily', '')).strip() or None,
                code_raw=code_raw or None,
                code_normalized=code_normalized or None,
                mes_scrap_location=record_dict['mes_scrap_location'] or None,
                mes_scrap_code=record_dict['mes_scrap_code'] or None,
                scrap_code_mode=str(row.get('Scrap_CodeMode', '')).strip() or None,
                scrap_qty=safe_decimal(row.get('Scrap_Qty', '')),
                input_qty=safe_decimal(row.get('Input_Qty', '')),
                pass_qty=safe_decimal(row.get('Pass_Qty', '')),
                result_text=str(row.get('Result', '')).strip() or None,
                scrap_datetime=safe_datetime(row.get('Scrap_DateTime', '')),
                true_trigger_text=true_trigger or None,
                true_trigger_flag=has_true,
                type_s=mapped['type_s'] or None,
                defect_mode=mapped['defect_mode'] or None,
                station=mapped['station'] or None,
                is_valid=has_true and bool(code_normalized),
            )
            record.save()
            success_count += 1

            if record.is_valid:
                records_for_case.append(record)

        except Exception as e:
            failed_count += 1
            logger.error(f"Error saving row {row_no} from {source_file.file_name}: {e}")

    return success_count, failed_count, records_for_case


def write_import_log(source_file, total, success, failed, error_msg=''):
    source_file.total_rows = total
    source_file.success_rows = success
    source_file.failed_rows = failed
    source_file.error_message = error_msg
    source_file.import_status = 'SUCCESS' if failed == 0 else ('PARTIAL' if success > 0 else 'FAILED')
    source_file.save()


def run_import(file_path=None, config=None):
    if config is None:
        config = load_data_source_config()

    stage_mapping, defect_mapping = load_mapping_excel(config)

    if file_path:
        files_to_process = [file_path]
    else:
        files_to_process = scan_qdr_source_files(
            config['qdr_source_folder'], config['qdr_file_keyword']
        )

    from apps.cases.services.case_service import merge_records_to_case

    total_new_cases = 0
    for fpath in files_to_process:
        fname = os.path.basename(fpath)
        fhash = compute_file_hash(fpath)

        # Check duplicate
        if SourceFile.objects.filter(file_hash=fhash).exists():
            logger.info(f"File already imported (hash match): {fname}")
            continue

        logger.info(f"Importing file: {fname}")
        source_file = SourceFile.objects.create(
            file_name=fname,
            file_path=fpath,
            file_hash=fhash,
            import_status='NEW',
        )

        try:
            df = parse_qdr_excel(fpath)
            total_rows = len(df)
            success, failed, valid_records = save_raw_records(
                df, source_file, stage_mapping, defect_mapping
            )
            write_import_log(source_file, total_rows, success, failed)

            if valid_records:
                new_cases = merge_records_to_case(valid_records)
                total_new_cases += new_cases
                logger.info(f"Created/updated {new_cases} cases from {fname}")

        except Exception as e:
            logger.error(f"Import failed for {fname}: {e}")
            write_import_log(source_file, 0, 0, 0, str(e))
            source_file.import_status = 'FAILED'
            source_file.save()

    return total_new_cases
