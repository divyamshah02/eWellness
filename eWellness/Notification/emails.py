"""Turns a plain `content` dict into a branded HTML email and a plain-text twin.

content keys (all optional except heading):
    preheader   short preview text shown by the inbox next to the subject
    badge       (label, tone)  tone is success, info, warning or danger
    heading     main title
    intro       list of paragraphs
    highlight   (label, value, sub_text) a large figure such as the amount paid
    sections    list of (title, [(label, value), ...]); rows with an empty value are skipped
    note        (tone, text) coloured callout
    actions     list of (label, url, style) style is primary or secondary
    steps       list of strings shown as "What happens next"
    tips_title / tips   a short bulleted list
    show_help   False to hide the "Need help" card
    reason      overrides the footer line explaining why the email was sent

Brand and footer values come from settings.EMAIL_BRAND.
"""
from html import escape

from django.conf import settings

FONT = "-apple-system,'Segoe UI',Roboto,Helvetica,Arial,sans-serif"
INK = '#0F172A'
BODY = '#334155'
MUTED = '#64748B'
LINE = '#E2E8F0'
PANEL = '#F8FAFC'
PAGE = '#F1F5F9'
TONES = {
    'success': ('#047857', '#ECFDF5'),
    'info': ('#1D4ED8', '#EFF6FF'),
    'warning': ('#B45309', '#FFFBEB'),
    'danger': ('#B91C1C', '#FEF2F2'),
}


def brand():
    cfg = dict(getattr(settings, 'EMAIL_BRAND', {}) or {})
    cfg.setdefault('name', 'E-Wellness')
    cfg.setdefault('color', '#070F60')
    return cfg


def _e(value):
    return escape(str(value), quote=True)


def _multiline(value):
    return _e(value).replace('\n', '<br>')


def _badge(label, tone):
    fg, bg = TONES.get(tone, TONES['info'])
    return (f'<span style="display:inline-block;background:{bg};color:{fg};font-size:12px;font-weight:700;'
            f'letter-spacing:.04em;text-transform:uppercase;padding:5px 12px;border-radius:999px">{_e(label)}</span>')


def _button(label, url, style, color):
    if style == 'primary':
        look = f'background:{color};color:#FFFFFF;border:1px solid {color}'
    else:
        look = f'background:#FFFFFF;color:{color};border:1px solid {LINE}'
    return (f'<a href="{_e(url)}" style="{look};display:inline-block;text-decoration:none;font-weight:700;'
            f'font-size:15px;line-height:20px;padding:13px 24px;border-radius:10px;margin:0 10px 10px 0">{_e(label)}</a>')


def _section(title, rows):
    rows = [(label, value) for label, value in rows if value not in (None, '')]
    if not rows:
        return ''
    cells = []
    for index, (label, value) in enumerate(rows):
        border = '' if index == 0 else f'border-top:1px solid {LINE};'
        cells.append(
            f'<tr><td valign="top" style="{border}padding:11px 16px;width:36%;font-size:14px;line-height:20px;color:{MUTED}">{_e(label)}</td>'
            f'<td valign="top" style="{border}padding:11px 16px;font-size:14px;line-height:20px;color:{INK};font-weight:600">{_multiline(value)}</td></tr>')
    return (f'<p style="margin:24px 0 8px;font-size:12px;font-weight:700;letter-spacing:.06em;text-transform:uppercase;color:{MUTED}">{_e(title)}</p>'
            f'<table role="presentation" width="100%" cellspacing="0" cellpadding="0" style="background:{PANEL};border:1px solid {LINE};'
            f'border-radius:12px;border-collapse:separate">{"".join(cells)}</table>')


def _steps(steps, color):
    if not steps:
        return ''
    rows = ''.join(
        f'<tr><td valign="top" style="padding:6px 12px 6px 0;width:28px"><div style="width:24px;height:24px;line-height:24px;border-radius:12px;'
        f'background:{color};color:#FFFFFF;text-align:center;font-size:12px;font-weight:700">{n}</div></td>'
        f'<td valign="top" style="padding:6px 0;font-size:14px;line-height:22px;color:{BODY}">{_e(step)}</td></tr>'
        for n, step in enumerate(steps, 1))
    return (f'<p style="margin:28px 0 6px;font-size:12px;font-weight:700;letter-spacing:.06em;text-transform:uppercase;color:{MUTED}">What happens next</p>'
            f'<table role="presentation" cellspacing="0" cellpadding="0">{rows}</table>')


def _tips(title, tips):
    if not tips:
        return ''
    items = ''.join(f'<li style="margin:0 0 6px">{_e(tip)}</li>' for tip in tips)
    return (f'<p style="margin:28px 0 6px;font-size:12px;font-weight:700;letter-spacing:.06em;text-transform:uppercase;color:{MUTED}">{_e(title)}</p>'
            f'<ul style="margin:0;padding:0 0 0 20px;font-size:14px;line-height:22px;color:{BODY}">{items}</ul>')


def _help_card(b):
    email, phone, hours = b.get('support_email'), b.get('support_phone'), b.get('support_hours')
    if not (email or phone):
        return ''
    parts = []
    if email:
        parts.append(f'<a href="mailto:{_e(email)}" style="color:{b["color"]};font-weight:700;text-decoration:none">{_e(email)}</a>')
    if phone:
        parts.append(f'<a href="tel:{_e(phone)}" style="color:{b["color"]};font-weight:700;text-decoration:none">{_e(phone)}</a>')
    when = f'<br><span style="color:{MUTED}">{_e(hours)}</span>' if hours else ''
    return (f'<table role="presentation" width="100%" cellspacing="0" cellpadding="0" style="margin-top:28px;border:1px solid {LINE};border-radius:12px;border-collapse:separate">'
            f'<tr><td style="padding:16px 18px;font-size:14px;line-height:22px;color:{BODY}">'
            f'<strong style="color:{INK}">Need help with this booking?</strong><br>Reach us at {" or ".join(parts)}.{when}</td></tr></table>')


def _footer(b, reason):
    lines = [f'<strong style="color:{BODY}">{_e(b.get("legal_name") or b["name"])}</strong>']
    if b.get('address'):
        lines.append(_multiline(b['address']))
    contact = ' &middot; '.join(filter(None, [
        _e(b['support_email']) if b.get('support_email') else '', _e(b['support_phone']) if b.get('support_phone') else '']))
    if contact:
        lines.append(contact)
    links = ' &nbsp;|&nbsp; '.join(
        f'<a href="{_e(url)}" style="color:{MUTED};text-decoration:underline">{_e(label)}</a>'
        for label, url in b.get('footer_links', []) if url)
    if links:
        lines.append(links)
    if reason:
        lines.append(_e(reason))
    if b.get('disclaimer'):
        lines.append(_e(b['disclaimer']))
    body = ''.join(f'<p style="margin:0 0 8px">{line}</p>' for line in lines)
    return f'<div style="padding:24px 8px 8px;font-size:12px;line-height:18px;color:{MUTED};text-align:center">{body}</div>'


def render(content):
    """Return (html, text)."""
    b = brand()
    color = b['color']
    parts = []

    if content.get('badge'):
        parts.append(f'<p style="margin:0 0 14px">{_badge(*content["badge"])}</p>')
    parts.append(f'<h1 style="margin:0 0 14px;font-size:24px;line-height:30px;color:{INK}">{_e(content["heading"])}</h1>')
    for paragraph in content.get('intro', []):
        parts.append(f'<p style="margin:0 0 12px;font-size:15px;line-height:24px;color:{BODY}">{_e(paragraph)}</p>')

    if content.get('highlight'):
        label, value, sub = (list(content['highlight']) + [''])[:3]
        sub_html = f'<br><span style="font-size:13px;color:{MUTED}">{_e(sub)}</span>' if sub else ''
        parts.append(
            f'<table role="presentation" width="100%" cellspacing="0" cellpadding="0" style="margin:20px 0 4px;background:{PANEL};border:1px solid {LINE};'
            f'border-radius:12px;border-collapse:separate"><tr><td style="padding:18px 20px">'
            f'<span style="font-size:12px;font-weight:700;letter-spacing:.06em;text-transform:uppercase;color:{MUTED}">{_e(label)}</span><br>'
            f'<span style="font-size:28px;line-height:36px;font-weight:700;color:{color}">{_e(value)}</span>{sub_html}</td></tr></table>')

    if content.get('note'):
        tone, text = content['note']
        fg, bg = TONES.get(tone, TONES['info'])
        parts.append(
            f'<table role="presentation" width="100%" cellspacing="0" cellpadding="0" style="margin:20px 0 0;background:{bg};border-radius:12px;border-collapse:separate">'
            f'<tr><td style="padding:14px 18px;font-size:14px;line-height:22px;color:{fg};font-weight:600">{_e(text)}</td></tr></table>')

    actions = content.get('actions', [])
    if actions:
        buttons = ''.join(_button(label, url, style, color) for label, url, style in actions)
        parts.append(f'<div style="margin:28px 0 0">{buttons}</div>')
        if content.get('link_fallback') and actions[0][1].startswith('http'):
            parts.append(f'<p style="margin:4px 0 0;font-size:12px;line-height:18px;color:{MUTED};word-break:break-all">'
                         f'Button not working? Copy this link into your browser:<br>{_e(actions[0][1])}</p>')

    for title, rows in content.get('sections', []):
        parts.append(_section(title, rows))
    parts.append(_steps(content.get('steps'), color))
    parts.append(_tips(content.get('tips_title', 'Before your visit'), content.get('tips')))
    if content.get('show_help', True):
        parts.append(_help_card(b))

    logo = (f'<img src="{_e(b["logo_url"])}" alt="{_e(b["name"])}" height="32" style="display:block;height:32px;border:0">'
            if b.get('logo_url') else
            f'<span style="font-size:20px;font-weight:700;letter-spacing:.02em;color:#FFFFFF">{_e(b["name"])}</span>')
    tagline = (f'<br><span style="font-size:12px;color:#CBD5E1">{_e(b["tagline"])}</span>' if b.get('tagline') else '')
    reason = content.get('reason', b.get('footer_note', ''))
    preheader = _e(content.get('preheader', ''))
    html = (
        '<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
        f'<title>{_e(content["heading"])}</title></head>'
        f'<body style="margin:0;padding:0;background:{PAGE};font-family:{FONT}">'
        f'<div style="display:none;max-height:0;overflow:hidden;opacity:0;color:transparent;font-size:1px;line-height:1px">{preheader}</div>'
        f'<table role="presentation" width="100%" cellspacing="0" cellpadding="0" style="background:{PAGE}"><tr><td align="center" style="padding:24px 12px">'
        '<table role="presentation" width="100%" cellspacing="0" cellpadding="0" style="max-width:600px">'
        f'<tr><td style="background:{color};padding:22px 32px;border-radius:16px 16px 0 0">{logo}{tagline}</td></tr>'
        f'<tr><td style="background:#FFFFFF;padding:32px;border:1px solid {LINE};border-top:0;border-radius:0 0 16px 16px">{"".join(parts)}</td></tr>'
        f'<tr><td>{_footer(b, reason)}</td></tr></table></td></tr></table></body></html>')
    return html, _plain_text(content, b, reason)


def _plain_text(content, b, reason):
    out = [b['name'].upper(), '', content['heading']]
    if content.get('badge'):
        out.append(f'[{content["badge"][0]}]')
    out += [''] + list(content.get('intro', []))
    if content.get('highlight'):
        out += ['', ' - '.join(str(x) for x in content['highlight'] if x)]
    if content.get('note'):
        out += ['', content['note'][1]]
    for title, rows in content.get('sections', []):
        rows = [(label, value) for label, value in rows if value not in (None, '')]
        if rows:
            out += ['', title.upper()] + [f'{label}: {str(value).replace(chr(10), ", ")}' for label, value in rows]
    if content.get('steps'):
        out += ['', 'WHAT HAPPENS NEXT'] + [f'{n}. {step}' for n, step in enumerate(content['steps'], 1)]
    if content.get('tips'):
        out += ['', content.get('tips_title', 'Before your visit').upper()] + [f'- {tip}' for tip in content['tips']]
    for label, url, _style in content.get('actions', []):
        out += ['', f'{label}: {url}']
    if content.get('show_help', True) and (b.get('support_email') or b.get('support_phone')):
        out += ['', 'Need help? ' + ' / '.join(filter(None, [b.get('support_email'), b.get('support_phone')]))]
    out += ['', '--', b.get('legal_name') or b['name']]
    if b.get('address'):
        out.append(b['address'].replace('\n', ', '))
    if reason:
        out.append(reason)
    return '\n'.join(out)
