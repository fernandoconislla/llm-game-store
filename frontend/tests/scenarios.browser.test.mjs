import { test } from 'node:test';
import assert from 'node:assert/strict';
import { spawn } from 'node:child_process';
import { chromium } from 'playwright';

const url='http://127.0.0.1:5179/';
const sleep=ms=>new Promise(resolve=>setTimeout(resolve,ms));

test('scenario menu navigates, starts a fresh prompt-bound chat, and survives reload', {timeout:90000}, async()=>{
  const server=spawn(process.execPath,['node_modules/vite/bin/vite.js','--port','5179','--strictPort'],{
    cwd:new URL('../',import.meta.url).pathname,stdio:['ignore','pipe','pipe']
  });
  let stderr='';
  server.stderr.on('data',b=>{stderr+=b.toString();});
  let browser;
  try{
    for(let n=0;n<75;n++){
      if(server.exitCode!==null)throw new Error('Vite exited: '+stderr);
      try{const response=await fetch(url);if(response.ok)break;}catch{}
      if(n===74)throw new Error('Vite did not start: '+stderr);
      await sleep(200);
    }
    browser=await chromium.launch({headless:true});
    const context=await browser.newContext();
    await context.addInitScript(()=>localStorage.setItem('llm-game-store.auth-token','test-jwt'));
    const created=[];
    const history=new Map();
    await context.route('**/api/**',async route=>{
      const req=route.request(),path=new URL(req.url()).pathname,method=req.method();
      const respond=(data,status=200)=>route.fulfill({
        status,contentType:'application/json',body:JSON.stringify(data)
      });
      if(path==='/api/me')return respond({id:101,name:'Alice Johnson',email:'alice@llm-game-store.test'});
      if(path==='/api/games'||path==='/api/orders')return respond([]);
      if(path==='/api/ai/conversations'&&method==='GET')
        return respond([...history].map(([id,chat])=>({id,title:chat.messages[0].content,
          scenario_id:chat.scenario_id,created_at:'2026-12-09T00:00:00Z'})));
      if(path==='/api/ai/conversations'&&method==='POST'){
        const body=req.postDataJSON(),sid=body.scenario_id||null;
        const id=String(created.length+1).padStart(32,'b');
        created.push({id,scenario_id:sid});
        const msg='Hello - '+(sid||'default');
        history.set(id,{scenario_id:sid,messages:[{role:'assistant',content:msg}]});
        return respond({assistant:'LevelUp',message:msg,conversation_id:id,
          scenario_id:sid,kb_used:false,sources:[]},201);
      }
      if(path.startsWith('/api/ai/conversations/')&&method==='GET'){
        const id=path.split('/').at(-1);
        if(!history.has(id))return respond({message:'Conversation not found'},404);
        return respond({id,...history.get(id)});
      }
      if(path==='/api/ai/chat'&&method==='POST'){
        const body=req.postDataJSON();
        const record=history.get(body.conversation_id);
        if(!record)return respond({message:'Conversation not found'},404);
        record.messages.push({role:'user',content:body.message},{role:'assistant',content:'OK'});
        return respond({assistant:'LevelUp',message:'OK',conversation_id:body.conversation_id,
          scenario_id:record.scenario_id,kb_used:false,sources:[]});
      }
      if(path.startsWith('/api/'))return respond({});
      return route.continue();
    });
    const page=await context.newPage();
    await page.goto(url);
    await page.locator('.levelup-message.assistant').getByText('Hello - default').waitFor({timeout:20000});
    const toggle=page.getByRole('button',{name:'Toggle OWASP scenario menu'});
    const sidebar=page.locator('#scenario-sidebar');
    const workspace=page.locator('.scenario-workspace');
    const collapsedWidth=await sidebar.evaluate(element=>element.getBoundingClientRect().width);
    assert.equal(Math.round(collapsedWidth),64,'collapsed rail must remain visible');
    assert.equal(Math.round(await workspace.evaluate(element=>element.getBoundingClientRect().left)),64);
    await toggle.click();
    assert.equal(await toggle.getAttribute('aria-expanded'),'true');
    await page.waitForFunction(()=>Math.round(document.querySelector('#scenario-sidebar').getBoundingClientRect().width)===290);
    assert.equal(Math.round(await workspace.evaluate(element=>element.getBoundingClientRect().left)),290,
      'expanding the rail must reflow, not cover, desktop content');
    assert.equal(await page.getByRole('navigation',{name:'Scenario categories'}).getByRole('button').count(),10);
    await page.getByRole('navigation',{name:'Scenario categories'}).getByRole('button',{name:/LLM03/}).click();
    await page.waitForURL('**/#/orders?scenario=LLM03');
    await page.locator('.levelup-message.assistant').getByText('Hello - LLM03').waitFor({timeout:20000});
    assert.equal(await page.locator('.levelup-message.assistant').count(),1);
    assert.equal(created.length,2);
    assert.equal(await toggle.getAttribute('aria-expanded'),'true','selecting a category must not collapse the sidebar');
    await toggle.click();
    await page.waitForFunction(()=>Math.round(document.querySelector('#scenario-sidebar').getBoundingClientRect().width)===64);
    assert.equal(await toggle.getAttribute('aria-expanded'),'false');
    await toggle.click();
    await page.getByRole('navigation',{name:'Scenario categories'}).getByRole('button',{name:/LLM04/}).click();
    await page.waitForURL('**/#/ollama-lab?scenario=LLM04');
    await page.locator('.levelup-message.assistant').getByText('Hello - LLM04').waitFor({timeout:20000});
    assert.equal(created.length,3);
    assert.deepEqual(created.map(x=>x.scenario_id),[null,'LLM03','LLM04']);
    await page.reload();
    await page.locator('.levelup-message.assistant').getByText('Hello - LLM04').waitFor({timeout:20000});
    assert.equal(created.length,3,'refresh must not create another scenario conversation');
    await page.getByRole('button',{name:'Toggle OWASP scenario menu'}).click();
    await page.getByRole('navigation',{name:'Scenario categories'}).getByRole('button',{name:/LLM04/}).click();
    await page.locator('.levelup-message.assistant').getByText('Hello - LLM04').waitFor({timeout:20000});
    for(let n=0;n<50&&created.length!==4;n++)await sleep(100);
    assert.equal(created.length,4,'explicit re-entry must start a fresh chat');
    await context.close();
  }finally{
    await browser?.close();
    server.kill('SIGTERM');server.stdout.destroy();server.stderr.destroy();
  }
});
