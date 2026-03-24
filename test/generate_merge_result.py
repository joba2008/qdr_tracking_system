"""
根据需求文档的合并逻辑，读取 p4.csv (QDR原始数据) 和 p3.csv (Reject Code映射表)，
生成合并结果 Excel，用于验证逻辑理解是否正确。

合并逻辑：
1. 筛选：仅保留 TrueTrigger 包含 "True" 的记录
2. 识别：Code 含 CRHD → QDR，Code 含 CQHD → CQDR
3. 映射（分两步）：
   第一步：用 MES_Scrap_Location 匹配映射表 Stage
          → 补齐 Scrap Area（来自 Station）和 Scrap Step（来自 Type.S）
   第二步：用 MES_Scrap_Location + MES_Scrap_Code 匹配映射表 Stage + PTI Defect Code
          → 补齐 Scrap Mode（来自 Defect Mode）
4. Case合并：相同 LotID + MES_Scrap_Location + MES_Scrap_Code + Scrap_Qty 的记录
             如果同时有 QDR 和 CQDR，合并为一条 case
"""

import csv
import os

BASE_DIR = os.path.dirname(os.path.abspath(__file__))


def load_mapping(filepath):
    """读取 Reject Code 映射表，构建两个映射字典"""
    # 第一步映射：Stage → (Station, Type.S)
    stage_mapping = {}
    # 第二步映射：(Stage, PTI Defect Code) → Defect Mode
    defect_mapping = {}

    with open(filepath, 'r', encoding='utf-8') as f:
        reader = csv.DictReader(f)
        for row in reader:
            stage = row.get('Stage', '').strip()
            pti_defect_code = row.get('PTI Defect Code', '').strip()
            station = row.get('Station', '').strip()
            defect_mode = row.get('Defect Mode', '').strip()
            type_s = row.get('Type.S', '').strip()

            # 第一步：Stage → Station + Type.S
            if stage and stage not in stage_mapping:
                stage_mapping[stage] = {
                    'scrap_area': station,
                    'scrap_step': type_s,
                }

            # 第二步：(Stage, PTI Defect Code) → Defect Mode
            if stage and pti_defect_code:
                defect_mapping[(stage, pti_defect_code)] = defect_mode

    return stage_mapping, defect_mapping


def load_qdr_data(filepath):
    """读取 QDR 原始数据"""
    records = []
    with open(filepath, 'r', encoding='utf-8') as f:
        reader = csv.DictReader(f)
        for row in reader:
            records.append(row)
    return records


def filter_true_trigger(records):
    """筛选 TrueTrigger 包含 True 的记录"""
    return [r for r in records if 'True' in r.get('TrueTrigger', '')]


def normalize_code(code):
    """识别 QDR 或 CQDR"""
    if 'CQHD' in code:
        return 'CQDR'
    elif 'CRHD' in code:
        return 'QDR'
    return ''


def apply_mapping(record, stage_mapping, defect_mapping):
    """用映射表分两步补齐 scrap_step, scrap_area, scrap_mode"""
    location = record.get('MES_Scrap_Location', '').strip()
    scrap_code = record.get('MES_Scrap_Code', '').strip()

    result = {'scrap_step': '', 'scrap_area': '', 'scrap_mode': ''}

    # 第一步：用 MES_Scrap_Location 匹配 Stage → 补齐 scrap_area (Station) 和 scrap_step (Type.S)
    if location in stage_mapping:
        result['scrap_area'] = stage_mapping[location]['scrap_area']
        result['scrap_step'] = stage_mapping[location]['scrap_step']

    # 第二步：用 MES_Scrap_Location + MES_Scrap_Code 匹配 Stage + PTI Defect Code → 补齐 scrap_mode (Defect Mode)
    defect_key = (location, scrap_code)
    if defect_key in defect_mapping:
        result['scrap_mode'] = defect_mapping[defect_key]

    return result


def merge_to_cases(records, stage_mapping, defect_mapping):
    """按业务规则合并生成 case"""
    cases = {}
    for r in records:
        lot_id = r.get('LotID', '').strip()
        location = r.get('MES_Scrap_Location', '').strip()
        scrap_code = r.get('MES_Scrap_Code', '').strip()
        scrap_qty = r.get('Scrap_Qty', '').strip()
        scrap_datetime = r.get('Scrap_DateTime', '').strip()

        # business_key
        bk = f"{lot_id}|{location}|{scrap_code}|{scrap_qty}|{scrap_datetime}"

        code_type = normalize_code(r.get('Code', ''))
        mapped = apply_mapping(r, stage_mapping, defect_mapping)

        if bk not in cases:
            cases[bk] = {
                'business_key': bk,
                'LotID': lot_id,
                'NPI': r.get('NPI', ''),
                'Automotive': r.get('Automotive', ''),
                'PackageType': r.get('PackageType', ''),
                'DieInComplete': r.get('DieInComplete', ''),
                'ProductFamily': r.get('ProductFamily', ''),
                'MES_Scrap_Location': location,
                'MES_Scrap_Code': scrap_code,
                'Scrap_Qty': scrap_qty,
                'Input_Qty': r.get('Input_Qty', ''),
                'Pass_Qty': r.get('Pass_Qty', ''),
                'Result': r.get('Result', ''),
                'Scrap_DateTime': scrap_datetime,
                'TrueTrigger': r.get('TrueTrigger', ''),
                'QDR': 'Y' if code_type == 'QDR' else '',
                'CQDR': 'Y' if code_type == 'CQDR' else '',
                'Scrap_Step': mapped['scrap_step'],
                'Scrap_Area': mapped['scrap_area'],
                'Scrap_Mode': mapped['scrap_mode'],
                'Status': 'Pending',
            }
        else:
            # 合并：补上 QDR/CQDR flag
            if code_type == 'QDR':
                cases[bk]['QDR'] = 'Y'
            elif code_type == 'CQDR':
                cases[bk]['CQDR'] = 'Y'

    return list(cases.values())


def write_result_csv(cases, filepath):
    """写出结果 CSV（Excel 可直接打开）"""
    headers = [
        'Case_No', 'business_key', 'LotID', 'NPI', 'Automotive',
        'PackageType', 'ProductFamily',
        'QDR', 'CQDR',
        'MES_Scrap_Location', 'MES_Scrap_Code',
        'Scrap_Step', 'Scrap_Area', 'Scrap_Mode',
        'Scrap_Qty', 'Input_Qty', 'Pass_Qty',
        'Result', 'Scrap_DateTime', 'TrueTrigger',
        'Status',
    ]
    with open(filepath, 'w', newline='', encoding='utf-8-sig') as f:
        writer = csv.DictWriter(f, fieldnames=headers, extrasaction='ignore')
        writer.writeheader()
        for i, case in enumerate(cases, 1):
            case['Case_No'] = f'CASE-{i:04d}'
            writer.writerow(case)


def main():
    qdr_file = os.path.join(BASE_DIR, 'p4.csv')
    mapping_file = os.path.join(BASE_DIR, 'p3.csv')
    output_file = os.path.join(BASE_DIR, 'merge_result.csv')

    # 1. 加载映射表
    stage_mapping, defect_mapping = load_mapping(mapping_file)
    print(f"映射表加载完成，Stage 映射 {len(stage_mapping)} 条，Defect 映射 {len(defect_mapping)} 条")

    # 2. 加载 QDR 原始数据
    records = load_qdr_data(qdr_file)
    print(f"原始数据加载完成，共 {len(records)} 条记录")

    # 3. 筛选 TrueTrigger
    valid = filter_true_trigger(records)
    print(f"筛选后有效记录：{len(valid)} 条")

    # 4. 合并生成 case
    cases = merge_to_cases(valid, stage_mapping, defect_mapping)
    print(f"合并后生成 case：{len(cases)} 条")

    # 5. 输出
    write_result_csv(cases, output_file)
    print(f"结果已写入：{output_file}")

    # 打印结果预览
    print("\n===== 合并结果预览 =====")
    for c in cases:
        print(f"  {c.get('Case_No', '')} | LotID={c['LotID']} | QDR={c['QDR']} | CQDR={c['CQDR']} "
              f"| Location={c['MES_Scrap_Location']} | Code={c['MES_Scrap_Code']} "
              f"| Scrap_Step={c['Scrap_Step'] or '(无匹配)'} "
              f"| Scrap_Area={c['Scrap_Area'] or '(无匹配)'} "
              f"| Scrap_Mode={c['Scrap_Mode'] or '(无匹配)'} "
              f"| Status={c['Status']}")


if __name__ == '__main__':
    main()
