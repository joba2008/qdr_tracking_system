from django.urls import path
from apps.cases import views

app_name = 'cases'

urlpatterns = [
    path('', views.case_table_view, name='table'),
    path('my/', views.my_cases_view, name='my_cases'),
    path('import-logs/', views.import_logs_view, name='import_logs'),
    path('<int:case_id>/', views.case_detail_view, name='detail'),
    path('<int:case_id>/start/', views.case_start_view, name='start'),
    path('<int:case_id>/continue/', views.case_continue_view, name='continue'),
    path('<int:case_id>/reopen/', views.case_reopen_view, name='reopen'),
    path('export/', views.case_export_view, name='export'),
]
