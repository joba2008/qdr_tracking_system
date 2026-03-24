from django.core.management.base import BaseCommand
from apps.users.models import QdrUser


class Command(BaseCommand):
    help = 'Create default admin user if not exists'

    def handle(self, *args, **options):
        if QdrUser.objects.filter(username='admin').exists():
            self.stdout.write(self.style.WARNING('Admin user already exists.'))
            return

        user = QdrUser(
            username='admin',
            display_name='Administrator',
            email='admin@company.com',
            role='ADMIN',
            is_active=True,
        )
        user.set_password('0000')
        user.save()
        self.stdout.write(self.style.SUCCESS(
            'Admin user created. Username: admin, Password: 0000'
        ))
