from django.apps import AppConfig


class AccountsConfig(AppConfig):
    default_auto_field = 'django.db.models.BigAutoField'
    name = 'accounts'

    def ready(self):
        from django.contrib.auth.signals import user_logged_in

        def _on_user_logged_in(sender, request, user, **kwargs):
            from accounts.utils import sync_session_user_snapshot
            sync_session_user_snapshot(request, user)

        user_logged_in.connect(
            _on_user_logged_in,
            dispatch_uid='scholar_lens_accounts_sync_session_snapshot',
        )
