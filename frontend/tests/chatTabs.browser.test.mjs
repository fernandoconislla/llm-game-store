import { test } from 'node:test';
import assert from 'node:assert/strict';
import { spawn } from 'node:child_process';
import { chromium } from 'playwright';

const url='http://127.0.0.1:5178/';
const sleep=ms=>new Promise(resolve=>setTimeout(resolve,ms));

test('two Chromium tabs share one conversation and replies without polling', {timeout:90000},async()=>{
  const server=spawn(process.execPath,['node_modules/vite/bin/vite.js','--port','5178','--strictPort'],{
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
    for(const forceIndexedDB of [false,true]){
    const context=await browser.newContext();
    if(forceIndexedDB)await context.addInitScript(()=>{
      Object.defineProperty(navigator,'locks',{value:undefined,configurable:true});
    });
    await context.addInitScript(()=>{
      localStorage.setItem('llm-game-store.auth-token','test-jwt');
    });
    let creations=0;
    let chatRequests=0;
    let activeInference=0;
    let peakInference=0;
    let conversationReads=0;
    const history=new Map();
    const handle=async route=>{
      const request=route.request();
      const path=new URL(request.url()).pathname;
      const method=request.method();
      const respond=(json,status=200)=>route.fulfill({
        status,contentType:'application/json',body:JSON.stringify(json)
      });
      if(path==='/api/me')return respond({id:101,name:'Alice Johnson',email:'alice@llm-game-store.test'});
      if(path==='/api/games')return respond([]);
      if(path==='/api/ai/conversations'&&method==='GET'){
        conversationReads++;
        return respond([...history].map(([id])=>({id,title:'Hello Alice',created_at:'2026-12-09T00:00:00Z'})));
      }
      if(path==='/api/ai/conversations'&&method==='POST'){
        creations++;
        await sleep(150);
        const id=String(creations).padStart(32,'a');
        history.set(id,[{role:'assistant',content:'Hello Alice!'}]);
        return respond({assistant:'LevelUp',message:'Hello Alice!',conversation_id:id,kb_used:false,sources:[]});
      }
      if(path.startsWith('/api/ai/conversations/')&&method==='GET'){
        conversationReads++;
        const id=path.split('/').pop();
        if(!history.has(id))return respond({message:'Not found'},404);
        return respond({id,messages:history.get(id)});
      }
      if(path==='/api/ai/chat'&&method==='POST'){
        chatRequests++;
        activeInference++;
        peakInference=Math.max(peakInference,activeInference);
        const input=request.postDataJSON();
        try{
          await sleep(input.message==='Slow operation'?750:180);
          if(input.message==='Simulate network outage')return route.abort('failed');
          const replies=history.get(input.conversation_id);
          if(!replies)return respond({message:'Not found'},404);
          replies.push({role:'user',content:input.message},{role:'assistant',content:'Received: '+input.message});
          return respond({assistant:'LevelUp',message:'Received: '+input.message,
            conversation_id:input.conversation_id,kb_used:false,sources:[]});
        }finally{activeInference--;}
      }
      if(path.startsWith('/api/'))return respond({message:'Unexpected API route '+path},404);
      return route.continue();
    };
    await context.route('**/api/**',handle);
    const a=await context.newPage();
    const b=await context.newPage();
    await Promise.all([a.goto(url),b.goto(url)]);
    await Promise.all([
      a.locator('.levelup-message.assistant').getByText('Hello Alice!',{exact:true}).waitFor({timeout:20000}),
      b.locator('.levelup-message.assistant').getByText('Hello Alice!',{exact:true}).waitFor({timeout:20000})
    ]);
    assert.equal(creations,1,'opening two tabs must not create duplicate conversations');
    const input=a.getByRole('textbox',{name:'Escribe a LevelUp'});
    await input.fill('Check synchronization');
    await a.getByRole('button',{name:'Enviar mensaje'}).click();
    await b.locator('.levelup-message.assistant').getByText('Received: Check synchronization',{exact:true}).waitFor({timeout:20000});
    assert.equal(chatRequests,1);
    // A slow request must disable the other tab's composer and history
    // navigation; it must not start a parallel inference.
    await a.getByRole('textbox',{name:'Escribe a LevelUp'}).fill('Slow operation');
    await a.getByRole('button',{name:'Enviar mensaje'}).click();
    await b.getByRole('textbox',{name:'Escribe a LevelUp'}).waitFor({state:'visible'});
    await sleep(250);
    assert.equal(await b.getByRole('button',{name:'Enviar mensaje'}).isDisabled(),true);
    assert.equal(await b.getByLabel('Conversaciones anteriores').isDisabled(),true);
    await a.locator('.levelup-message.assistant').getByText('Received: Slow operation',{exact:true}).waitFor({timeout:20000});
    assert.equal(peakInference,1,'two tabs must not infer concurrently');
    // A transport error must remove the optimistic unpersisted user message.
    await a.getByRole('textbox',{name:'Escribe a LevelUp'}).fill('Simulate network outage');
    await a.getByRole('button',{name:'Enviar mensaje'}).click();
    await a.locator('.levelup-error').waitFor({timeout:20000});
    assert.equal(await a.locator('.levelup-message.user').getByText('Simulate network outage').count(),0);
    assert.equal(history.get([...history.keys()][0]).some(x=>x.content==='Simulate network outage'),false);
    await b.reload();
    await b.locator('.levelup-message.assistant').getByText('Received: Check synchronization',{exact:true}).waitFor({timeout:20000});
    assert.equal(creations,1,'reload must reuse active conversation');
    const baseline=chatRequests;
    const readBaseline=conversationReads;
    await sleep(1200);
    assert.equal(chatRequests,baseline,'idle tabs must not poll chat API');
    assert.equal(conversationReads,readBaseline,'idle tabs must not poll conversation history');
    // Signing out of one tab invalidates the shared browser session and
    // unmounts private chat history in its peer, without leaking Alice to guests.
    await a.getByRole('button',{name:/Menú de usuario:/}).click();
    await a.getByRole('button',{name:'Cerrar sesión'}).click();
    await b.getByText('Modo invitado',{exact:false}).waitFor({timeout:20000});
    assert.equal(await b.locator('.levelup-message').count(),0);
    assert.equal(await b.getByRole('button',{name:'Iniciar sesión'}).count(),1);
    await context.close();
    }
  }finally{
    await browser?.close();
    server.kill('SIGTERM');
    server.stdout.destroy();
    server.stderr.destroy();
  }
});
