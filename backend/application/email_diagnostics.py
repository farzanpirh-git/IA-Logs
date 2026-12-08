"""Email-only diagnostic options: source-grounded text and read-only commands."""
import re
import shlex


def resource(value, limit=253):
    return (isinstance(value,str) and 0<len(value)<=limit and
            re.fullmatch(r'[a-z0-9](?:[a-z0-9.-]*[a-z0-9])?',value) is not None)


def candidates(incident):
    cluster,ns,pod,container = (incident.get(k) for k in ('cluster','namespace','pod','container'))
    known = isinstance(cluster,str) and bool(cluster.strip()) and resource(ns,63) and resource(pod)
    options = []
    if known and resource(container,63):
        options.append(dict(id='reporter-logs',
            text=f'Read the reporting container {container} in pod {pod} for preceding errors and repeated upstream failures. This is the reporter, not an identified upstream pod.',
            command=f'kubectl -n {shlex.quote(ns)} logs {shlex.quote(pod)} -c {shlex.quote(container)} --tail=50'))
    else:
        options.append(dict(id='reporter-logs',text='Review the reporting service logs in the alert window for preceding errors and repeated failures.'))
    if known:
        options.append(dict(id='reporter-status',
            text=f'Inspect the reporting pod {pod} for its current status and restart counts; these checks do not establish the upstream dependency’s health.',
            command=f'kubectl -n {shlex.quote(ns)} get pod {shlex.quote(pod)} -o wide'))
    options.append(dict(id='impact',text='Compare service errors and healthy replica counts during the recorded alert window to establish impact. Root cause and impact are not established by this log alone.'))
    return options[:3]


def selected_checks(incident):
    """Never render a supplied command: derive it from the ID and recorded source."""
    allowed = {option['id']:option for option in candidates(incident)}
    selected = []
    seen = set()
    for check in incident.get('suggested_checks',[])[:3]:
        if isinstance(check,dict):
            identifier = check.get('id')
            if identifier in allowed and identifier not in seen:
                selected.append(allowed[identifier])
                seen.add(identifier)
        elif isinstance(check,str):
            # Previous prepared emails are immutable. Support legacy advisory text
            # without promoting embedded shell text into an executable code box.
            text = re.split(r'\bkubectl\b',check,maxsplit=1)[0].rstrip(' :')
            if text:
                selected.append(dict(text=text))
    return selected
