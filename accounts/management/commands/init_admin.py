"""Management command to securely and idempotently initialize initial administrative and demo accounts."""
import os
from django.core.management.base import BaseCommand
from django.contrib.auth.models import User
from django.db import transaction
from accounts.utils import make_bootstrap_password


def _ensure_bootstrap_account(
    username: str,
    email: str,
    raw_password: str,
    role: str,
    first_name: str = '',
    last_name: str = '',
    is_staff: bool = False,
    is_superuser: bool = False,
) -> tuple[User, bool]:
    """Create or verify a bootstrap user with deterministic SECRET_KEY-bound PBKDF2 hashing."""
    existing = User.objects.filter(username=username).first()
    if existing is not None:
        changed = False
        if not existing.check_password(raw_password):
            existing.password = make_bootstrap_password(username, raw_password)
            changed = True
        if is_staff and not existing.is_staff:
            existing.is_staff = True
            changed = True
        if is_superuser and not existing.is_superuser:
            existing.is_superuser = True
            changed = True
        if changed:
            existing.save()
        if hasattr(existing, 'profile') and existing.profile.role != role:
            existing.profile.role = role
            existing.profile.save()
        return existing, False

    with transaction.atomic():
        user = User(
            username=username,
            email=email,
            first_name=first_name,
            last_name=last_name,
            is_staff=is_staff,
            is_superuser=is_superuser,
            is_active=True,
        )
        user.password = make_bootstrap_password(username, raw_password)
        user.save()
        if hasattr(user, 'profile'):
            user.profile.role = role
            user.profile.save()
        return user, True


class Command(BaseCommand):
    help = 'Idempotently initialize administrator and demo accounts with strict security protections'

    def handle(self, *args, **options):
        admin_username = os.environ.get('DJANGO_SUPERUSER_USERNAME', 'admin').strip()
        admin_email = os.environ.get('DJANGO_SUPERUSER_EMAIL', 'admin@scholarlens.org').strip()
        admin_password = os.environ.get('DJANGO_SUPERUSER_PASSWORD', '').strip() or 'Admin@12345'

        _, created = _ensure_bootstrap_account(
            username=admin_username,
            email=admin_email,
            raw_password=admin_password,
            role='ADMIN',
            is_staff=True,
            is_superuser=True,
        )
        if created:
            self.stdout.write(self.style.SUCCESS(f"Successfully provisioned initial administrator '{admin_username}'"))
        else:
            self.stdout.write(f"Administrator account '{admin_username}' verified.")

        student_pw = os.environ.get('STUDENT_PASSWORD', 'Student@12345')
        _, created = _ensure_bootstrap_account(
            username='student',
            email='student@scholarlens.org',
            raw_password=student_pw,
            role='STUDENT',
            first_name='Aarav',
            last_name='Sharma',
        )
        if created:
            self.stdout.write(self.style.SUCCESS("Provisioned demo student user 'student'"))
        else:
            self.stdout.write("Demo student user 'student' verified.")

        faculty_pw = os.environ.get('FACULTY_PASSWORD', 'Faculty@12345')
        _, created = _ensure_bootstrap_account(
            username='faculty',
            email='faculty@scholarlens.org',
            raw_password=faculty_pw,
            role='FACULTY',
            first_name='Elena',
            last_name='Vance',
        )
        if created:
            self.stdout.write(self.style.SUCCESS("Provisioned demo faculty user 'faculty'"))
        else:
            self.stdout.write("Demo faculty user 'faculty' verified.")

        # Seed baseline demo papers and content if database is empty
        try:
            from papers.models import ResearchPaper
            if ResearchPaper.objects.count() == 0:
                from django.core.management import call_command
                call_command('seed_demo_data')
                self.stdout.write(self.style.SUCCESS("Baseline demo papers and researcher data seeded successfully."))
        except Exception as seed_err:
            self.stdout.write(f"Notice: seed_demo_data notice: {seed_err}")
