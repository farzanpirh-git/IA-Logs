const {chromium} = require("playwright-core");
const assert = require("node:assert/strict");
const origin = process.argv[2] || "http://127.0.0.1:3105";
const pass = process.env.M3_TEST_PASSWORD;
const resume = process.argv.includes("--resume");
const verify = process.argv.includes("--verify");
const base = origin + "/api/v1";
const button = (page,name)=>page.getByRole("button",{name,exact:true});
async function submit(page,name,path,method="POST"){
  const [res] = await Promise.all([
    page.waitForResponse(r=>r.url()===base+path && r.request().method()===method),
    button(page,name).click(),
  ]);
  assert.equal(res.status(),200,await res.text());
  return res.json();
}
(async()=>{
  assert.ok(pass && pass.length>=8,"Set M3_TEST_PASSWORD for this isolated volume");
  const browser=await chromium.launch({channel:"chrome",headless:true});
  try {
    const page=await browser.newPage();
    await page.goto(origin+"/settings");
    await page.getByLabel("Username",{exact:true}).fill("admin");
    await page.getByLabel("Password",{exact:true}).fill((verify||resume)?pass:"admin");
    await submit(page,"Sign in","/auth/login");
    if(!verify && !resume){
      await page.locator("[name=currentPassword]").fill("admin");
      await page.locator("[name=newPassword]").fill(pass);
      await submit(page,"Change password","/account","PATCH");
    }
    await page.getByRole("heading",{name:"Chat LLM"}).waitFor();
    await page.locator("[name=baseUrl]").fill("http://host.docker.internal:8081/v1");
    const result=await submit(page,"Test connection","/settings/chat-endpoint/test");
    assert.equal(result.status,"reachable",JSON.stringify(result));
    await submit(page,"Save chat base URL","/settings/chat-endpoint","PUT");
    await page.goto(origin+"/alerts");
    await page.getByRole("combobox",{name:/^Log template/}).selectOption("1");
    if(!verify){
      if (!await page.getByText("ops@example.test",{exact:true}).count()) {
        await page.getByLabel("Recipient email").fill("ops@example.test");
        await submit(page,"Add recipient","/alerts/recipients");
      }
      await page.getByRole("combobox",{name:/^Alert policy/}).selectOption("Always eligible");
      await page.getByLabel("Minimum matching events").fill("5");
      await page.getByLabel("Within (minutes)").fill("5");
      await submit(page,"Save policy","/alerts/rules/1","PUT");
      assert.equal((await submit(page,"Test with sample logs","/alerts/rules/1/preview")).qualifies,true);
      await page.getByRole("combobox",{name:/^Log template/}).selectOption("2");
      await page.getByRole("combobox",{name:/^Alert policy/}).selectOption("Muted");
      await submit(page,"Save policy","/alerts/rules/2","PUT");
      assert.equal((await submit(page,"Test with sample logs","/alerts/rules/2/preview")).qualifies,false);
    }
    const scope="/chat?preset=custom&from=2026-12-01T08:24&to=2026-12-01T08:25&service=apache&pod=logsynth-20261201082310-apache-wh6xw&patterns=1";
    await page.goto(origin+scope);
    if(!verify){
      await page.getByLabel("Message",{exact:true}).fill("Give two short observations and one possible cause supported by these logs.");
      const reply=page.waitForResponse(r=>r.url().match(/\/chat\/threads\/[^/]+\/messages$/)&&r.request().method()==="POST",{timeout:120000});
      await button(page,"Send").click();
      const response=await reply;
      assert.equal(response.status(),200,await response.text());
      const turn=await response.json();
      assert.ok(turn.assistantMessage.content.length>0);
      assert.ok(turn.assistantMessage.evidence.length>0);
      assert.ok(turn.assistantMessage.evidence.every(e=>e.templateId==="1"));
      console.log("Gemma reply:",turn.assistantMessage.content);
      await page.reload();
    }
    const history=page.locator("aside article button").first();
    await history.waitFor();
    await history.click();
    await page.getByText("Give two short observations and one possible cause supported by these logs.",{exact:true}).waitFor();
    await page.getByRole("link",{name:"Inspect evidence"}).first().waitFor();
    const session=await (await page.request.get(base+"/auth/session")).json();
    const headers={"X-CSRF-Token":session.csrfToken};
    const reports=await (await page.request.get(base+"/dashboard?from=2026-11-30T00:00Z&to=2026-12-02T00:00Z")).json();
    assert.equal(reports.metrics.matchingEvents,63000);
    const list=await (await page.request.get(base+"/chat/threads")).json();
    const thread=list.items[0];
    assert.equal(thread.scope.report.service,"apache");
    const detail=await (await page.request.get(base+"/chat/threads/"+thread.id)).json();
    assert.equal(detail.messages.length,2);
    const other=await browser.newContext();
    assert.equal((await other.request.get(base+"/chat/threads/"+thread.id)).status(),401);
    await other.close();
    console.log("PASS live Gemma: connection, scoped reply, persisted conversation, evidence links; alert rules/recipient/preview.");
  } finally {await browser.close();}
})().catch(e=>{console.error(e);process.exitCode=1;});
