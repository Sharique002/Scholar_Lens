"""
Custom middleware for Scholar Lens.
"""
import traceback
from django.shortcuts import render
from django.http import Http404
from django.core.exceptions import PermissionDenied, SuspiciousOperation
from django.utils.cache import patch_vary_headers


class ServerlessSessionHydrationMiddleware:
    """
    Rehydrates user records from signed session snapshots on ephemeral serverless
    runtimes (when no external DATABASE_URL is configured) before AuthenticationMiddleware,
    and prevents CDN/proxy caching of authenticated or auth-flow HTML/redirects.
    """
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        from accounts.utils import ensure_user_from_snapshot
        ensure_user_from_snapshot(request)

        response = self.get_response(request)

        path = getattr(request, 'path', '') or ''
        is_asset = path.startswith('/static/') or path.startswith('/media/')
        if not is_asset:
            user = getattr(request, 'user', None)
            is_auth_flow = path.startswith('/accounts/')
            if (user is not None and user.is_authenticated) or is_auth_flow:
                existing_cc = (response.get('Cache-Control') or '').lower()
                if not existing_cc or 'public' in existing_cc:
                    response['Cache-Control'] = 'private, no-cache, no-store, must-revalidate'
                    response['Pragma'] = 'no-cache'
                patch_vary_headers(response, ('Cookie',))

        return response


class ExceptionCaptureMiddleware:
    """
    Middleware that captures all unhandled exceptions across the entire
    request-response lifecycle and renders errors/500.html with full diagnostics.
    """
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        try:
            return self.get_response(request)
        except (Http404, PermissionDenied, SuspiciousOperation):
            raise
        except Exception:
            error_trace = traceback.format_exc()
            print("=" * 60)
            print("[CRITICAL EXCEPTION CAPTURED BY MIDDLEWARE]")
            print(error_trace)
            print("=" * 60)
            return render(
                request,
                'errors/500.html',
                {'error_trace': error_trace},
                status=500
            )

    def process_exception(self, request, exception):
        if isinstance(exception, (Http404, PermissionDenied, SuspiciousOperation)):
            return None

        error_trace = traceback.format_exc()
        print("=" * 60)
        print("[VIEW EXCEPTION CAPTURED BY MIDDLEWARE]")
        print(error_trace)
        print("=" * 60)
        return render(
            request,
            'errors/500.html',
            {'error_trace': error_trace},
            status=500
        )
