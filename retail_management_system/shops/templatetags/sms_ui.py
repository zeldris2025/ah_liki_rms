"""Shared UI helpers for the SMS templates.

{% ui_icon 'map' %} draws a 24×24 line icon as inline SVG (no icon font or CDN). It reuses the Career Connect icon
set and adds the ones the menu and dashboards need.
"""
from django import template
from django.utils.html import format_html
from django.utils.safestring import mark_safe

from career_connect.templatetags.career_icons import PATHS as CAREER_PATHS

register = template.Library()

PATHS = {
    **CAREER_PATHS,
    'grid':      '<rect x="3" y="3" width="7" height="9" rx="1.5"/><rect x="14" y="3" width="7" height="5" rx="1.5"/>'
                 '<rect x="14" y="12" width="7" height="9" rx="1.5"/><rect x="3" y="16" width="7" height="5" rx="1.5"/>',
    'search':    '<circle cx="11" cy="11" r="7"/><path d="m21 21-4.3-4.3"/>',
    'map':       '<path d="m9 3-6 3v15l6-3 6 3 6-3V3l-6 3z"/><path d="M9 3v15M15 6v15"/>',
    'trend':     '<path d="m3 17 6-6 4 4 8-8"/><path d="M15 7h6v6"/>',
    'handshake': '<path d="m11 17 2 2a1 1 0 1 0 3-3"/><path d="m14 14 2.5 2.5a1 1 0 1 0 3-3l-3.88-3.88a3 3 0 0 0-4.24 0'
                 'l-.88.88a1 1 0 1 1-3-3l2.81-2.81a5.79 5.79 0 0 1 7.06-.87l.47.28a2 2 0 0 0 1.42.25L21 4"/>'
                 '<path d="m21 3 1 11h-2M3 3 2 14l6.5 6.5a1 1 0 1 0 3-3M3 4h8"/>',
    'share':     '<circle cx="18" cy="5" r="3"/><circle cx="6" cy="12" r="3"/><circle cx="18" cy="19" r="3"/>'
                 '<path d="m8.6 13.5 6.8 4M15.4 6.5l-6.8 4"/>',
    'cap':       '<path d="M22 10 12 5 2 10l10 5 10-5z"/><path d="M6 12v5c3 3 9 3 12 0v-5"/>',
    'alert':     '<path d="M10.3 3.9 1.8 18a2 2 0 0 0 1.7 3h17a2 2 0 0 0 1.7-3L13.7 3.9a2 2 0 0 0-3.4 0z"/><path d="M12 9v4M12 17h.01"/>',
    'dollar':    '<path d="M12 2v20M17 5H9.5a3.5 3.5 0 0 0 0 7h5a3.5 3.5 0 0 1 0 7H6"/>',
    'clipboard': '<rect x="8" y="2" width="8" height="4" rx="1"/><path d="M16 4h2a2 2 0 0 1 2 2v14a2 2 0 0 1-2 2H6'
                 'a2 2 0 0 1-2-2V6a2 2 0 0 1 2-2h2M9 12h6M9 16h4"/>',
    'download':  '<path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4M7 10l5 5 5-5M12 15V3"/>',
    'upload':    '<path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4M17 8l-5-5-5 5M12 3v12"/>',
    'logout':    '<path d="M9 21H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h4M16 17l5-5-5-5M21 12H9"/>',
    'bell':      '<path d="M6 8a6 6 0 0 1 12 0c0 7 3 9 3 9H3s3-2 3-9"/><path d="M10.3 21a1.94 1.94 0 0 0 3.4 0"/>',
    'menu':      '<path d="M4 6h16M4 12h16M4 18h16"/>',
    'x':         '<path d="M18 6 6 18M6 6l12 12"/>',
    'refresh':   '<path d="M21 12a9 9 0 0 1-15 6.7L3 16M3 12a9 9 0 0 1 15-6.7L21 8"/><path d="M21 3v5h-5M3 21v-5h5"/>',
    'plus':      '<path d="M12 5v14M5 12h14"/>',
    'sidebar':   '<rect x="3" y="3" width="18" height="18" rx="2"/><path d="M9 3v18"/>',
    'calendar':  '<rect x="3" y="4" width="18" height="18" rx="2"/><path d="M16 2v4M8 2v4M3 10h18"/>',
    'target':    '<circle cx="12" cy="12" r="10"/><circle cx="12" cy="12" r="6"/><circle cx="12" cy="12" r="2"/>',
    'pie':       '<path d="M21.2 15.9A10 10 0 1 1 8 2.8"/><path d="M22 12A10 10 0 0 0 12 2v10z"/>',
    'activity':  '<path d="M22 12h-4l-3 9L9 3l-3 9H2"/>',
    'filter':    '<path d="M22 3H2l8 9.5V19l4 2v-8.5z"/>',
    'user':      '<circle cx="12" cy="8" r="4"/><path d="M4 21v-1a6 6 0 0 1 6-6h4a6 6 0 0 1 6 6v1"/>',
    'image':     '<rect x="3" y="3" width="18" height="18" rx="2"/><circle cx="9" cy="9" r="2"/><path d="m21 15-5-5L5 21"/>',
    'file':      '<path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"/><path d="M14 2v6h6M8 13h8M8 17h5"/>',
    'layers':    '<path d="m12 2 10 5-10 5L2 7z"/><path d="m2 17 10 5 10-5M2 12l10 5 10-5"/>',
    'flame':     '<path d="M8.5 14.5A2.5 2.5 0 0 0 11 12c0-1.38-.5-2-1-3-1.07-2.14-.22-4.05 2-6 .5 2.5 2 4.9 4 6.5 2 1.6 3 3.5 3 5.5'
                 'a7 7 0 1 1-14 0c0-1.15.43-2.29 1-3a2.5 2.5 0 0 0 2.5 2.5z"/>',
    'info':      '<circle cx="12" cy="12" r="10"/><path d="M12 16v-4M12 8h.01"/>',
    'chevron':   '<path d="m9 18 6-6-6-6"/>',
    'up':        '<path d="m18 15-6-6-6 6"/>',
    'down':      '<path d="m6 9 6 6 6-6"/>',
}


@register.simple_tag
def ui_icon(name, size=18, cls='ui-ic'):
    return format_html(
        '<svg class="{}" width="{}" height="{}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" '
        'stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" focusable="false">{}</svg>',
        cls, int(size), int(size), mark_safe(PATHS.get(name, PATHS['grid'])))


@register.filter
def initials(user):
    """'Jane Doe' → 'JD'; falls back to the username's first letter."""
    name = (user.get_full_name() or '').split() if hasattr(user, 'get_full_name') else []
    if name:
        return ''.join(p[0] for p in name[:2]).upper()
    return (getattr(user, 'username', '') or '?')[:1].upper()


@register.simple_tag
def office_today(fmt='l j F Y'):
    """Today's date in the office (Samoa, settings.CAR_TIME_ZONE). The rest of the system runs on UTC, which is
    13 hours behind, so {% now %} would still show yesterday every morning."""
    from zoneinfo import ZoneInfo

    from django.conf import settings
    from django.utils import timezone
    from django.utils.dateformat import format as date_format
    return date_format(timezone.localtime(timezone=ZoneInfo(settings.CAR_TIME_ZONE)), fmt)
