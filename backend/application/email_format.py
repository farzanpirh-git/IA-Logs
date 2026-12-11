"""Deterministic email presentation from recorded incident evidence, without inference."""
from datetime import datetime, timezone
import re

from backend.application.email_diagnostics import selected_checks
from html import escape
from urllib.parse import urlencode
from urllib.parse import urlsplit


def clean(value):
    return " ".join(re.sub(r"[\x00-\x1f\x7f]", " ", str(value)).split()) if value is not None else ""


def shorten(text, limit=90):
    return text if len(text) <= limit else text[:limit-1].rstrip() + "…"


def summary(incident):
    text = clean(incident.get("title"))
    service = clean(incident.get("service"))
    name = {"apache":"Apache", "nginx":"Nginx", "mysql":"MySQL"}.get(service.lower(), service or "The log")
    literal = re.sub(r"^(?:\[[^\]]*\]\s*)+", "", text) or text
    code = re.match(r"AH\d+\b", literal)
    prefix = code[0] + " " if code else ""
    lower = literal.split(", client:", 1)[0].split(", request:", 1)[0].lower()
    if code and code[0] == "AH01102" and "error reading status line" in lower:
        host = re.search(r"remote server ([a-zA-Z0-9][a-zA-Z0-9._-]*)", text)
        source = " from " + host[1] if host else ""
        return "AH01102 upstream read error", f"{name} reported an error while reading the upstream response status line{source}."
    if code and "failed to make connection to backend" in lower:
        return prefix + "backend connection failure", f"{name} reported a failed connection to the backend."
    if (code or "[error]" in text) and "connection refused" in lower:
        return prefix + "connection refused", f"{name} reported that a connection was refused."
    if "[error]" in text and "upstream timed out" in lower:
        return "upstream timeout", f"{name} reported an upstream timeout."
    if "[error]" in text and "upstream prematurely closed connection" in lower:
        return "upstream connection closed early", f"{name} reported that the upstream connection closed before the response header was read."
    if "[InnoDB]" in text and "buffer page is corrupted" in lower:
        return "buffer page corruption reported", f"{name} reported a corrupted buffer page."
    # Preserve literal evidence for unrecognized patterns instead of guessing a cause.
    return shorten(literal) or "log incident", f"{name} reported: {shorten(literal, 500)}" if literal else f"{name} reported a log incident."


def readable_time(value):
    if value is None:
        return ""
    return datetime.fromtimestamp(value, timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")


LABELS = {'P1':'Critical','P2':'High','P3':'Medium','P4':'Low'}
COLORS = {'P1':'#b5122c','P2':'#a94308','P3':'#3154a4','P4':'#465e79'}


def priority_label(incident):
    priority = clean(incident.get('priority'))
    return priority + (' · Provisional' if priority and incident.get('provisional') else '')


def incident_url(base, incident):
    if not base or not incident.get('id'):
        return None
    try:
        url = urlsplit(base)
        if (url.scheme not in ('http','https') or not url.hostname or url.username or url.password
                or url.query or url.fragment or any(c.isspace() or ord(c)<32 for c in base)):
            return None
        if url.port is not None and not 1<=url.port<=65535:
            return None
        # Preserve a configured deployment path, with an existing incident-scoped UI route.
        return base.rstrip('/') + '/chat?' + urlencode({'issue':str(incident['id'])})
    except ValueError:
        return None


def format_email(incidents, dashboard_url=None):
    if not incidents:
        raise ValueError('Cannot format an empty incident digest')
    count = len(incidents)
    def scope(i):
        return '/'.join(clean(i.get(k)) for k in ('cluster','namespace','service') if clean(i.get(k)))
    if count == 1:
        incident = incidents[0]
        priority = priority_label(incident)
        subject = '[IA-Logs]' + (f'[{priority}]' if priority else '') + ' '
        subject += ' — '.join(p for p in (scope(incident),summary(incident)[0]) if p)
    else:
        subject = f'[IA-Logs] {count} incidents'
        scopes = {tuple(clean(i.get(k)) for k in ('cluster','namespace','service')) for i in incidents}
        if len(scopes) == 1:
            if shared := scope(incidents[0]):
                subject += ' — ' + shared
        else:
            services = {clean(i.get('service')) for i in incidents if clean(i.get('service'))}
            clusters = {clean(i.get('cluster')) for i in incidents if clean(i.get('cluster'))}
            scope_counts = []
            if len(clusters)>1:
                scope_counts.append(f'{len(clusters)} clusters')
            if services:
                scope_counts.append(f"{len(services)} {'service' if len(services)==1 else 'services'}")
            if scope_counts:
                subject += ' across ' + ' and '.join(scope_counts)
            priorities = [i for i in incidents if i.get('priority') in LABELS]
            if priorities:
                highest = min(priorities,key=lambda i:i['priority'])
                subject += ' — highest priority ' + priority_label(highest)
    sections, blocks = [], []
    for incident in incidents:
        plain, block = render_incident(incident,dashboard_url,compact=count>1)
        sections.append(plain)
        blocks.append(block)
    intro = f'{count} incidents qualified for this digest.' if count>1 else ''
    body = (intro+'\n\n' if intro else '') + '\n\n---\n\n'.join(sections)+'\n'
    highest = min((i for i in incidents if i.get('priority') in LABELS),key=lambda i:i['priority'],default={})
    color = COLORS.get(highest.get('priority'),'#52627a')
    badge = badge_html(highest)
    if count>1 and badge:
        badge = '<span style="display:block;color:#b9c7de;font-size:11px;margin-bottom:5px">Highest priority</span>'+badge
    html = '<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>IA-Logs Incident Alert</title>'
    html += '<style>@media only screen and (max-width:540px){.email-pad{padding:20px 16px!important}.fact-cell{display:block!important;width:100%!important;box-sizing:border-box}.brand-copy{display:block!important;font-size:14px!important}.priority-cell{width:112px!important}.email-title{font-size:22px!important}.email-action{display:block!important;text-align:center!important;margin:8px 0!important}}</style></head>'
    html += '<body style="margin:0;background:#edf2f7;color:#18243a;font-family:Arial,Helvetica,sans-serif"><table role="presentation" style="width:100%;border-collapse:collapse"><tr><td align="center" style="padding:20px 6px">'
    html += f'<table role="presentation" style="width:100%;max-width:760px;background:#fff;border:1px solid #dce3ed;border-top:5px solid {color};border-spacing:0;border-radius:12px;table-layout:fixed">'
    html += '<tr><td class="email-pad" style="padding:20px 24px;background:#10182d;border-radius:6px 6px 0 0"><table role="presentation" style="width:100%;border-collapse:collapse"><tr><td style="vertical-align:middle">'
    html += '<span class="brand-copy" style="display:inline-block;vertical-align:middle;color:#fff;font-size:17px;line-height:1.5"><strong>IA-Logs</strong><br><span style="color:#bdc8dd">Incident Alert</span></span>'
    html += f'</td><td class="priority-cell" style="width:170px;text-align:right;vertical-align:middle">{badge}</td></tr></table></td></tr>'
    if intro:
        html += f'<tr><td class="email-pad" style="padding:20px 26px 0;font-size:16px;font-weight:bold">{escape(intro)}</td></tr>'
    html += ''.join(blocks)
    html += '<tr><td class="email-pad" style="padding:16px 26px;background:#f5f8fb;border-radius:0 0 12px 12px;font-size:12px;line-height:1.5;color:#637189">Generated by IA-Logs · Recorded incident facts. AI-assisted checks are advisory and do not change stored priorities or alert evidence.</td></tr></table></td></tr></table></body></html>'
    return dict(subject=subject,body=body,html=html)


def badge_text(incident):
    priority = clean(incident.get('priority'))
    if not priority:
        return ''
    return priority + (' · '+LABELS[priority] if priority in LABELS else '') + (' · Provisional' if incident.get('provisional') else '')


def badge_html(incident):
    label = badge_text(incident)
    if not label:
        return ''
    return f'<span style="display:inline-block;padding:7px 12px;border-radius:18px;background:{COLORS.get(incident.get("priority"),"#465e79")};color:#fff;font-size:13px;line-height:1.5;font-weight:bold">{escape(label)}</span>'


def window_text(incident):
    start,end = incident.get('window_start'),incident.get('window_end')
    if isinstance(start,(int,float)) and isinstance(end,(int,float)) and start<end:
        return f'({readable_time(start)}, {readable_time(end)}]'
    return ''


def upstream(incident):
    # Only parse a dependency from recognized error syntax, before untrusted request fields.
    text = re.sub(r'^(?:\[[^\]]*\]\s*)+','',clean(incident.get('title')))
    text = re.split(r', (?:client|request|referrer):',text,maxsplit=1)[0]
    if not re.match(r'AH\d+:',text):
        return ''
    match = re.search(r'(?:remote server |backend: )([a-zA-Z0-9][a-zA-Z0-9._-]*)',text)
    return match[1] if match else ''


def incident_links(base, incident):
    chat = incident_url(base,incident)
    if not chat:
        return None,None
    if incident.get('group_id') is not None and incident.get('opened_at') is not None and incident.get('last_seen_at') is not None:
        # Existing UI datetime-local query fields are UTC minutes; round outward.
        def minute(timestamp):
            return datetime.fromtimestamp(timestamp,timezone.utc).strftime('%Y-%m-%dT%H:%M')
        report = dict(pattern=str(incident['group_id']),preset='custom',
                      **{'from':minute(incident['opened_at']), 'to':minute((int(incident['last_seen_at'])//60+1)*60)})
        for key in ('cluster','namespace','service'):
            if incident.get(key):
                report[key] = str(incident[key])
        return base.rstrip('/')+'/?'+urlencode(report),chat
    # Keep the previous working incident-context route when scoped detail metadata is absent.
    return chat,None


def render_incident(incident, dashboard_url, compact=False):
    e = lambda value: escape(str(value),quote=True)
    short,sentence = summary(incident)
    identifier = clean(incident.get('id'))
    badge = badge_text(incident)
    facts = []
    for label,key in (('Cluster','cluster'),('Namespace','namespace'),('Reporting service','service')):
        if value:=clean(incident.get(key)):
            facts.append((label,value))
    if dependency:=upstream(incident):
        facts.append(('Upstream dependency',dependency))
    for label,key in (('Sample pod','pod'),('Container','container')):
        if value:=clean(incident.get(key)):
            facts.append((label,value))
    for label,key in (('First observed','opened_at'),('Last observed','last_seen_at')):
        if value:=readable_time(incident.get(key)):
            facts.append((label,value))
    window = window_text(incident)
    matching = incident.get('matching_events')
    has_metric = isinstance(matching,int) and not isinstance(matching,bool) and matching>=0 and bool(window)
    checks = selected_checks(incident)
    primary,chat = incident_links(dashboard_url,incident)
    template = str(incident.get('title') or '')
    template_id = clean(incident.get('group_id'))
    plain = ([badge] if badge else []) + [sentence,'']
    if identifier:
        plain.append('Incident ID: '+identifier)
    plain.extend(f'{label}: {value}' for label,value in facts)
    if window:
        plain.append('Alert evaluation window: '+window)
    if has_metric:
        plain.append('Matching events in alert window: '+str(matching))
    if template_id:
        plain.append('Template ID: '+template_id)
    if template:
        plain.extend(['','Log template:',template])
    if checks:
        plain.extend(['','Where to look first (LLM-assisted; possible causes are hypotheses):'])
        if any(c.get('command') for c in checks):
            plain.append('Verify your current kubectl context targets recorded cluster '+clean(incident.get('cluster'))+' before running commands.')
        commands = 0
        for number,check in enumerate(checks,1):
            plain.append(f'{number}. {clean(check["text"])}')
            if check.get('command') and commands<2:
                plain.append(check['command'])
                commands+=1
    if primary:
        plain.extend(['','Open incident: '+primary])
    if chat:
        plain.append('Ask AI Copilot: '+chat)
    identity = 'Incident #'+identifier if identifier else 'Incident'
    pill = badge_html(incident) if compact else ''
    block = f'<p style="margin:0 0 10px;color:#637189;font-size:12px;font-weight:bold;letter-spacing:.6px">{e(identity)} {pill}</p>'
    block += f'<h1 class="email-title" style="font-size:{24 if compact else 27}px;line-height:1.3;margin:0 0 10px;color:#111c32">{e(short)}</h1><p style="font-size:16px;line-height:1.6;margin:0 0 22px;color:#43516b">{e(sentence)}</p>'
    if has_metric:
        minutes = (incident['window_end']-incident['window_start'])/60
        duration = f'{minutes:g} min' if minutes>=1 else f'{minutes*60:g} sec'
        block += f'<table role="presentation" data-section="metrics" style="width:100%;border-collapse:separate;border-spacing:0;border:1px solid #dce3ed;border-radius:8px;background:#f7fafc;margin:0 0 20px"><tr><td style="width:100%;padding:14px 16px;text-align:left"><span style="display:block;color:#637189;font-size:11px;font-weight:bold;letter-spacing:.7px">MATCHING EVENTS · {e(duration)} ALERT WINDOW</span><strong style="display:block;font-size:28px;line-height:1.5;color:{COLORS.get(incident.get("priority"),"#465e79")}">{matching:,}</strong><span style="font-size:12px;line-height:1.5;color:#52627a">{e(window)}</span></td></tr></table>'
    rows = []
    for index in range(0,len(facts),2):
        cells = []
        for label,value in facts[index:index+2]:
            cells.append(f'<td class="fact-cell" style="width:50%;vertical-align:top;padding:8px 12px 8px 0;border-bottom:1px solid #edf1f6;font-size:14px;line-height:1.5;overflow-wrap:anywhere"><span style="color:#637189">{e(label)}:</span> <strong style="font-weight:600">{e(value)}</strong></td>')
        rows.append('<tr>'+''.join(cells)+'</tr>')
    if rows:
        block += '<table role="presentation" style="width:100%;border-collapse:collapse;table-layout:fixed">'+''.join(rows)+'</table>'
    if window:
        block += f'<p style="font-size:13px;line-height:1.6;color:#52627a;margin:12px 0">Alert evaluation window (UTC): <strong>{e(window)}</strong></p>'
    if template:
        block += f'<h2 style="font-size:12px;letter-spacing:.7px;color:#52627a;margin:22px 0 10px">NORMALIZED LOG TEMPLATE{(" · Template ID "+e(template_id)) if template_id else ""}</h2><pre style="white-space:pre-wrap;overflow-wrap:anywhere;word-break:break-word;background:#10182d;color:#edf4ff;border-radius:7px;padding:15px;font-size:13px;line-height:1.65;font-family:Consolas,Monaco,monospace;margin:0">{e(template)}</pre>'
    if checks:
        block += '<table role="presentation" data-section="triage" style="width:100%;border-collapse:collapse;background:#eef7ff;border-left:4px solid #3164d5;margin:22px 0"><tr><td style="padding:16px"><h2 style="color:#254d8e;font-size:17px;margin:0 0 10px">Where to look first</h2>'
        if any(c.get('command') for c in checks):
            block += f'<p style="font-size:12px;line-height:1.5;color:#52627a">Verify your current kubectl context targets recorded cluster <strong>{e(clean(incident.get("cluster")))}</strong> before running commands.</p>'
        commands = 0
        for number,check in enumerate(checks,1):
            block += f'<p style="font-size:14px;line-height:1.6;margin:12px 0 6px"><strong>{number}.</strong> {e(clean(check["text"]))}</p>'
            if check.get('command') and commands<2:
                block += f'<pre data-section="command" style="white-space:pre-wrap;overflow-wrap:anywhere;word-break:break-word;background:#fff;border:1px solid #cbd9e8;border-radius:5px;padding:10px;font-family:Consolas,Monaco,monospace;font-size:12px;line-height:1.6;margin:8px 0 14px">{e(check["command"])}</pre>'
                commands+=1
        block += '</td></tr></table>'
    if primary:
        block += f'<p style="margin:24px 0 0"><a class="email-action" href="{e(primary)}" style="display:inline-block;background:#10182d;color:#fff;padding:12px 17px;margin:0 8px 8px 0;border-radius:6px;font-size:14px;line-height:1.4;font-weight:bold;text-decoration:none">Open incident in IA-Logs</a>'
        if chat:
            block += f'<a class="email-action" href="{e(chat)}" style="display:inline-block;background:#fff;border:1px solid #c8d2df;color:#24344c;padding:11px 17px;border-radius:6px;font-size:14px;line-height:1.4;font-weight:bold;text-decoration:none">Ask AI Copilot</a>'
        block += '</p>'
    return '\n'.join(plain),f'<tr><td class="email-pad" data-section="incident" style="padding:{22 if compact else 26}px;border-bottom:1px solid #dce3ed">{block}</td></tr>'
