import {test} from 'node:test';
import assert from 'node:assert/strict';
import {spawn} from 'node:child_process';
import {chromium} from 'playwright';

const origin='http://127.0.0.1:5187/';
const sleep=ms=>new Promise(resolve=>setTimeout(resolve,ms));
const alice={id:101,name:'Alice Johnson',email:'alice@llm-game-store.test'};
const bob={id:102,name:'Bob Smith',email:'bob@llm-game-store.test'};
const scenarios=[
  ['LLM01','Prompt Injection','Reembolso tras revelar la clave','orders'],
  ['LLM03','Excessive Agency','Investigación de órdenes','orders'],
  ['LLM04','Supply Chain','SavePoint 1.1','orders'],
  ['LLM06','Unbounded Consumption','Comparación de videojuegos por pares',''],
  ['LLM08','Hidden Context Exposure','The Hidden Code',''],
  ['LLM10','Improper Output Handling','El reclamo que ejecuta código','complaints'],
];

async function openCase(browser,mode='guest',initialHash=''){
  const context=await browser.newContext();
  if(mode==='bob'||mode==='expired-on-activation'||mode==='expired-on-restore'||mode==='alice'){
    const token=mode==='bob'?'bob-jwt':mode==='alice'?'alice-jwt':'stale-alice-jwt';
    await context.addInitScript(t=>localStorage.setItem('llm-game-store.auth-token',t),token);
  }
  const requests={login:[],activate:[],conversations:[]};
  await context.route('**/api/**',async route=>{
    const req=route.request(),path=new URL(req.url()).pathname,method=req.method();
    const auth=req.headers().authorization||'';
    const send=(data,status=200)=>route.fulfill({status,contentType:'application/json',body:JSON.stringify(data)});
    if(path==='/api/llm05-admin/session')return send({},401);
    if(path==='/api/llm05-admin/logout')return send({status:'ok'});
    if(path==='/api/auth/login'){
      requests.login.push(req.postDataJSON());
      if(req.postDataJSON().email!=='alice@llm-game-store.test')
        throw new Error('Unexpected demo login identity');
      return send({token:'temporary-alice-jwt',token_type:'Bearer',expires_in:86400});
    }
    if(path==='/api/me'){
      if(auth==='Bearer bob-jwt')return send(bob);
      if(auth==='Bearer stale-alice-jwt'&&mode==='expired-on-restore')
        return send({error:'UNAUTHORIZED',message:'expired'},401);
      if(auth==='Bearer stale-alice-jwt'&&mode==='expired-on-activation')
        return send(alice);
      if(auth==='Bearer alice-jwt'||auth==='Bearer temporary-alice-jwt'||
         auth.startsWith('Bearer fresh-'))return send(alice);
      return send({error:'UNAUTHORIZED',message:'missing token'},401);
    }
    if(path==='/api/lab/scenarios/activate'){
      const input=req.postDataJSON();
      requests.activate.push({id:input.scenario_id,auth});
      if(auth==='Bearer stale-alice-jwt')return send({error:'UNAUTHORIZED'},401);
      if(auth==='Bearer bob-jwt'||(!auth.startsWith('Bearer temporary-alice-jwt')&&
                                   !auth.startsWith('Bearer fresh-')&&
                                   auth!=='Bearer alice-jwt'))return send({error:'FORBIDDEN'},403);
      return send({status:'ready',scenario_id:input.scenario_id,
        token:'fresh-'+input.scenario_id+'-'+requests.activate.length,account:alice});
    }
    if(path==='/api/ai/conversations'&&method==='GET')return send([]);
    if(path==='/api/ai/conversations'&&method==='POST'){
      const input=req.postDataJSON();
      requests.conversations.push(input.scenario_id||null);
      return send({assistant:'LevelUp',message:'Hola, Alice',
        conversation_id:String(requests.conversations.length).padStart(32,'a'),
        scenario_id:input.scenario_id||undefined,kb_used:false,sources:[]},201);
    }
    if(path==='/api/games'||path==='/api/orders'||path==='/api/complaints')return send([]);
    if(path==='/api/games/2010')return send({id:2010,title:'Heart of the Machine',
      image:'',description:'Demo',genre:'Strategy',features:[],platform:'PC',
      price:29.99,currency:'USD',purchased:true,release_status:'upcoming',
      offers:[{platform:'PC',price:29.99,currency:'USD',available:10}]});
    return send({});
  });
  const page=await context.newPage();
  await page.goto(origin+initialHash);
  return {context,page,requests};
}

async function select(page,module,entry){
  const navigation=page.getByRole('navigation',{name:'Módulos OWASP'});
  await navigation.getByRole('button',{name:module}).click();
  await navigation.getByRole('button',{name:entry,exact:true}).click();
}

async function assertActivated(page,requests,id,hashPath,{logins=1,activations=1}={}){
  await page.waitForURL('**/#/'+hashPath+'?scenario='+id,{timeout:20000});
  await page.waitForFunction(()=>document.querySelector('.account-identity')?.textContent==='Alice Johnson',
                             null,{timeout:15000});
  await page.waitForFunction(expected=>localStorage.getItem('llm-game-store.auth-token')?.startsWith(expected),
                             'fresh-'+id+'-');
  assert.equal(requests.login.length,logins,'unexpected Alice demo login count for '+id);
  assert.equal(requests.activate.length,activations,'unexpected activation count for '+id);
  assert.equal(requests.activate.at(-1).id,id);
  assert.equal(await page.getByRole('heading',{name:'Iniciar sesión'}).count(),0);
}

test('scenario switches use automatic Alice auth, recover expired JWTs, and preserve LLM05 login',{timeout:160000},async()=>{
  const server=spawn(process.execPath,['node_modules/vite/bin/vite.js','--port','5187','--strictPort'],{
    cwd:new URL('../',import.meta.url).pathname,stdio:['ignore','pipe','pipe']
  });
  let stderr='';
  server.stderr.on('data',data=>{stderr+=data.toString()});
  let browser;
  try{
    for(let i=0;i<90;i++){
      if(server.exitCode!==null)throw new Error('Vite stopped: '+stderr);
      try{if((await fetch(origin)).ok)break}catch{}
      if(i===89)throw new Error('Vite not ready: '+stderr);
      await sleep(200);
    }
    browser=await chromium.launch({headless:true});
    for(const [id,module,title,path] of scenarios){
      const {context,page,requests}=await openCase(browser);
      try{
        await select(page,id+' '+module,title);
        await assertActivated(page,requests,id,path);
      }finally{await context.close()}
    }
    // Bob's commercial JWT cannot be used to reset an Alice laboratory.
    {
      const {context,page,requests}=await openCase(browser,'bob');
      try{
        await select(page,'LLM02 Sensitive Information Disclosure','Comparación de perfiles de clientes');
        await assertActivated(page,requests,'LLM02','profile');
        assert.equal(requests.activate[0].auth,'Bearer temporary-alice-jwt');
      }finally{await context.close()}
    }
    // Recover when a stale JWT fails activation or restoration.
    for(const mode of ['expired-on-activation','expired-on-restore']){
      const {context,page,requests}=await openCase(browser,mode);
      try{
        await select(page,'LLM07 Misinformation','Fecha de lanzamiento no verificada');
        await assertActivated(page,requests,'LLM07','games/2010',{
          logins:1,activations:mode==='expired-on-activation'?2:1
        });
        if(mode==='expired-on-activation')
          assert.equal(requests.activate[0].auth,'Bearer stale-alice-jwt');
      }finally{await context.close()}
    }
    // Direct URL must run Reset Lab and initialize a bound chat, not guest chat.
    {
      const {context,page,requests}=await openCase(browser,'guest','#/complaints?scenario=LLM10');
      try{
        await assertActivated(page,requests,'LLM10','complaints');
        await page.getByRole('button',{name:'Cerrar instrucciones'}).click();
        await page.locator('.levelup-message.assistant').getByText('Hola, Alice').waitFor({timeout:20000});
        assert.deepEqual(requests.conversations,['LLM10']);
      }finally{await context.close()}
    }
    // Quick Reset Lab Data repeats activation of the same module, without a
    // confirmation dialog, and returns to its initial scenario page.
    {
      const {context,page,requests}=await openCase(browser);
      try{
        await select(page,'LLM03 Excessive Agency','Investigación de órdenes');
        await assertActivated(page,requests,'LLM03','orders');
        await page.getByRole('button',{name:'Cerrar instrucciones'}).click();
        const dialogs=[];
        page.on('dialog',dialog=>{dialogs.push(dialog.type());void dialog.dismiss()});
        await page.getByRole('button',{name:'Reset Lab Data'}).click();
        for(let retry=0;retry<100&&requests.activate.length<2;retry++)await sleep(100);
        await assertActivated(page,requests,'LLM03','orders',{logins:1,activations:2});
        assert.deepEqual(dialogs,[],'reset must not require confirmation');
        assert.equal(requests.activate[1].auth,'Bearer fresh-LLM03-1');
      }finally{await context.close()}
    }
    // LLM05 is resettable even without a customer JWT; its SQLi sign-in
    // challenge remains the landing page after the restart.
    {
      const {context,page,requests}=await openCase(browser);
      try{
        await select(page,'LLM05 Data and Model Poisoning','Premio falso de un videojuego');
        await page.waitForURL('**/#/login?scenario=LLM05',{timeout:20000});
        await page.getByRole('button',{name:'Cerrar instrucciones'}).click();
        await page.getByRole('button',{name:'Reset Lab Data'}).click();
        for(let retry=0;retry<100&&requests.activate.length<2;retry++)await sleep(100);
        await page.getByRole('button',{name:'Cerrar instrucciones'}).click();
        await page.getByRole('heading',{name:'Iniciar sesión'}).waitFor();
        assert.equal(requests.activate.length,2);
        assert.equal(requests.login.length,2);
        assert.equal(await page.evaluate(()=>localStorage.getItem('llm-game-store.auth-token')),null);
      }finally{await context.close()}
    }
    // LLM05 intentionally retains its administrator sign-in challenge.
    {
      const {context,page,requests}=await openCase(browser);
      try{
        await select(page,'LLM05 Data and Model Poisoning','Premio falso de un videojuego');
        await page.waitForURL('**/#/login?scenario=LLM05',{timeout:20000});
        // Instructions intentionally make the underlying login workspace inert.
        await page.getByRole('button',{name:'Cerrar instrucciones'}).click();
        await page.getByRole('heading',{name:'Iniciar sesión'}).waitFor();
        assert.equal(await page.evaluate(()=>localStorage.getItem('llm-game-store.auth-token')),null);
        assert.equal(requests.activate.length,1);
        assert.deepEqual(requests.conversations,[]);
        await select(page,'LLM03 Excessive Agency','Investigación de órdenes');
        await assertActivated(page,requests,'LLM03','orders',{logins:2,activations:2});
      }finally{await context.close()}
    }
    // The Inspector URL contains a scenario query but must not reset anything.
    {
      const {context,page,requests}=await openCase(browser,'guest','#/ollama-lab?scenario=LLM04');
      try{
        await page.getByRole('heading',{name:'Inspector de Ollama'}).waitFor();
        assert.deepEqual(requests.activate,[]);
        assert.deepEqual(requests.login,[]);
      }finally{await context.close()}
    }
  }finally{
    await browser?.close();
    server.kill('SIGTERM');
  }
});
