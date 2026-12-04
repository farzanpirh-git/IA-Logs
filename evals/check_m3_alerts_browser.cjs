const {chromium}=require("playwright-core");
const assert=require("node:assert/strict");
const origin=process.argv[2], verify=process.argv.includes("--verify");
const pass=process.env.M3_TEST_PASSWORD;
async function run(){
 const browser=await chromium.launch({channel:"chrome",headless:true});
 try{
  const page=await browser.newPage();
  await page.goto(origin+"/alerts");
  await page.getByLabel("Username",{exact:true}).fill("admin");
  await page.getByLabel("Password",{exact:true}).fill(verify?pass:"admin");
  await page.getByRole("button",{name:"Sign in",exact:true}).click();
  if(!verify){
   await page.locator("[name=currentPassword]").fill("admin");
   await page.locator("[name=newPassword]").fill(pass);
   await page.getByRole("button",{name:"Change password",exact:true}).click();
  }
  await page.getByRole("heading",{name:"Alert rules",exact:true}).waitFor();
  if(verify){
   await page.getByText("sent",{exact:true}).waitFor();
   await page.getByRole("button",{name:/1 · qualifying template fixture/}).waitFor();
   const data=await (await page.request.get(origin+"/api/v1/alerts/digests")).json();
   assert.equal(data.total,1);
   assert.equal(data.items[0].status,"sent");
   assert.deepEqual(data.items[0].recipientSnapshot,["ops@example.test"]);
   const incidents=await (await page.request.get(origin+"/api/v1/incidents")).json();
   assert.equal(incidents.total,1);
   assert.equal(incidents.items[0].templateId,"1");
  }else{
   await page.getByLabel("Recipient email").fill("ops@example.test");
   await page.getByRole("button",{name:"Add recipient",exact:true}).click();
   await page.getByText("Recipient added.",{exact:true}).waitFor();
   for(const [id,policy] of [["1","Always eligible"],["2","Muted"]]){
    await page.getByRole("combobox",{name:/^Log template/}).selectOption(id);
    await page.getByRole("combobox",{name:/^Alert policy/}).selectOption(policy);
    if(id==="1"){
     await page.getByLabel("Minimum matching events").fill("5");
     await page.getByLabel("Within (minutes)").fill("5");
    }
    await page.getByRole("button",{name:"Save policy",exact:true}).click();
    await page.getByText("Alert policy saved.",{exact:true}).waitFor();
   }
  }
  console.log(verify?"PASS: one sent digest, persisted snapshot, one open issue, muted template absent.":"PASS: frontend saved qualifying override, muted override and recipient.");
 }finally{await browser.close();}
}
run().catch(e=>{console.error(e);process.exitCode=1;});
