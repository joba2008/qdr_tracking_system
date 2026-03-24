import logging
from django.conf import settings
from django.core.mail import send_mail

logger = logging.getLogger(__name__)


def send_pending_notification(case):
    admin_email = settings.QDR_INI_CONFIG.get('email', 'admin_email', fallback='')
    if not admin_email:
        logger.warning("Admin email not configured, skipping notification.")
        return

    subject = f'PCDRAM QDR trigger, please assign case owner - {case.case_no}'
    body = (
        f'A new QDR case has been created and needs owner assignment.\n\n'
        f'Case No: {case.case_no}\n'
        f'Lot ID: {case.lot_id}\n'
        f'Device: {case.device or "N/A"}\n'
        f'QDR: {"Y" if case.qdr_flag else "N"}\n'
        f'CQDR: {"Y" if case.cqdr_flag else "N"}\n'
        f'Scrap Qty: {case.scrap_qty}\n'
        f'Scrap DateTime: {case.scrap_datetime}\n\n'
        f'Please go to the system to assign a case owner.\n'
    )

    try:
        send_mail(subject, body, settings.DEFAULT_FROM_EMAIL, [admin_email])
        logger.info(f"Pending notification sent for {case.case_no}")
    except Exception as e:
        logger.error(f"Failed to send pending notification for {case.case_no}: {e}")


def send_owner_assignment_notification(case, owner_email):
    if not owner_email:
        logger.warning(f"No email for owner of {case.case_no}, skipping notification.")
        return

    subject = f'QDR Case Assigned to You - {case.case_no}'
    body = (
        f'You have been assigned as the owner of a QDR case.\n\n'
        f'Case No: {case.case_no}\n'
        f'Lot ID: {case.lot_id}\n'
        f'Device: {case.device or "N/A"}\n'
        f'QDR: {"Y" if case.qdr_flag else "N"}\n'
        f'CQDR: {"Y" if case.cqdr_flag else "N"}\n'
        f'Scrap Qty: {case.scrap_qty}\n\n'
        f'Please go to the system to process this case.\n'
    )

    try:
        send_mail(subject, body, settings.DEFAULT_FROM_EMAIL, [owner_email])
        logger.info(f"Owner assignment notification sent for {case.case_no}")
    except Exception as e:
        logger.error(f"Failed to send owner notification for {case.case_no}: {e}")


def send_status_update_notification(case, recipient_email, update_type='update'):
    if not recipient_email:
        return

    subject = f'QDR Case {update_type.title()} - {case.case_no}'
    body = (
        f'QDR case {case.case_no} has been {update_type}d.\n\n'
        f'Case No: {case.case_no}\n'
        f'Lot ID: {case.lot_id}\n'
        f'Status: {case.status}\n'
        f'Owner: {case.owner_name or "N/A"}\n\n'
    )

    try:
        send_mail(subject, body, settings.DEFAULT_FROM_EMAIL, [recipient_email])
    except Exception as e:
        logger.error(f"Failed to send status update notification for {case.case_no}: {e}")
