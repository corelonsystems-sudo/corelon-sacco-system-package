"""clinic_system URL Configuration - SACCO Management System"""
from django.contrib import admin
from django.urls import path, include
from django.conf import settings
from django.conf.urls.static import static
from .admin_views import admin_dashboard
from django.shortcuts import render

def landing_page(request):
    """Public landing page for the SACCO."""
    staff_host = getattr(settings, 'STAFF_HOST', '')
    member_portal_url = getattr(settings, 'MEMBER_PORTAL_URL', '').rstrip('/')
    return render(request, 'landing.html', {
        'staff_login_url': f'https://{staff_host}/accounts/login/' if staff_host else '/accounts/login/',
        'member_login_url': f'{member_portal_url}/members/portal/login/' if member_portal_url else '/members/portal/login/',
    })

from clinic_system import pwa

urlpatterns = [
    path('manifest.webmanifest', pwa.manifest, name='pwa_manifest'),
    path('sw.js', pwa.service_worker, name='pwa_sw'),
    path('offline/', pwa.offline, name='pwa_offline'),
    # Django Jet Admin Interface
    path('jet/', include('jet.urls', 'jet')),
    path('jet/dashboard/', include('jet.dashboard.urls', 'jet-dashboard')),
    path('admin/dashboard/', admin_dashboard, name='admin_dashboard'),
    path('admin/', admin.site.urls),
    
    # Landing page
    path('', landing_page, name='landing'),
    
    # Core SACCO Applications
    path('accounts/', include('accounts.urls')),
    path('members/', include('members.urls')),
    path('loans/', include('loans.urls')),
    path('transactions/', include('transactions.urls')),
    path('reports/', include('reports.urls')),
    path('budget/', include('budget.urls')),
    path('settings/', include('sacco_settings.urls')),
    
    # Future SACCO modules (to be implemented)
    # path('shares/', include('shares.urls')),
    # path('savings/', include('savings.urls')),
    # path('dividends/', include('dividends.urls')),
]

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
    urlpatterns += static(settings.STATIC_URL, document_root=settings.STATIC_ROOT)
