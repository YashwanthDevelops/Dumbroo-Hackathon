import { chromium } from "playwright";
import assert from "node:assert/strict";
const browser = await chromium.launch();
try {
 const record = process.env.OLLAMA_DEMO;
 const page = await browser.newPage({
   viewport: {width: 1440,height: 900},
   ...(record ? {recordVideo: {dir: record, size: {width:1440,height:900}}} : {}),
 });
 const video = page.video();
 await page.goto(process.env.OPENBOTS_URL ?? "http://127.0.0.1:5173", {waitUntil:"networkidle"});
 const composer = page.getByLabel("Mission message composer");
 await composer.fill("Check fictional September attendance 94% and 81% and Central route.");
 const send = page.getByRole("button",{name:"Send",exact:true});
 if (!record) {
 await page.getByRole("button",{name:"Mission limits",exact:true}).click();
 await page.getByLabel("Mission scope").fill("School operations");
 await send.click();
 await page.getByText(/Built-in attendance covers September only/).waitFor({timeout:5000});
 await page.getByLabel("Mission scope").fill("September");
 } else await page.waitForTimeout(1200);
 await page.evaluate(() => {
   window.outputSamples = {};
   new MutationObserver(() => {
     for (const el of document.querySelectorAll('[data-answer][data-generating="true"]')) {
       if (!el.textContent) continue;
       const samples = window.outputSamples[el.dataset.answer] ??= [];
       if (samples.at(-1) !== el.textContent) samples.push(el.textContent);
     }
   }).observe(document.body, {subtree:true, childList:true, characterData:true});
 });
 const response = page.waitForResponse(r=>r.url().endsWith("/api/civitas/missions") && r.request().method()==="POST",{timeout:75000});
 const launch = page.waitForResponse(r=>r.url().endsWith("/launch") && r.request().method()==="POST",{timeout:180000});
 await send.click();
 const plan = await (await response).json();
 assert.equal(plan.mission.interpretation_model,"qwen3:1.7b");
 assert.equal(plan.mission.status,"draft",plan.mission.interpretation_error ?? plan.mission.status);
 await page.locator('[data-task-status="running"]').first().waitFor({timeout:15000});
 if (process.env.QA_SHOTS) await page.screenshot({path:process.env.QA_SHOTS+"/active.png"});
 const {mission,assignments} = await (await launch).json();
 const samples = await page.evaluate(() => window.outputSamples);
 console.log("Distinct partial renders",Object.values(samples).map(items=>items.length));
 assert.equal(mission.status,"completed",mission.interpretation_error ?? mission.status);
 assert.ok(assignments.some(a=>a.status==="reviewed"));
 for (const task of assignments) {
   const work = task.output_data.model_work;
   const parts = samples[task.assignment_id] ?? [];
   assert.ok(parts.length > 1 && parts.some(text=>text.length < work.answer.length && work.answer.startsWith(text)), "No live partial answer for " + task.kind);
   assert.equal(work.model,"qwen3:1.7b");
   assert.ok(work.answer && work.latency_ms > 0 && work.completion_tokens > 0);
   console.log(task.kind,work.latency_ms,work.answer.slice(0,160));
 }
 await page.getByText(assignments.length+"/"+assignments.length+" done").waitFor({timeout:10000});
 if (record) {
   await page.waitForTimeout(1000);
   await page.getByRole("group",{name:"Workspace layout"}).getByRole("button",{name:"Canvas"}).click();
   await page.waitForTimeout(1600);
   const analyst = assignments.find(a=>a.kind==="analyze");
   await page.locator('[data-node-id="asgn_'+analyst.assignment_id+'"]').click();
   await page.waitForTimeout(2600);
 }
 const reviewer = assignments.find(a=>a.kind==="verify");
 await page.locator('[data-node-id="asgn_'+reviewer.assignment_id+'"]').click();
 if (record) await page.waitForTimeout(2100);
 await page.getByText("Execution data").click({timeout:5000});
 await page.locator("pre").filter({hasText:"model_work"}).first().waitFor({timeout:5000});
 if (process.env.QA_SHOTS) await page.screenshot({path:process.env.QA_SHOTS+"/done.png"});
 if (record && video) {
   await page.waitForTimeout(2300);
   await page.getByRole("button",{name:"Results",exact:true}).click();
   await page.waitForTimeout(2500);
   await page.close();
   await video.saveAs(record+"/Openbots-token-stream.webm");
   await video.delete();
 }
 console.log("PASS",mission.status,mission.interpretation_model,assignments.length);
} finally { await browser.close(); }
