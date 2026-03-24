from django.urls import path
from apps.users import views

app_name = 'users'

urlpatterns = [
    path('login/', views.login_view, name='login'),
    path('logout/', views.logout_view, name='logout'),
    path('', views.user_list_view, name='list'),
    path('create/', views.user_create_view, name='create'),
    path('<int:user_id>/edit/', views.user_edit_view, name='edit'),
    path('<int:user_id>/toggle-active/', views.user_toggle_active_view, name='toggle_active'),
]
