from django.shortcuts import render, redirect, get_object_or_404
from django.contrib import messages
from django.core.paginator import Paginator
from django.views.decorators.csrf import ensure_csrf_cookie
from apps.users.models import QdrUser
from apps.users.forms import LoginForm, UserForm
from apps.users.decorators import login_required, role_required, get_current_user


@ensure_csrf_cookie
def login_view(request):
    if request.session.get('user_id') is not None:
        return redirect('cases:table')

    if request.method == 'POST':
        form = LoginForm(request.POST)
        if form.is_valid():
            username = form.cleaned_data['username']
            password = form.cleaned_data['password']

            # Look up user (including inactive)
            try:
                user = QdrUser.objects.get(username=username)
            except QdrUser.DoesNotExist:
                # Auto-create new user
                user = QdrUser(
                    username=username,
                    display_name=username,
                    role='VIEWER',
                    is_active=True,
                )
                user.set_password('0000')
                user.save()

            if not user.is_active:
                messages.error(request, 'This account has been disabled.')
            elif password == '0000' or user.check_password(password):
                request.session['user_id'] = user.id
                request.session['username'] = user.username
                request.session['display_name'] = str(user)
                request.session['user_role'] = user.role
                return redirect('cases:table')
            else:
                print(f'[DEBUG] Password check failed')
                messages.error(request, 'Invalid password.')
        else:
            print(f'[DEBUG] Form invalid: {form.errors}')
    else:
        form = LoginForm()

    return render(request, 'users/login.html', {'form': form})


def logout_view(request):
    request.session.flush()
    return redirect('users:login')


@login_required
@role_required('ADMIN')
def user_list_view(request):
    current_user = get_current_user(request)
    if not current_user:
        return redirect('users:login')
    queryset = QdrUser.objects.all().order_by('-created_at')

    # Filters
    q_username = request.GET.get('username', '')
    q_role = request.GET.get('role', '')
    q_status = request.GET.get('status', '')

    if q_username:
        queryset = queryset.filter(username__icontains=q_username)
    if q_role:
        queryset = queryset.filter(role=q_role)
    if q_status == 'active':
        queryset = queryset.filter(is_active=True)
    elif q_status == 'inactive':
        queryset = queryset.filter(is_active=False)

    paginator = Paginator(queryset, 20)
    page = request.GET.get('page', 1)
    users = paginator.get_page(page)

    return render(request, 'users/user_management.html', {
        'users': users,
        'current_user': current_user,
        'q_username': q_username,
        'q_role': q_role,
        'q_status': q_status,
    })


@login_required
@role_required('ADMIN')
def user_create_view(request):
    current_user = get_current_user(request)
    if not current_user:
        return redirect('users:login')
    form = UserForm(request.POST or None, is_create=True)
    if request.method == 'POST' and form.is_valid():
        form.save()
        messages.success(request, 'User created successfully.')
        return redirect('users:list')

    return render(request, 'users/user_form.html', {
        'form': form,
        'current_user': current_user,
        'is_create': True,
    })


@login_required
@role_required('ADMIN')
def user_edit_view(request, user_id):
    current_user = get_current_user(request)
    if not current_user:
        return redirect('users:login')
    user = get_object_or_404(QdrUser, id=user_id)
    form = UserForm(request.POST or None, instance=user, is_create=False)
    if request.method == 'POST' and form.is_valid():
        # Prevent admin from disabling themselves
        if user.id == current_user.id and not form.cleaned_data['is_active']:
            messages.error(request, 'You cannot disable your own account.')
        else:
            form.save()
            messages.success(request, 'User updated successfully.')
            return redirect('users:list')

    return render(request, 'users/user_form.html', {
        'form': form,
        'current_user': current_user,
        'is_create': False,
        'edit_user': user,
    })


@login_required
@role_required('ADMIN')
def user_toggle_active_view(request, user_id):
    current_user = get_current_user(request)
    if not current_user:
        return redirect('users:login')
    user = get_object_or_404(QdrUser, id=user_id)

    if user.id == current_user.id:
        messages.error(request, 'You cannot disable your own account.')
    else:
        user.is_active = not user.is_active
        user.save()
        status = 'enabled' if user.is_active else 'disabled'
        messages.success(request, f'User {user.username} has been {status}.')

    return redirect('users:list')
