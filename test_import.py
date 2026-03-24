"""
QDR Import Diagnostic Script
Run: python manage.py shell < test_import.py
Or:  python test_import.py (with DJANGO_SETTINGS_MODULE set)
"""
import os
import sys
import django

# Setup Django
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'config.settings')
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
django.setup()

from apps.cases.services.import_service import (
    load_data_source_config, scan_qdr_source_files,
    load_mapping_excel, parse_qdr_excel, compute_file_hash,
    normalize_raw_record, apply_reject_code_mapping, run_import,
)
from apps.cases.models import SourceFile, RawQdrRecord, QdrCase

print('=' * 60)
print('  QDR IMPORT DIAGNOSTIC')
print('=' * 60)

# Step 1: Check config
print('\n[1] INI Config')
config = load_data_source_config()
for k, v in config.items():
    print(f'    {k} = {v}')

# Step 2: Check folders exist
print('\n[2] Folder Check')
qdr_folder = config['qdr_source_folder']
mapping_folder = config['mapping_source_folder']
print(f'    QDR folder exists:     {os.path.isdir(qdr_folder)}  ({qdr_folder})')
print(f'    Mapping folder exists: {os.path.isdir(mapping_folder)}  ({mapping_folder})')

# Step 3: List files in QDR folder
print('\n[3] Files in QDR folder')
if os.path.isdir(qdr_folder):
    all_files = os.listdir(qdr_folder)
    for f in all_files:
        full = os.path.join(qdr_folder, f)
        size = os.path.getsize(full) if os.path.isfile(full) else 0
        print(f'    {f}  ({size:,} bytes)')
    if not all_files:
        print('    (empty folder)')
else:
    print('    ERROR: folder does not exist!')

# Step 4: Scan for QDR files (keyword match)
print('\n[4] QDR File Scan (keyword filter)')
keyword = config['qdr_file_keyword']
print(f'    Keyword: "{keyword}"')
found_files = scan_qdr_source_files(qdr_folder, keyword)
print(f'    Matched files: {len(found_files)}')
for f in found_files:
    print(f'    -> {f}')
if not found_files:
    print('    WARNING: No files matched! Check keyword and file extensions (.xls/.xlsx)')
    # Debug: show why files didn't match
    if os.path.isdir(qdr_folder):
        for f in os.listdir(qdr_folder):
            has_keyword = keyword in f
            has_ext = f.lower().endswith(('.xls', '.xlsx'))
            if not has_keyword or not has_ext:
                print(f'    SKIP: {f} (keyword_match={has_keyword}, ext_match={has_ext})')

# Step 5: Check mapping file
print('\n[5] Mapping File')
mapping_path = os.path.join(mapping_folder, config['mapping_file_name'])
print(f'    Path: {mapping_path}')
print(f'    Exists: {os.path.isfile(mapping_path)}')
if os.path.isfile(mapping_path):
    stage_map, defect_map = load_mapping_excel(config)
    print(f'    Stage mapping entries: {len(stage_map)}')
    print(f'    Defect mapping entries: {len(defect_map)}')
    if stage_map:
        sample_key = list(stage_map.keys())[0]
        print(f'    Sample: stage="{sample_key}" -> {stage_map[sample_key]}')
else:
    print('    ERROR: Mapping file not found!')

# Step 6: Check DB state
print('\n[6] Database State')
print(f'    SourceFile records: {SourceFile.objects.count()}')
print(f'    RawQdrRecord records: {RawQdrRecord.objects.count()}')
print(f'    QdrCase records: {QdrCase.objects.count()}')
for sf in SourceFile.objects.all():
    print(f'    -> {sf.file_name} | status={sf.import_status} | hash={sf.file_hash[:20]}...')

# Step 7: Check if files already imported (hash match)
print('\n[7] Hash Duplicate Check')
for fpath in found_files:
    fhash = compute_file_hash(fpath)
    exists = SourceFile.objects.filter(file_hash=fhash).exists()
    print(f'    {os.path.basename(fpath)}')
    print(f'      hash: {fhash[:32]}...')
    print(f'      already imported: {exists}')

# Step 8: Try parsing the QDR Excel file
print('\n[8] Parse QDR Excel')
for fpath in found_files:
    fname = os.path.basename(fpath)
    try:
        df = parse_qdr_excel(fpath)
        print(f'    {fname}: {len(df)} rows, {len(df.columns)} columns')
        print(f'    Columns: {list(df.columns)}')

        # Check key columns exist
        expected_cols = ['Code', 'LotID', 'MES_Scrap_Location', 'MES_Scrap_Code',
                         'Scrap_Qty', 'TrueTrigger', 'Device', 'DesignID']
        missing = [c for c in expected_cols if c not in df.columns]
        if missing:
            print(f'    WARNING: Missing expected columns: {missing}')
            # Try case-insensitive match
            col_lower = {c.lower(): c for c in df.columns}
            for mc in missing:
                if mc.lower() in col_lower:
                    print(f'      -> "{mc}" not found, but "{col_lower[mc.lower()]}" exists (case mismatch!)')

        # Check Code column for QDR/CQDR
        if 'Code' in df.columns:
            codes = df['Code'].dropna().unique()
            print(f'    Code values: {list(codes[:10])}')
            qdr_count = sum(1 for _, r in df.iterrows() if normalize_raw_record(r.get('Code', '')) == 'QDR')
            cqdr_count = sum(1 for _, r in df.iterrows() if normalize_raw_record(r.get('Code', '')) == 'CQDR')
            print(f'    QDR records: {qdr_count}, CQDR records: {cqdr_count}')

        # Check TrueTrigger
        if 'TrueTrigger' in df.columns:
            tt_values = df['TrueTrigger'].dropna().unique()
            true_count = sum(1 for v in df['TrueTrigger'] if 'True' in str(v))
            print(f'    TrueTrigger values: {list(tt_values[:5])}')
            print(f'    TrueTrigger=True count: {true_count}')

        # Check how many would be valid (is_valid = has TrueTrigger AND code_normalized)
        valid_count = 0
        for _, r in df.iterrows():
            tt = str(r.get('TrueTrigger', '')).strip()
            code = normalize_raw_record(r.get('Code', ''))
            if 'True' in tt and code:
                valid_count += 1
        print(f'    Valid records (TrueTrigger=True AND QDR/CQDR): {valid_count}')

        # Show first row
        if len(df) > 0:
            print(f'    First row sample:')
            for col in df.columns:
                val = str(df.iloc[0][col]).strip()
                if val:
                    print(f'      {col}: {val}')

    except Exception as e:
        print(f'    ERROR parsing {fname}: {e}')

# Step 9: Try actual import (dry info)
print('\n[9] Import Readiness')
if not found_files:
    print('    BLOCKED: No QDR files found to import')
elif not os.path.isfile(mapping_path):
    print('    WARNING: Mapping file missing, import will run without mapping')
else:
    print('    READY: Files and mapping found, import can proceed')
    answer = input('    Run import now? (y/n): ').strip().lower()
    if answer == 'y':
        print('    Running import...')
        try:
            new_cases = run_import()
            print(f'    DONE: {new_cases} new case(s) created')
            print(f'    SourceFile records: {SourceFile.objects.count()}')
            print(f'    RawQdrRecord records: {RawQdrRecord.objects.count()}')
            print(f'    QdrCase records: {QdrCase.objects.count()}')
        except Exception as e:
            import traceback
            print(f'    IMPORT FAILED: {e}')
            traceback.print_exc()
    else:
        print('    Skipped.')

print('\n' + '=' * 60)
print('  DIAGNOSTIC COMPLETE')
print('=' * 60)
