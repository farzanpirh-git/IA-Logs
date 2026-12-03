"""Read the downloaded archive through the public Next.js proxy after password rotation."""
import argparse
from getpass import getpass
from http.cookiejar import CookieJar
import json
import sys
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import build_opener, HTTPCookieProcessor, Request


def check(base, username, password):
    http = build_opener(HTTPCookieProcessor(CookieJar()))
    def request(path, *, payload=None, method=None, headers=None, status=200):
        req = Request(base + "/api/v1" + path,
                      data=json.dumps(payload).encode() if payload is not None else None,
                      headers={"Content-Type": "application/json", **(headers or {})}, method=method)
        try:
            with http.open(req, timeout=15) as response:
                assert response.status == status, (path, response.status)
                return json.loads(response.read()) if status != 204 else None
        except HTTPError as error:
            assert error.code == status, (path, error.code, error.read())
            body = json.load(error)
            assert body["code"] and body["message"]
            return body

    session = request("/auth/login", payload=dict(username=username, password=password))
    assert not session["account"]["mustChangePassword"], "Rotate the bootstrap password in the dashboard first"
    assert request("/auth/session")["csrfToken"] == session["csrfToken"]
    scope = {"from": "2026-11-30T00:00:00Z", "to": "2026-12-02T00:00:00Z"}

    def report(path="/dashboard", status=200, **filters):
        return request(path + "?" + urlencode({**scope, **filters}), status=status)

    def counts(dashboard, total):
        assert dashboard["metrics"]["matchingEvents"] == total
        assert sum(sum(b["counts"].values()) for b in dashboard["buckets"]) == total

    all_events = report()
    counts(all_events, 63000)
    assert all_events["ranked"]["total"] == 9
    assert all_events["metrics"]["reportingServices"] == 3
    pod = "logsynth-20261201082310-apache-wh6xw"
    filtered = report(pod=pod)
    counts(filtered, 20000)
    assert filtered["sourceOptions"]["containers"] == ["logsynth-apache"]
    template_id = filtered["ranked"]["items"][0]["template"]["id"]
    path = "/templates/" + template_id
    event_ids = set()
    for number in (1, 2):
        page = report(path, pod=pod, page=number)
        assert page["events"]["total"] == page["row"]["eventCount"] == 20000
        assert len(page["events"]["items"]) == 25
        assessments = {a["id"]: a for a in page["assessments"]}
        for event in page["events"]["items"]:
            assert event["id"] not in event_ids
            event_ids.add(event["id"])
            assert assessments[event["assessmentId"]]["modelVersion"] == "test-stub-v1"
            assert event["source"] == dict(pod=pod, cluster="eks-log-test", namespace="log-generators",
                                           node="ip-10-20-1-132.ec2.internal", container="logsynth-apache",
                                           service="apache", logStream="unknown")
    bounds = {"from": "2026-11-30T12:14:20Z", "to": "2026-11-30T12:14:21Z", "service": "apache"}
    counts(report(**bounds), 52)
    one_second = report(path, pageSize=100, **bounds)
    assert len(one_second["events"]["items"]) == 52
    assert {e["timestamp"] for e in one_second["events"]["items"]} == {bounds["from"]}
    counts(report(**{**bounds, "from": "2026-11-30T12:14:20.100Z"}), 0)
    counts(report(search="AH01114"), 7402)
    assert all("AH01114" in e["originalText"] for e in report(path, search="AH01114")["events"]["items"])
    counts(report(service="apache", minEventsPerMinute=8), 0)
    assert report(path, pod=pod, page=1000)["events"] == dict(page=1000, pageSize=25, total=20000, items=[])
    assert report(path, service="mysql")["row"] is None
    report("/templates/missing", status=404)
    for invalid in ({"to": scope["from"]}, {"priority": "P5"}, {"pageSize": 0}, {"pageSize": 101}):
        report(status=422, **invalid)
    request("/auth/logout", method="POST", headers={"X-CSRF-Token":session["csrfToken"]}, status=204)
    report(status=401)
    print("M1-REPORT / API-01 passed: 63000 dashboard and chart events, 20000 pod events, "
          "52 events in one second, 7402 text matches, source fields, assessment versions and pagination.")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("origin", help="Loopback web origin, e.g. http://127.0.0.1:3100")
    p.add_argument("--username", default="admin")
    p.add_argument("--password-stdin", action="store_true")
    args = p.parse_args()
    check(args.origin.rstrip("/"), args.username,
          sys.stdin.readline().rstrip("\n") if args.password_stdin else getpass())
