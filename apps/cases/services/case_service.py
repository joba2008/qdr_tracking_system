import logging
from datetime import datetime
from django.utils import timezone
from apps.cases.models import QdrCase, CaseActionLog

logger = logging.getLogger(__name__)


def generate_case_no():
    last_case = QdrCase.objects.order_by('-id').first()
    if last_case and last_case.case_no.startswith('CASE-'):
        try:
            num = int(last_case.case_no.split('-')[1])
            return f'CASE-{num + 1:06d}'
        except (IndexError, ValueError):
            pass
    count = QdrCase.objects.count()
    return f'CASE-{count + 1:06d}'


def build_business_key(record):
    lot_id = str(record.lot_id or '').strip()
    location = str(record.mes_scrap_location or '').strip()
    code = str(record.mes_scrap_code or '').strip()
    qty = str(record.scrap_qty or '').strip()
    return f"{lot_id}|{location}|{code}|{qty}"


def merge_records_to_case(valid_records):
    new_case_count = 0
    grouped = {}

    for record in valid_records:
        bk = build_business_key(record)
        if bk not in grouped:
            grouped[bk] = []
        grouped[bk].append(record)

    for bk, records in grouped.items():
        first = records[0]
        qdr_flag = any(r.code_normalized == 'QDR' for r in records)
        cqdr_flag = any(r.code_normalized == 'CQDR' for r in records)

        existing = QdrCase.objects.filter(business_key=bk).first()
        if existing:
            updated = False
            if qdr_flag and not existing.qdr_flag:
                existing.qdr_flag = True
                updated = True
            if cqdr_flag and not existing.cqdr_flag:
                existing.cqdr_flag = True
                updated = True
            if updated:
                existing.save()
                CaseActionLog.objects.create(
                    case=existing,
                    action_type='IMPORT_UPDATE',
                    old_status=existing.status,
                    new_status=existing.status,
                    action_detail=f'Updated QDR/CQDR flags: QDR={existing.qdr_flag}, CQDR={existing.cqdr_flag}',
                    operator_name='SYSTEM',
                )
        else:
            case = QdrCase.objects.create(
                case_no=generate_case_no(),
                business_key=bk,
                status='PENDING',
                design_id=first.design_id,
                device=first.device,
                lot_id=first.lot_id,
                npi=first.npi,
                automotive=first.automotive,
                qdr_flag=qdr_flag,
                cqdr_flag=cqdr_flag,
                mes_scrap_location=first.mes_scrap_location,
                mes_scrap_code=first.mes_scrap_code,
                type_s=first.type_s,
                defect_mode=first.defect_mode,
                station=first.station,
                scrap_qty=first.scrap_qty,
                input_qty=first.input_qty,
                pass_qty=first.pass_qty,
                result_text=first.result_text,
                scrap_datetime=first.scrap_datetime,
                true_trigger_text=first.true_trigger_text,
                true_trigger_flag=first.true_trigger_flag,
            )
            CaseActionLog.objects.create(
                case=case,
                action_type='IMPORT_CREATE',
                new_status='PENDING',
                action_detail=f'Case created from import. QDR={qdr_flag}, CQDR={cqdr_flag}',
                operator_name='SYSTEM',
            )
            new_case_count += 1

    return new_case_count


def start_case(case, owner_name, assigned_by, create_ticket_time=None, comment=''):
    old_status = case.status
    case.status = 'IN_PROGRESS'
    case.owner_name = owner_name
    case.assigned_by = assigned_by
    case.assigned_at = timezone.now()
    case.create_ticket_time = create_ticket_time or timezone.now()
    case.save()

    CaseActionLog.objects.create(
        case=case,
        action_type='START',
        old_status=old_status,
        new_status='IN_PROGRESS',
        action_detail=f'Assigned to {owner_name}. Comment: {comment}',
        operator_name=assigned_by,
    )
    return case


def update_case_action(case, operator_name, latest_action='', root_cause='',
                       containment_action='', corrective_action='',
                       affected_qty=None, remark=''):
    case.latest_action = latest_action or case.latest_action
    case.root_cause = root_cause or case.root_cause
    case.containment_action = containment_action or case.containment_action
    case.corrective_action = corrective_action or case.corrective_action
    if affected_qty is not None:
        case.affected_qty = affected_qty
    case.remark = remark or case.remark
    case.save()

    CaseActionLog.objects.create(
        case=case,
        action_type='UPDATE',
        old_status=case.status,
        new_status=case.status,
        action_detail=latest_action,
        operator_name=operator_name,
    )
    return case


def complete_case(case, operator_name, latest_action=''):
    old_status = case.status
    case.status = 'COMPLETE'
    case.completed_at = timezone.now()
    if latest_action:
        case.latest_action = latest_action
    case.save()

    CaseActionLog.objects.create(
        case=case,
        action_type='COMPLETE',
        old_status=old_status,
        new_status='COMPLETE',
        action_detail=latest_action,
        operator_name=operator_name,
    )
    return case


def reopen_case(case, operator_name, reason=''):
    old_status = case.status
    case.status = 'IN_PROGRESS'
    case.completed_at = None
    case.save()

    CaseActionLog.objects.create(
        case=case,
        action_type='REOPEN',
        old_status=old_status,
        new_status='IN_PROGRESS',
        action_detail=f'Reopen reason: {reason}',
        operator_name=operator_name,
    )
    return case
