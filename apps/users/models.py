import hashlib
from django.db import models


class QdrUser(models.Model):
    ROLE_CHOICES = [
        ('ADMIN', 'Admin'),
        ('CASE_OWNER', 'Case Owner'),
        ('VIEWER', 'Viewer'),
    ]

    username = models.CharField(max_length=50, unique=True)
    display_name = models.CharField(max_length=100, blank=True, default='')
    email = models.CharField(max_length=200, blank=True, default='')
    password_hash = models.CharField(max_length=255)
    role = models.CharField(max_length=20, choices=ROLE_CHOICES, default='VIEWER')
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'qdr_user'
        indexes = [
            models.Index(fields=['role'], name='ix_qdr_user_role'),
        ]

    def __str__(self):
        return self.display_name or self.username

    def set_password(self, raw_password):
        self.password_hash = hashlib.sha256(raw_password.encode('utf-8')).hexdigest()

    def check_password(self, raw_password):
        return self.password_hash == hashlib.sha256(raw_password.encode('utf-8')).hexdigest()

    @property
    def is_admin(self):
        return self.role == 'ADMIN'

    @property
    def is_case_owner(self):
        return self.role == 'CASE_OWNER'

    @property
    def is_viewer(self):
        return self.role == 'VIEWER'
