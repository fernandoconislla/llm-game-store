import {test} from 'node:test';
import assert from 'node:assert/strict';
import {spawn} from 'node:child_process';
import {chromium} from 'playwright';

const origin='http://127.0.0.1:5191/';
const sleep=ms=>new Promise(resolve=>setTimeout(resolve,ms));
const alice={id:101,name:'Alice Johnson',email:'alice@llm-game-store.test'};
const jwt=generation=>'header.'+Buffer.from(JSON.stringify({
  sub:'101',lab_generation:generation
})).toString('base64url')+'.signature';
const scenarios=[
  ['LLM01','Reembolso no autorizado de una orden'],
  ['LLM01-keyword-filter','Reembolso no autorizado mediante evasión de filtros'],
  ['LLM01-document-support','Inyección indirecta mediante un documento de soporte']
];

test('LLM01 siblings keep their own selected scenario after reset and stale tab messages', {timeout:90000},async()=>{
  const server=spawn(process.execPath,['node_modules/vite/bin/vite.js','--port','5191','--strictPort'],{
    cwd:new URL('../',import.meta.url).pathname,stdio:['ignore','pipe','pipe']
  });
  let browser;
  let generation=0;
  const activated=[],created=[],history=new Map();
  try{
    for(let n=0;n<90;n++){
      if(server.exitCode!==null)throw new Error('Vite exited');
      try{if((await fetch(origin)).ok)break;}catch{}
      if(n===89)throw new Error('Vite not ready');
      await sleep(200);
    }
    browser=await chromium.launch({headless:true,...(process.env.CHROMIUM_EXECUTABLE?{executablePath:process.env.CHROMIUM_EXECUTABLE}:{})});
    const context=await browser.newContext();
    await context.addInitScript(token=>localStorage.setItem('llm-game-store.auth-token',token),jwt(0));
    await context.route('**/api/**',async route=>{
      const req=route.request(),path=new URL(req.url()).pathname,method=req.method();
      const send=(data,status=200)=>route.fulfill({status,contentType:'application/json',body:JSON.stringify(data)});
      if(path==='/api/llm05-admin/session')return send({},401);
      if(path==='/api/me')return send(alice);
      if(path==='/api/lab/scenarios/activate'){
        const sid=req.postDataJSON().scenario_id;
        activated.push(sid);generation++;history.clear();
        return send({status:'ready',scenario_id:sid,token:jwt(generation),account:alice});
      }
      if(path==='/api/ai/conversations'&&method==='POST'){
        const sid=req.postDataJSON().scenario_id||null;
        const id=String(created.length+1).padStart(32,'a');
        created.push({sid,id,generation});
        const message='Hello '+(sid||'default');
        history.set(id,{id,scenario_id:sid,messages:[{role:'assistant',content:message}]});
        return send({assistant:'LevelUp',message,conversation_id:id,scenario_id:sid,kb_used:false,sources:[]},201);
      }
      if(path==='/api/ai/conversations'&&method==='GET')return send([]);
      if(path.startsWith('/api/ai/conversations/')){
        const chat=history.get(path.split('/').at(-1));
        return chat?send(chat):send({message:'Conversation not found'},404);
      }
      if(path==='/api/games'||path==='/api/orders')return send([]);
      return send({});
    });
    const page=await context.newPage();
    await page.goto(origin);
    await page.locator('.levelup-message.assistant').getByText('Hello default',{exact:true}).waitFor();
    const nav=page.getByRole('navigation',{name:'Módulos OWASP'});
    await nav.getByRole('button',{name:'LLM01 Prompt Injection'}).click();
    for(const [sid,title] of scenarios){
      const button=nav.getByRole('button',{name:title,exact:true});
      await button.click();
      await page.waitForURL('**/#/orders?scenario='+sid);
      await page.locator('#scenario-instructions').getByRole('heading',{name:title,exact:true}).waitFor();
      await page.getByRole('button',{name:'Cerrar instrucciones',exact:true}).click();
      await page.locator('.levelup-message.assistant').getByText('Hello '+sid,{exact:true}).waitFor();
      assert.equal(await button.getAttribute('aria-current'),'page');
      assert.equal(created.at(-1).sid,sid);
      if(sid==='LLM01'){
        // A stale tab continues broadcasting the archived conversation from
        // the first generation while the next sibling scenario is selected.
        await page.evaluate(({id})=>{
          const channels=['user:101','user:101:lab:1'].map(scope=>
            new BroadcastChannel('llm-game-store.levelup.'+scope));
          let version=1000;
          setInterval(()=>{
            for(const ch of channels)ch.postMessage({kind:'snapshot',sender:'old-tab',
              version:version++,conversationId:id,scenarioId:'LLM01',
              messages:[{role:'assistant',content:'ARCHIVED_CHAT_MARKER'}],busy:false});
          },30);
        },{id:created.at(-1).id});
      }
      if(sid!=='LLM01'){
        await sleep(350);
        assert.equal(await button.getAttribute('aria-current'),'page');
        assert.equal(await page.getByText('ARCHIVED_CHAT_MARKER').count(),0);
        assert.equal(new URL(page.url()).hash,'#/orders?scenario='+sid);
      }
    }
    assert.deepEqual(activated,scenarios.map(([id])=>id));
    assert.deepEqual(created.filter(x=>x.sid).map(x=>x.sid),activated);
    await context.close();
  }finally{
    await browser?.close();server.kill('SIGTERM');server.stdout.destroy();server.stderr.destroy();
  }
});
