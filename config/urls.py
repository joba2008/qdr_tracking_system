from django.urls import path, include
from django.shortcuts import redirect

urlpatterns = [
    path('', lambda request: redirect('cases:table')),
    path('cases/', include('apps.cases.urls')),
    path('users/', include('apps.users.urls')),
]
