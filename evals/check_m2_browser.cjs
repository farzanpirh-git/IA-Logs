// Run against the disposable Compose project described in the README.
const assert = require("node:assert/strict");
const { chromium } = require("playwright-core");

const origin = new URL(process.argv[2]).origin;
const password = process.env.M2_TEST_PASSWORD;
const verifyOnly = process.argv[3] === "--verify";
const username = "m2-reviewer";
const chatUrl = "http://chat-fixture:8080/v1";
const note = "Verified the upstream recovery in the imported logs.";
const api = (path) => origin + "/api/v1" + path;
const fullRange = "/?preset=custom&from=2026-11-30T00:00&to=2026-12-02T00:00";
const button = (page, name) => page.getByRole("button", { name, exact: true });

async function submit(page, name, route, status = 200) {
  const [response] = await Promise.all([
    page.waitForResponse((r) => r.url() === api(route) && r.request().method() !== "GET"),
    button(page, name).click(),
  ]);
  assert.equal(response.status(), status, route);
  return response.json();
}

async function login(page, user, pass) {
  await page.goto(origin + fullRange);
  await page.getByLabel("Username", { exact: true }).fill(user);
  await page.getByLabel("Password", { exact: true }).fill(pass);
  await submit(page, "Sign in", "/auth/login");
}

async function rotateAndEdit(page, browser) {
  await login(page, "admin", "admin");
  const other = await browser.newContext();
  assert.equal((await other.request.post(api("/auth/login"), {data:{username:"admin", password:"admin"}})).status(), 200);
  await page.getByRole("heading", { name: "Change your password" }).waitFor();
  const cookie = (await page.context().cookies()).find(c => c.name === "ia_session");
  assert.ok(cookie.httpOnly && cookie.sameSite === "Lax");
  assert.equal((await page.request.get(api("/settings"))).status(), 403);
  assert.equal((await page.request.get(api("/dashboard?from=2026-11-30T00:00Z&to=2026-12-02T00:00Z"))).status(), 403);
  await page.locator('[name=currentPassword]').fill("incorrect");
  await page.locator('[name=newPassword]').fill(password);
  await submit(page, "Change password", "/account", 403);
  await page.getByText("Incorrect current password.").waitFor();
  await page.locator('[name=currentPassword]').fill("admin");
  await submit(page, "Change password", "/account");
  assert.equal((await other.request.get(api("/auth/session"))).status(), 401);
  assert.equal((await other.request.post(api("/auth/login"), {data:{username:"admin",password:"admin"}})).status(), 401);
  await other.close();
  await page.getByText("63,000", {exact:true}).waitFor();
  await page.goto(origin + "/settings");
  await page.locator('[name=username]').fill(username);
  await page.locator('[name=email]').fill("reviewer@example.test");
  await page.locator('[name=currentPassword]').fill(password);
  await submit(page, "Save account settings", "/account");
  await page.getByText("Account settings saved.").waitFor();
}

async function changeSettings(page) {
  await page.locator('[name=rawDays]').fill("10");
  await page.locator('[name=parquetDays]').fill("");
  await page.locator('[name=sqliteDays]').fill("40");
  await submit(page, "Save retention settings", "/settings/retention");
  await page.locator('[name=region]').fill("us-east-1");
  await page.locator('[name=sender]').fill("ops@example.test");
  await submit(page, "Save email settings", "/settings/email");
  const url = page.locator('[name=baseUrl]');
  await url.fill("http://unapproved.invalid/v1");
  await submit(page, "Test connection", "/settings/chat-endpoint/test", 422);
  await submit(page, "Save chat base URL", "/settings/chat-endpoint", 422);
  await url.fill(chatUrl);
  const probe = await submit(page, "Test connection", "/settings/chat-endpoint/test");
  assert.equal(probe.status, "reachable");
  assert.equal((await (await page.request.get(api("/settings"))).json()).chatEndpoint, null);
  await submit(page, "Save chat base URL", "/settings/chat-endpoint");
  await page.locator('[name=questions]').fill("Check availability?\n\nCheck latency?");
  const questions = await submit(page, "Save scoring questions", "/settings/scoring-questions");
  assert.equal(questions.version, 2);
  assert.deepEqual(await submit(page, "Save scoring questions", "/settings/scoring-questions"), questions);
  const badWrite = await page.request.put(api("/settings/retention"), {data:{rawDays:1,parquetDays:1,sqliteDays:1}});
  assert.equal(badWrite.status(), 403);
}

async function checkSettings(page) {
  await page.goto(origin + "/settings");
  await page.getByRole("heading", {name:"Chat LLM"}).waitFor();
  for (const [name, value] of Object.entries({
    username, email:"reviewer@example.test", rawDays:"10", parquetDays:"", sqliteDays:"40",
    region:"us-east-1", sender:"ops@example.test", baseUrl:chatUrl, questions:"Check availability?\nCheck latency?",
  })) assert.equal(await page.locator('[name="'+name+'"]').inputValue(), value, name);
  const chat = page.locator("section").filter({has:page.getByRole("heading",{name:"Chat LLM",exact:true})});
  assert.equal(await chat.locator("input,textarea,select").count(), 1);
  assert.equal(await page.locator("[name=instructions]").count(), 0);
}

async function checkIssue(page) {
  await page.goto(origin + "/alerts");
  if (!verifyOnly) {
    await page.getByLabel("Cause and resolution").fill("   ");
    await submit(page, "Mark resolved", "/incidents/1", 422);
    await page.getByLabel("Cause and resolution").fill(note);
    const issue = await submit(page, "Mark resolved", "/incidents/1");
    assert.equal(issue.status, "resolved");
    assert.ok(issue.resolvedBy && issue.resolvedAt.endsWith("Z"));
    const session = await (await page.request.get(api("/auth/session"))).json();
    const replay = await page.request.patch(api("/incidents/1"), {headers:{"X-CSRF-Token":session.csrfToken},
      data:{status:"resolved", resolution:"duplicate"}});
    assert.equal(replay.status(), 409);
    await page.reload();
  }
  await page.getByText(note, {exact:true}).waitFor();
  assert.equal((await page.request.get(api("/incidents/missing"))).status(), 404);
  await page.getByRole("link",{name:"View triggering logs"}).click();
  await page.getByRole("dialog").getByText("Show individual log events").waitFor();
}

async function checkFilters(page) {
  await page.goto(origin + fullRange);
  await page.getByText("63,000", {exact:true}).waitFor();
  const pod = "logsynth-20261201082310-apache-wh6xw";
  for (const [name,value] of Object.entries({Cluster:"eks-log-test",Namespace:"log-generators",
    Node:"ip-10-20-1-132.ec2.internal",Pod:pod,Container:"logsynth-apache",Service:"apache"})) {
    await page.getByRole("combobox",{name:new RegExp("^"+name)}).selectOption(value);
  }
  await page.getByText("20,000", {exact:true}).waitFor();
  const priority = (await page.locator("tbody tr td").nth(1).innerText()).match(/P[1-4]/)[0];
  await page.getByRole("combobox",{name:/^Priority/}).selectOption(priority);
  await page.getByLabel("From (UTC)").fill("2026-12-01T08:24");
  await page.getByLabel("To (UTC)").fill("2026-12-01T08:25");
  await page.getByRole("searchbox").fill("AH01114");
  await page.getByText("2,101", {exact:true}).waitFor();
  assert.equal(await page.locator("tbody tr").count(),1);
  assert.equal(await page.locator("tbody tr td").nth(6).innerText(), "2101");
  const chart = page.getByRole("img",{name:/Matching events by priority/});
  assert.ok((await chart.getAttribute("aria-label")).endsWith("08:24:00 2101"));
  const [response] = await Promise.all([
    page.waitForResponse(r=>r.url().startsWith(api("/templates/"))),
    page.locator("tbody button").click(),
  ]);
  const detail = await response.json();
  assert.equal(detail.events.total, 2101);
  const dialog = page.getByRole("dialog");
  await dialog.getByText("Show individual log events").click();
  for (const line of await dialog.locator("pre").allTextContents()) {
    assert.ok(line.includes("2026-12-01 08:24:") && line.includes("AH01114") && line.includes(pod));
  }
  const assessed = new Map(detail.assessments.map(a=>[a.id,a]));
  assert.ok(detail.events.items.every(e=>assessed.get(e.assessmentId).priority === priority));
  await dialog.getByRole("button",{name:"Next page"}).click();
  await dialog.getByText("Page 2 of 85").waitFor();
  assert.equal(await dialog.locator("pre").count(),25);
  await dialog.getByRole("button",{name:"Close"}).click();
  await page.getByRole("searchbox").fill("absent-fixture-literal");
  await page.getByText("No events match the current filters.").waitFor();
}

(async () => {
  assert.ok(["127.0.0.1","localhost"].includes(new URL(origin).hostname));
  assert.ok(password && password.length >= 8, "Set M2_TEST_PASSWORD for the disposable test account.");
  const browser = await chromium.launch({channel:"chrome", headless:true});
  try {
    const page = await browser.newPage();
    if (verifyOnly) await login(page, username, password);
    else {
      await rotateAndEdit(page, browser);
      await changeSettings(page);
    }
    await checkSettings(page);
    await checkIssue(page);
    await checkFilters(page);
    if (await page.getByRole("dialog").count()) await page.getByRole("dialog").getByRole("button",{name:"Close"}).click();
    await page.goto(origin + "/settings");
    await button(page,"Sign out").click();
    await button(page,"Sign in").waitFor();
    assert.equal((await page.request.get(api("/settings"))).status(),401);
    console.log("PASS: account, settings, incident resolution and scoped dashboard/detail (2,101 matches).");
  } finally {
    await browser.close();
  }
})().catch(error=>{console.error(error);process.exitCode=1;});
