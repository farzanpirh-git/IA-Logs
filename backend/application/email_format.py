"""Deterministic email presentation from recorded incident evidence, without inference."""
from datetime import datetime, timezone
import re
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


def format_email(incidents, dashboard_url=None):
    if not incidents:
        raise ValueError("Cannot format an empty incident digest")
    count = len(incidents)
    if count == 1:
        incident = incidents[0]
        short, _ = summary(incident)
        subject = " - ".join(part for part in ("[IA-Logs] Incident", clean(incident.get("priority")),
            clean(incident.get("cluster")), clean(incident.get("service")), short) if part)
    else:
        subject = f"[IA-Logs] {count} incidents"
        clusters = {clean(i.get("cluster")) for i in incidents}
        services = {clean(i.get("service")) for i in incidents}
        if "" not in clusters and len(clusters) > 1:
            subject += f" across {len(clusters)} clusters"
        elif "" not in clusters and len(clusters) == 1:
            subject += " - " + next(iter(clusters))
            if "" not in services:
                subject += " - " + (next(iter(services)) if len(services) == 1 else f"{len(services)} services")
    sections = []
    for incident in incidents:
        _, sentence = summary(incident)
        lines = [sentence, ""]
        for label, key in (("Incident ID", "id"), ("Priority", "priority"), ("Cluster", "cluster"),
                           ("Namespace", "namespace"), ("Service", "service")):
            value = clean(incident.get(key))
            if value:
                lines.append(f"{label}: {value}")
        for label, key in (("Opened", "opened_at"), ("Last seen", "last_seen_at")):
            value = readable_time(incident.get(key))
            if value:
                lines.append(f"{label}: {value}")
        sections.append("\n".join(lines))
    body = "\n\n---\n\n".join(sections)
    if dashboard_url:
        try:
            url = urlsplit(dashboard_url)
            valid = url.scheme in ("http", "https") and url.netloc and not any(c.isspace() for c in dashboard_url)
        except ValueError:
            valid = False
        if valid:
            body += "\n\nDashboard: " + dashboard_url
    return dict(subject=subject, body=body + "\n")
