from functools import wraps
from django.shortcuts import redirect
from django.http import HttpResponseForbidden


def login_required(view_func):
    @wraps(view_func)
    def wrapper(request, *args, **kwargs):
        if request.session.get('user_id') is None:
            return redirect('users:login')
        return view_func(request, *args, **kwargs)
    return wrapper


def role_required(*roles):
    def decorator(view_func):
        @wraps(view_func)
        def wrapper(request, *args, **kwargs):
            if request.session.get('user_id') is None:
                return redirect('users:login')
            user_role = request.session.get('user_role', '')
            if user_role not in roles:
                return HttpResponseForbidden(
                    '<h1>403 Forbidden</h1><p>You do not have permission to access this page.</p>'
                    '<p><a href="/">Back to Home</a></p>'
                )
            return view_func(request, *args, **kwargs)
        return wrapper
    return decorator


def get_current_user(request):
    from apps.users.models import QdrUser
    user_id = request.session.get('user_id')
    if user_id is not None:
        try:
            return QdrUser.objects.get(id=user_id, is_active=True)
        except QdrUser.DoesNotExist:
            pass
    return None
