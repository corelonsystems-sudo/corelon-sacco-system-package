import json

from django.http import HttpResponse
from django.shortcuts import render
from django.templatetags.static import static
from django.views.decorators.cache import cache_control

from sacco_settings.models import ClinicSettings

DEFAULT_NAME = 'Corelon SACCO System'
SW_VERSION = 'v1'


def _settings():
    try:
        return ClinicSettings.get_settings()
    except Exception:
        return None


def _short_name(name):
    if len(name) <= 12:
        return name
    first = name.split()[0]
    return first if len(first) <= 12 else 'SACCO'


@cache_control(max_age=3600)
def manifest(request):
    s = _settings()
    name = (getattr(s, 'sacco_name', '') or DEFAULT_NAME).strip()
    color = getattr(s, 'primary_color', '') or '#1B5E96'
    data = {
        'name': name,
        'short_name': _short_name(name),
        'description': f'{name} member portal',
        'id': '/members/portal/',
        'start_url': '/members/portal/dashboard/?source=pwa',
        'scope': '/',
        'display': 'standalone',
        'orientation': 'portrait',
        'background_color': '#ffffff',
        'theme_color': color,
        'icons': [
            {'src': static('pwa/icon-any-192.png'), 'sizes': '192x192', 'type': 'image/png', 'purpose': 'any'},
            {'src': static('pwa/icon-any-512.png'), 'sizes': '512x512', 'type': 'image/png', 'purpose': 'any'},
            {'src': static('pwa/icon-maskable-192.png'), 'sizes': '192x192', 'type': 'image/png', 'purpose': 'maskable'},
            {'src': static('pwa/icon-maskable-512.png'), 'sizes': '512x512', 'type': 'image/png', 'purpose': 'maskable'},
        ],
    }
    return HttpResponse(json.dumps(data), content_type='application/manifest+json')


SERVICE_WORKER = """
const CACHE = 'sacco-pwa-%(version)s';
const OFFLINE_URL = '/offline/';
const PRECACHE = [OFFLINE_URL, '%(icon)s'];

self.addEventListener('install', (event) => {
  event.waitUntil(caches.open(CACHE).then((c) => c.addAll(PRECACHE)).then(() => self.skipWaiting()));
});

self.addEventListener('activate', (event) => {
  event.waitUntil(
    caches.keys().then((keys) => Promise.all(keys.filter((k) => k !== CACHE).map((k) => caches.delete(k))))
      .then(() => self.clients.claim())
  );
});

self.addEventListener('fetch', (event) => {
  const req = event.request;
  if (req.method !== 'GET') return;
  const url = new URL(req.url);

  // Pages contain private financial data: always fetch from network, never cache.
  if (req.mode === 'navigate') {
    event.respondWith(fetch(req).catch(() => caches.match(OFFLINE_URL)));
    return;
  }

  // Static assets (own /static/ and CDN css/fonts): cache-first.
  const isStatic = (url.origin === self.location.origin && url.pathname.startsWith('/static/')) ||
    /cdn\\.jsdelivr\\.net|cdnjs\\.cloudflare\\.com|fonts\\.(googleapis|gstatic)\\.com/.test(url.host);
  if (isStatic) {
    event.respondWith(
      caches.match(req).then((hit) => hit || fetch(req).then((res) => {
        if (res.ok || res.type === 'opaque') {
          const copy = res.clone();
          caches.open(CACHE).then((c) => c.put(req, copy));
        }
        return res;
      }))
    );
  }
});
"""


@cache_control(no_cache=True)
def service_worker(request):
    js = SERVICE_WORKER % {'version': SW_VERSION, 'icon': static('pwa/icon-any-192.png')}
    response = HttpResponse(js, content_type='application/javascript')
    response['Service-Worker-Allowed'] = '/'
    return response


def offline(request):
    return render(request, 'pwa/offline.html')
