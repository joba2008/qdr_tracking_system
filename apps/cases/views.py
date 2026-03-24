import csv
from django.shortcuts import render, redirect, get_object_or_404
from django.contrib import messages
from django.core.paginator import Paginator
from django.http import HttpResponse
from django.utils import timezone

from apps.cases.models import QdrCase, CaseActionLog, SourceFile
from apps.cases.forms import StartCaseForm, ContinueCaseForm, ReopenCaseForm
from apps.cases.services import case_service, mail_service
from apps.users.decorators import login_required, role_required, get_current_user
from apps.users.models import QdrUser


@login_required
def case_table_view(request):
    current_user = get_current_user(request)
    if not current_user:
        return redirect('users:login')
    status_filter = request.GET.get('status', '')
    lot_id = request.GET.get('lot_id', '')
    device = request.GET.get('device', '')
    owner = request.GET.get('owner', '')
    qdr = request.GET.get('qdr', '')
    cqdr = request.GET.get('cqdr', '')
    date_from = request.GET.get('date_from', '')
    date_to = request.GET.get('date_to', '')

    queryset = QdrCase.objects.all().order_by('-created_at')

    if status_filter:
        queryset = queryset.filter(status=status_filter)
    if lot_id:
        queryset = queryset.filter(lot_id__icontains=lot_id)
    if device:
        queryset = queryset.filter(device__icontains=device)
    if owner:
        queryset = queryset.filter(owner_name__icontains=owner)
    if qdr == 'Y':
        queryset = queryset.filter(qdr_flag=True)
    if cqdr == 'Y':
        queryset = queryset.filter(cqdr_flag=True)
    if date_from:
        queryset = queryset.filter(scrap_datetime__date__gte=date_from)
    if date_to:
        queryset = queryset.filter(scrap_datetime__date__lte=date_to)

    # Status counts
    pending_count = QdrCase.objects.filter(status='PENDING').count()
    in_progress_count = QdrCase.objects.filter(status='IN_PROGRESS').count()
    complete_count = QdrCase.objects.filter(status='COMPLETE').count()
    my_cases_count = QdrCase.objects.filter(
        owner_name=current_user.display_name or current_user.username,
        status='IN_PROGRESS'
    ).count() if current_user else 0

    # Last import info
    last_import = SourceFile.objects.order_by('-imported_at').first()

    paginator = Paginator(queryset, 20)
    page = request.GET.get('page', 1)
    cases = paginator.get_page(page)

    return render(request, 'cases/table.html', {
        'cases': cases,
        'current_user': current_user,
        'pending_count': pending_count,
        'in_progress_count': in_progress_count,
        'complete_count': complete_count,
        'my_cases_count': my_cases_count,
        'last_import': last_import,
        'status_filter': status_filter,
        'q_lot_id': lot_id,
        'q_device': device,
        'q_owner': owner,
        'q_qdr': qdr,
        'q_cqdr': cqdr,
        'q_date_from': date_from,
        'q_date_to': date_to,
    })


@login_required
def case_detail_view(request, case_id):
    current_user = get_current_user(request)
    if not current_user:
        return redirect('users:login')
    case = get_object_or_404(QdrCase, id=case_id)
    action_logs = case.action_logs.all().order_by('-operated_at')

    return render(request, 'cases/detail.html', {
        'case': case,
        'current_user': current_user,
        'action_logs': action_logs,
    })


@login_required
@role_required('ADMIN')
def case_start_view(request, case_id):
    current_user = get_current_user(request)
    if not current_user:
        return redirect('users:login')
    case = get_object_or_404(QdrCase, id=case_id, status='PENDING')

    if request.method == 'POST':
        form = StartCaseForm(request.POST)
        if form.is_valid():
            owner_user = form.cleaned_data['case_owner']
            create_ticket_time = form.cleaned_data.get('create_ticket_time')
            comment = form.cleaned_data.get('start_comment', '')
            notify = form.cleaned_data.get('notify_owner', True)

            case_service.start_case(
                case,
                owner_name=str(owner_user),
                assigned_by=str(current_user),
                create_ticket_time=create_ticket_time,
                comment=comment,
            )

            if notify and owner_user.email:
                mail_service.send_owner_assignment_notification(case, owner_user.email)

            messages.success(request, f'Case {case.case_no} started and assigned to {owner_user}.')
            return redirect('cases:table')
    else:
        form = StartCaseForm()

    return render(request, 'cases/start.html', {
        'case': case,
        'form': form,
        'current_user': current_user,
    })


@login_required
def case_continue_view(request, case_id):
    current_user = get_current_user(request)
    if not current_user:
        return redirect('users:login')
    case = get_object_or_404(QdrCase, id=case_id, status='IN_PROGRESS')

    # Check permission: only owner or admin
    user_display = current_user.display_name or current_user.username
    if not current_user.is_admin and case.owner_name != user_display:
        messages.error(request, 'You do not have permission to update this case.')
        return redirect('cases:table')

    action_logs = case.action_logs.all().order_by('-operated_at')

    if request.method == 'POST':
        form = ContinueCaseForm(request.POST)
        action = request.POST.get('submit_action', 'update')

        if form.is_valid():
            if action == 'complete':
                if not form.cleaned_data.get('latest_action'):
                    messages.error(request, 'Latest Action is required to mark as complete.')
                else:
                    case_service.update_case_action(
                        case, str(current_user),
                        latest_action=form.cleaned_data.get('latest_action', ''),
                        root_cause=form.cleaned_data.get('root_cause', ''),
                        containment_action=form.cleaned_data.get('containment_action', ''),
                        corrective_action=form.cleaned_data.get('corrective_action', ''),
                        affected_qty=form.cleaned_data.get('affected_qty'),
                        remark=form.cleaned_data.get('remark', ''),
                    )
                    case_service.complete_case(case, str(current_user),
                                               form.cleaned_data.get('latest_action', ''))
                    messages.success(request, f'Case {case.case_no} marked as Complete.')
                    return redirect('cases:table')
            else:
                case_service.update_case_action(
                    case, str(current_user),
                    latest_action=form.cleaned_data.get('latest_action', ''),
                    root_cause=form.cleaned_data.get('root_cause', ''),
                    containment_action=form.cleaned_data.get('containment_action', ''),
                    corrective_action=form.cleaned_data.get('corrective_action', ''),
                    affected_qty=form.cleaned_data.get('affected_qty'),
                    remark=form.cleaned_data.get('remark', ''),
                )
                messages.success(request, f'Case {case.case_no} updated.')
                return redirect('cases:continue', case_id=case.id)
    else:
        form = ContinueCaseForm(initial={
            'latest_action': case.latest_action or '',
            'root_cause': case.root_cause or '',
            'containment_action': case.containment_action or '',
            'corrective_action': case.corrective_action or '',
            'affected_qty': case.affected_qty,
            'remark': case.remark or '',
        })

    return render(request, 'cases/continue.html', {
        'case': case,
        'form': form,
        'current_user': current_user,
        'action_logs': action_logs,
    })


@login_required
@role_required('ADMIN')
def case_reopen_view(request, case_id):
    current_user = get_current_user(request)
    if not current_user:
        return redirect('users:login')
    case = get_object_or_404(QdrCase, id=case_id, status='COMPLETE')

    if request.method == 'POST':
        form = ReopenCaseForm(request.POST)
        if form.is_valid():
            reason = form.cleaned_data['reopen_reason']
            case_service.reopen_case(case, str(current_user), reason)
            messages.success(request, f'Case {case.case_no} has been reopened.')
            return redirect('cases:continue', case_id=case.id)
    else:
        form = ReopenCaseForm()

    return render(request, 'cases/detail.html', {
        'case': case,
        'current_user': current_user,
        'action_logs': case.action_logs.all().order_by('-operated_at'),
        'reopen_form': form,
        'show_reopen_modal': True,
    })


@login_required
def my_cases_view(request):
    current_user = get_current_user(request)
    if not current_user:
        return redirect('users:login')
    user_display = current_user.display_name or current_user.username
    queryset = QdrCase.objects.filter(owner_name=user_display).order_by('-updated_at')

    status_filter = request.GET.get('status', '')
    if status_filter:
        queryset = queryset.filter(status=status_filter)

    paginator = Paginator(queryset, 20)
    page = request.GET.get('page', 1)
    cases = paginator.get_page(page)

    return render(request, 'cases/my_cases.html', {
        'cases': cases,
        'current_user': current_user,
        'status_filter': status_filter,
    })


@login_required
def import_logs_view(request):
    current_user = get_current_user(request)
    if not current_user:
        return redirect('users:login')
    queryset = SourceFile.objects.all().order_by('-imported_at')

    status_filter = request.GET.get('status', '')
    date_filter = request.GET.get('date', '')

    if status_filter:
        queryset = queryset.filter(import_status=status_filter)
    if date_filter:
        queryset = queryset.filter(imported_at__date=date_filter)

    paginator = Paginator(queryset, 20)
    page = request.GET.get('page', 1)
    logs = paginator.get_page(page)

    return render(request, 'cases/import_logs.html', {
        'logs': logs,
        'current_user': current_user,
        'status_filter': status_filter,
        'date_filter': date_filter,
    })


@login_required
@role_required('ADMIN')
def case_export_view(request):
    cases = QdrCase.objects.all().order_by('-created_at')

    status_filter = request.GET.get('status', '')
    if status_filter:
        cases = cases.filter(status=status_filter)

    response = HttpResponse(content_type='text/csv')
    response['Content-Disposition'] = 'attachment; filename="qdr_cases_export.csv"'
    response.write('\ufeff')  # BOM for Excel

    writer = csv.writer(response)
    writer.writerow([
        'Case No', 'Status', 'Design ID', 'Device', 'Lot ID', 'NPI', 'Automotive',
        'QDR', 'CQDR', 'Type.S', 'Defect Mode', 'Station',
        'Scrap Qty', 'Input Qty', 'Result', 'Scrap DateTime',
        'Owner', 'Create Ticket Time', 'Affected Qty',
        'Latest Action', 'Root Cause', 'Completed At', 'Created At',
    ])

    for c in cases:
        writer.writerow([
            c.case_no, c.get_status_display(), c.design_id or '', c.device or '',
            c.lot_id or '', c.npi or '', c.automotive or '',
            'Y' if c.qdr_flag else '', 'Y' if c.cqdr_flag else '',
            c.type_s or '', c.defect_mode or '', c.station or '',
            c.scrap_qty or '', c.input_qty or '', c.result_text or '',
            c.scrap_datetime.strftime('%Y-%m-%d %H:%M') if c.scrap_datetime else '',
            c.owner_name or '',
            c.create_ticket_time.strftime('%Y-%m-%d %H:%M') if c.create_ticket_time else '',
            c.affected_qty or '',
            c.latest_action or '', c.root_cause or '',
            c.completed_at.strftime('%Y-%m-%d %H:%M') if c.completed_at else '',
            c.created_at.strftime('%Y-%m-%d %H:%M') if c.created_at else '',
        ])

    return response
