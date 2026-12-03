"""Tests for multi-role, multi-module, and multi-container session persistence."""
import os
import tempfile
from pathlib import Path
from unittest.mock import patch

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.test import Client, TestCase, override_settings
from django.urls import reverse

from accounts.models import UserProfile
from accounts.utils import SNAPSHOT_SESSION_KEY, make_bootstrap_password
from scholar_lens.settings import _resolve_secret_key

User = get_user_model()


class SecretKeyResolutionTests(TestCase):
    """Verify SECRET_KEY stability across serverless containers and cloud restarts."""

    def test_explicit_secret_key_honored(self):
        with patch.dict(os.environ, {'SECRET_KEY': 'explicit-super-secret-value-for-test-only-12345'}, clear=False):
            key = _resolve_secret_key(Path('/nonexistent'), is_serverless=True)
            self.assertEqual(key, 'explicit-super-secret-value-for-test-only-12345')

    def test_serverless_containers_derive_identical_key(self):
        base_env = {
            'SECRET_KEY': '',
            'VERCEL': '1',
            'VERCEL_ENV': 'production',
            'VERCEL_PROJECT_ID': 'prj_test_12345',
            'VERCEL_ORG_ID': 'team_test_67890',
        }
        with patch.dict(os.environ, {**base_env, 'VERCEL_REGION': 'iad1', 'HOSTNAME': 'lambda-1'}, clear=True):
            key1 = _resolve_secret_key(Path('/var/task'), is_serverless=True)
        with patch.dict(os.environ, {**base_env, 'VERCEL_REGION': 'bom1', 'HOSTNAME': 'lambda-2'}, clear=True):
            key2 = _resolve_secret_key(Path('/var/task'), is_serverless=True)

        self.assertEqual(key1, key2)
        self.assertGreaterEqual(len(key1), 50)
        self.assertFalse(key1.startswith('django-insecure'))

    def test_render_containers_derive_identical_key_across_restarts(self):
        env_base = {
            'SECRET_KEY': '',
            'RENDER': 'true',
            'RENDER_SERVICE_ID': 'srv-test123',
            'DATABASE_URL': 'postgres://u:p@db.internal:5432/scholar_lens',
        }
        with patch.dict(os.environ, {**env_base, 'RENDER_INSTANCE_ID': 'inst-a'}, clear=True):
            k1 = _resolve_secret_key(Path('/app'), is_serverless=False)
        with patch.dict(os.environ, {**env_base, 'RENDER_INSTANCE_ID': 'inst-b'}, clear=True):
            k2 = _resolve_secret_key(Path('/app'), is_serverless=False)

        self.assertEqual(k1, k2)
        self.assertGreaterEqual(len(k1), 50)

    def test_local_writable_persists_atomic_secret_file(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            with patch.dict(os.environ, {'SECRET_KEY': ''}, clear=True):
                k1 = _resolve_secret_key(Path(tmpdir), is_serverless=False)
                k2 = _resolve_secret_key(Path(tmpdir), is_serverless=False)
            self.assertEqual(k1, k2)
            self.assertGreaterEqual(len(k1), 50)


class SlidingSessionConfigTests(TestCase):
    """Verify persistent session defaults stay active until manual logout."""

    def test_sliding_session_settings_enabled(self):
        self.assertTrue(settings.SESSION_SAVE_EVERY_REQUEST)
        self.assertFalse(settings.SESSION_EXPIRE_AT_BROWSER_CLOSE)
        self.assertGreaterEqual(settings.SESSION_COOKIE_AGE, 60 * 60 * 24 * 30)
        self.assertTrue(settings.SESSION_COOKIE_HTTPONLY)


class DeterministicBootstrapPasswordTests(TestCase):
    """Ensure cold-start bootstrap accounts share identical password hashes across instances."""

    def test_deterministic_bootstrap_hash_matches_across_calls(self):
        h1 = make_bootstrap_password('student', 'Student@12345')
        h2 = make_bootstrap_password('student', 'Student@12345')
        self.assertEqual(h1, h2)
        u = User(username='student', password=h1)
        self.assertTrue(u.check_password('Student@12345'))

    def test_init_admin_creates_bootstrap_roles_deterministically(self):
        call_command('init_admin', verbosity=0)
        admin = User.objects.get(username='admin')
        student = User.objects.get(username='student')
        faculty = User.objects.get(username='faculty')
        self.assertEqual(admin.password, make_bootstrap_password('admin', 'Admin@12345'))
        self.assertEqual(student.password, make_bootstrap_password('student', 'Student@12345'))
        self.assertEqual(faculty.password, make_bootstrap_password('faculty', 'Faculty@12345'))


class MultiRoleModuleSessionPersistenceTests(TestCase):
    """Verify all roles navigate every module without session loss until explicit logout."""

    def setUp(self):
        call_command('init_admin', verbosity=0)

    def _assert_role_survives_all_modules(self, username, password, extra_paths=()):
        client = Client()
        resp = client.post(reverse('accounts:login'), {
            'username': username,
            'password': password,
        })
        self.assertEqual(resp.status_code, 302, f"Login failed for {username}")

        common_paths = [
            reverse('dashboard:home'),
            reverse('papers:list'),
            reverse('projects:list'),
            reverse('opportunities:list'),
            reverse('researchers:list'),
            reverse('collaboration:list'),
            reverse('facilities:list'),
            reverse('funding:list'),
            reverse('search:search'),
            reverse('accounts:profile'),
            reverse('dashboard:settings'),
        ] + list(extra_paths)

        for path in common_paths:
            page_resp = client.get(path)
            self.assertEqual(
                page_resp.status_code,
                200,
                f"{username} lost session or failed on {path} (got {page_resp.status_code})",
            )
            cache_ctrl = (page_resp.get('Cache-Control') or '').lower()
            self.assertIn('private', cache_ctrl)

        # Manual logout must end session cleanly
        logout_resp = client.get(reverse('accounts:logout'))
        self.assertEqual(logout_resp.status_code, 302)
        after_logout = client.get(reverse('dashboard:home'))
        self.assertEqual(after_logout.status_code, 302)
        self.assertIn(reverse('accounts:login'), after_logout.url)

    def test_all_builtin_roles_navigate_all_modules(self):
        self._assert_role_survives_all_modules('student', 'Student@12345')
        self._assert_role_survives_all_modules('faculty', 'Faculty@12345')
        self._assert_role_survives_all_modules(
            'admin',
            'Admin@12345',
            extra_paths=[reverse('dashboard:office'), reverse('analytics:research')],
        )

    @override_settings(
        SERVERLESS_EPHEMERAL_DB=True,
        SESSION_ENGINE='django.contrib.sessions.backends.signed_cookies',
    )
    def test_serverless_cross_container_rehydration_preserves_registered_user_session(self):
        client = Client()
        # Register a brand-new faculty account in "Container 1"
        reg_resp = client.post(reverse('accounts:register'), {
            'username': 'vercel_faculty',
            'email': 'vercel_faculty@scholarlens.test',
            'first_name': 'Priya',
            'last_name': 'Nair',
            'role': 'FACULTY',
            'institution': 'LPU AI Lab',
            'password1': 'StrongPass@999!',
            'password2': 'StrongPass@999!',
        })
        self.assertEqual(reg_resp.status_code, 302)
        self.assertIn(SNAPSHOT_SESSION_KEY, client.session)

        # Simulate routing to "Container 2" whose /tmp/db.sqlite3 lacks newly registered users
        User.objects.filter(username='vercel_faculty').delete()
        self.assertFalse(User.objects.filter(username='vercel_faculty').exists())

        # Clicking to next modules must rehydrate transparently and NOT log out
        for path in [reverse('papers:list'), reverse('facilities:list'), reverse('projects:list')]:
            mod_resp = client.get(path)
            self.assertEqual(mod_resp.status_code, 200, f"Unexpected logout on {path}")

        rehydrated = User.objects.filter(username='vercel_faculty').first()
        self.assertIsNotNone(rehydrated)
        self.assertEqual(rehydrated.profile.role, 'FACULTY')
        self.assertEqual(rehydrated.profile.institution, 'LPU AI Lab')

        # Clicking manual Logout must completely terminate the session across containers
        client.get(reverse('accounts:logout'))
        self.assertNotIn(SNAPSHOT_SESSION_KEY, client.session)
        logged_out_resp = client.get(reverse('papers:list'))
        self.assertEqual(logged_out_resp.status_code, 302)
        self.assertIn(reverse('accounts:login'), logged_out_resp.url)

    def test_custodian_and_dean_roles_survive_module_navigation(self):
        self._assert_role_survives_all_modules(
            'demo_custodian',
            'demo_password_123',
            extra_paths=[reverse('facilities:manage'), reverse('facilities:utilisation')],
        )
        self._assert_role_survives_all_modules(
            'demo_dean',
            'demo_password_123',
            extra_paths=[reverse('dashboard:office'), reverse('analytics:research')],
        )

    @override_settings(
        SERVERLESS_EPHEMERAL_DB=True,
        SESSION_ENGINE='django.contrib.sessions.backends.signed_cookies',
        GOOGLE_CLIENT_ID='test-client-id',
        GOOGLE_CLIENT_SECRET='test-secret',
    )
    @patch('accounts.views.exchange_code_for_user_info')
    def test_google_sso_user_survives_cross_container_pk_collision(self, mock_exchange):
        mock_exchange.return_value = {
            'sub': 'google_sub_serverless_1',
            'email': 'serverless_google@university.edu',
            'name': 'Gaurav Mehta',
            'given_name': 'Gaurav',
            'family_name': 'Mehta',
        }
        client = Client()
        # Hit real google_login endpoint so signed_cookies sets the OAuth state cookie
        login_init = client.get(reverse('accounts:google_login'))
        self.assertEqual(login_init.status_code, 302)
        from urllib.parse import parse_qs, urlparse
        state = parse_qs(urlparse(login_init.url).query)['state'][0]

        cb_resp = client.get(f"{reverse('accounts:google_callback')}?code=c1&state={state}")
        self.assertEqual(cb_resp.status_code, 302)
        self.assertRedirects(cb_resp, reverse('dashboard:home'), fetch_redirect_response=False)
        orig_pk = int(client.session['_auth_user_id'])

        # Simulate routing to another container where orig_pk was deleted and taken by another user
        User.objects.filter(pk=orig_pk).delete()
        User.objects.create_user(id=orig_pk, username='other_container_user', password='x')

        for path in [reverse('dashboard:home'), reverse('papers:list'), reverse('facilities:list')]:
            mod_resp = client.get(path)
            self.assertEqual(mod_resp.status_code, 200, f"Google SSO lost session on {path}")
            self.assertContains(mod_resp, 'Gaurav Mehta')

        self.assertTrue(User.objects.filter(username='serverless_google').exists())
        self.assertTrue(User.objects.filter(username='other_container_user', pk=orig_pk).exists())
