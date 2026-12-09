"""Serve the public site, member portal, and staff system on separate hostnames.

Active only when settings.MEMBER_PORTAL_HOST is set.

  * member host (MEMBER_PORTAL_HOST): only portal URLs plus shared static/PWA
    files are served; anything else is a 404.
  * staff host (STAFF_HOST): the staff system; its root opens staff login and
    portal URLs redirect to the member host.
  * public host (SITE_URL host): the landing page; staff URLs redirect to the
    staff host and portal URLs redirect to the member host.
  * any other host (IPs): unchanged behaviour, except portal URLs still redirect
    to the member host.
"""
from urllib.parse import urlparse

from django.conf import settings
from django.http import Http404, HttpResponseRedirect

PORTAL_PREFIX = '/members/portal/'
STAFF_LOGIN_PATH = '/accounts/login/'
SHARED_PATHS = (
    '/static/',
    '/media/',
    '/manifest.webmanifest',
    '/sw.js',
    '/offline/',
    '/favicon.ico',
)
MEMBER_HOST_PATHS = (PORTAL_PREFIX,) + SHARED_PATHS


def _host_only(value):
    return (urlparse(value).hostname or '').lower()


class HostRoutingMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        member_host = getattr(settings, 'MEMBER_PORTAL_HOST', '')
        if member_host:
            staff_host = getattr(settings, 'STAFF_HOST', '')
            public_host = _host_only(getattr(settings, 'SITE_URL', ''))
            host = request.get_host().split(':')[0].lower()
            path = request.path
            member_url = settings.MEMBER_PORTAL_URL + request.get_full_path()
            staff_url = f'https://{staff_host}{request.get_full_path()}' if staff_host else ''

            if host == member_host:
                if path == '/':
                    return HttpResponseRedirect(PORTAL_PREFIX + 'login/')
                if not path.startswith(MEMBER_HOST_PATHS):
                    raise Http404('Not available on the member portal.')
            elif staff_host and host == staff_host:
                if path.startswith(PORTAL_PREFIX):
                    return HttpResponseRedirect(member_url)
                if path == '/':
                    return HttpResponseRedirect(STAFF_LOGIN_PATH)
            elif public_host and host == public_host:
                if path.startswith(PORTAL_PREFIX):
                    return HttpResponseRedirect(member_url)
                if path != '/' and not path.startswith(SHARED_PATHS) and staff_url:
                    return HttpResponseRedirect(staff_url)
            elif path.startswith(PORTAL_PREFIX):
                return HttpResponseRedirect(member_url)

        return self.get_response(request)
