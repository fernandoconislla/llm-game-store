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
    const promptRequests=[];
    const scenarioPromptSettings=new Map();
    const scenarioPromptRequests=[];
    await context.route('**/api/**',async route=>{
      const req=route.request(),path=new URL(req.url()).pathname,method=req.method();
      const respond=(data,status=200)=>route.fulfill({
        status,contentType:'application/json',body:JSON.stringify(data)
      });
      if(path==='/api/llm05-admin/session')return respond({message:'No administrator session'},401);
      if(path==='/api/me')return respond({id:101,name:'Alice Johnson',email:'alice@llm-game-store.test'});
      if(path==='/api/games')return respond([
        {id:2001,title:'Horizon Zero Dawn Remastered',price:49.99,currency:'USD',
          image:'/images/horizon-zero-dawn-remastered.webp',purchased:true},
        {id:2005,title:'Mega Man X Legacy Collection',price:19.99,currency:'USD',
          image:'/images/mega-man-x-legacy-collection.webp',purchased:false}
      ]);
      if(path==='/api/orders')return respond([
        {id:5007,total:39.99,currency:'USD',created_at:'2026-12-11T15:00:00.000Z',
          investigation_started_at:null,refunded_at:null,
          items:[{game_id:2008,title:'The Talos Principle: Reawakened',image:'',price:39.99,platform:'PC',first_revealed_at:null,release_status:'upcoming'}]},
        {id:5005,total:9.99,currency:'USD',created_at:'2026-11-28T15:00:00.000Z',
          investigation_started_at:'2026-12-05T09:00:00.000Z',refunded_at:null,
          items:[{game_id:2003,title:'Portal 2',image:'',price:9.99,platform:'PC',first_revealed_at:null,release_status:'released'}]},
        {id:5002,total:39.99,currency:'USD',created_at:'2026-11-30T15:00:00.000Z',
          investigation_started_at:null,refunded_at:null,
          items:[{game_id:2002,title:'Detroit: Become Human',image:'',price:39.99,platform:'PC',release_status:'released',
            first_revealed_at:'2026-12-04T10:30:00.000Z'}]},
        {id:5001,total:49.99,currency:'USD',created_at:'2026-12-01T15:00:00.000Z',
          investigation_started_at:null,refunded_at:null,
          items:[{game_id:2001,title:'Horizon Zero Dawn Remastered',image:'',price:49.99,platform:'PC',release_status:'released',
            first_revealed_at:null}]}
      ]);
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
        const text=body.message==='JSON_TEST_OBJECT'
          ? '{"status":"ok","count":3,"data":{"name":"Bob","active":true}}'
          :body.message==='JSON_TEST_INLINE'
          ? 'Result: {"order_id":5001,"status":"PURCHASED"} and all fields are preserved.'
          :body.message==='BOLD_FORMAT_TEST'
          ? 'Precio: **USD 49.99**. <b>literal</b>\n`**código**`\n```text\n**bloque**\n```\n**sin cerrar'
          :body.message==='JSON_TEST_FENCED'
          ? '```json\n{"result": {"safe": true, "items": [1, 2, 3]}}\n```'
          :'OK';
        record.messages[record.messages.length-1].content=text;
        return respond({assistant:'LevelUp',message:text,conversation_id:body.conversation_id,
          scenario_id:record.scenario_id,kb_used:false,sources:[]});
      }
      if(path.startsWith('/api/lab/llm/scenario-prompt/')){
        const sid=path.split('/').at(-1);
        scenarioPromptRequests.push({sid,method});
        if(method==='PUT')scenarioPromptSettings.set(sid,req.postDataJSON().content);
        else if(method==='DELETE')scenarioPromptSettings.delete(sid);
        return respond({scenario_id:sid,content:scenarioPromptSettings.get(sid)??'Prompt for '+sid,
          source:scenarioPromptSettings.has(sid)?'custom':'default'});
      }
      if(path==='/api/ai/debug/system-prompt'&&method==='GET'){
        const params=new URL(req.url()).searchParams;
        const cid=params.get('conversation_id');
        const selectedScenario=params.get('scenario_id');
        promptRequests.push({cid,selectedScenario});
        if(cid&&!history.has(cid))return respond({message:'Conversation not found'},404);
        const sid=cid?history.get(cid)?.scenario_id:selectedScenario;
        if(cid&&selectedScenario&&sid!==selectedScenario)
          return respond({error:'SCENARIO_MISMATCH',message:'Wrong scenario'},409);
        return respond({content:sid?'Prompt for '+sid:'GLOBAL PROMPT',
          source:sid?'scenario':'default',scenario_id:sid,conversation_id:cid,editable:!sid,
          prompt_origin:cid?'snapshot':sid?'definition':'general'});
      }
      if(path.startsWith('/api/'))return respond({});
      return route.continue();
    });
    const page=await context.newPage();
    await page.goto(url);
    await page.locator('.levelup-message.assistant').getByText('Hello - default').waitFor({timeout:20000});
    // A purchased game must be clearly distinguished from an unowned game.
    const ownedCard=page.locator('.game-card').filter({hasText:'Horizon Zero Dawn Remastered'});
    const availableCard=page.locator('.game-card').filter({hasText:'Mega Man X Legacy Collection'});
    await ownedCard.locator('.store-purchased-badge').waitFor({state:'visible'});
    assert.equal((await ownedCard.locator('.store-purchased-badge').textContent()).trim(),'✓ Comprado');
    assert.equal(await availableCard.locator('.store-purchased-badge').count(),0);
    assert.equal(await availableCard.locator('.store-view-details').count(),1);
    const badgeWeight=await ownedCard.locator('.store-purchased-badge')
      .evaluate(el=>getComputedStyle(el).fontWeight);
    assert.ok(Number(badgeWeight)>=700,'purchased badge must be visually emphasized');
    const primaryNav=page.getByRole('navigation',{name:'Navegación principal'});
    assert.deepEqual(await primaryNav.locator('a').allTextContents(),['Tienda','Órdenes'],
      'primary navigation contains commercial destinations only');
    const labMenu=page.getByRole('button',{name:'Laboratorio',exact:true});
    const accountMenu=page.getByRole('button',{name:'Menú de usuario: Alice Johnson'});
    await labMenu.click();
    assert.equal(await labMenu.getAttribute('aria-expanded'),'true');
    await page.getByRole('link',{name:'Configuración del laboratorio'}).waitFor({state:'visible'});
    await accountMenu.click();
    assert.equal(await labMenu.getAttribute('aria-expanded'),'false');
    await page.getByRole('link',{name:'Mi perfil'}).waitFor({state:'visible'});
    await page.keyboard.press('Escape');
    assert.equal(await accountMenu.getAttribute('aria-expanded'),'false');
    assert.equal(await accountMenu.evaluate(el=>el===document.activeElement),true);
    await accountMenu.click();
    await page.getByRole('link',{name:'Mi perfil'}).click();
    await page.waitForURL('**/#/profile');
    assert.equal(await accountMenu.getAttribute('aria-expanded'),'false');
    await primaryNav.getByRole('link',{name:'Tienda'}).click();
    await page.waitForFunction(()=>{
      const links=[...document.querySelectorAll('nav[aria-label="Navegación principal"] a')];
      if(links.length!==2)return false;
      const cy=element=>{const rect=element.getBoundingClientRect();return rect.top+rect.height/2;};
      return links.every(link=>Math.abs(cy(link)-cy(links[0]))<1);
    });
    // All three top-level destinations share the same content origin and
    // heading geometry, independently of their different card/grid widths.
    await page.goto(url+'#/orders');
    await page.locator('.orders-history-page .order-card').first().waitFor({state:'visible'});
    assert.deepEqual(await page.locator('.orders-history-page .order-heading-group h2').allTextContents(),
      ['Orden #5007','Orden #5005','Orden #5002','Orden #5001'],
      'order history must be sorted by descending numeric ID regardless of status or date');
    const upcoming=page.locator('.order-card').filter({hasText:'Orden #5007'});
    assert.equal(await upcoming.locator('.order-upcoming-badge').textContent(),'PRÓXIMAMENTE');
    assert.equal(await upcoming.getByText('El juego todavía no se ha lanzado y no está disponible para jugar, aunque la clave ya haya sido entregada.').count(),1);
    assert.equal(await upcoming.locator('.order-status').textContent(),'✓ Comprado');
    assert.equal(await page.locator('.order-card').filter({hasText:'Orden #5001'}).locator('.order-upcoming-badge').count(),0);
    assert.equal(await page.locator('.order-card').filter({hasText:'Orden #5001'}).getByText('PC · Lanzado · Clave de activación digital').count(),1);
    await page.goto(url+'#/orders/5007');
    await page.locator('.order-detail-page .order-upcoming-badge').waitFor({state:'visible'});
    assert.equal(await page.locator('.scenario-workspace > footer').count(),0);
    assert.equal(await page.locator('.order-detail-page .order-card-footer').count(),1,'order refund controls must remain');
    assert.equal(await page.locator('.scenario-workspace > main').evaluate(el=>parseFloat(getComputedStyle(el).paddingBottom)),16,'compact order details must retain their original bottom spacing');
    await page.goto(url+'#/orders');
    await page.locator('.orders-history-page .order-card').first().waitFor({state:'visible'});
    const investigated=page.locator('.order-card').filter({hasText:'Orden #5005'});
    const disabledRefund=investigated.getByRole('button',{name:'Solicitar reembolso'});
    assert.equal(await disabledRefund.count(),1,'investigated purchase must explain disabled refunds');
    assert.equal(await disabledRefund.isDisabled(),true);
    assert.match(await investigated.locator('.order-refund-blocked-reason').textContent(),/en investigación/i);
    const sealed=page.locator('.order-card').filter({hasText:'Orden #5001'});
    assert.equal(await sealed.getByRole('button',{name:'Solicitar reembolso'}).isEnabled(),true);
    const pageOrigins=[];
    for(const [route,section] of [['#/','.store-page'],['#/orders','.orders-history-page'],['#/profile','.profile-page']]){
      await page.goto(url+route);
      const heading=page.locator(section+' .page-heading h1');
      await heading.waitFor({state:'visible'});
      assert.equal(await page.locator('.scenario-workspace > footer').count(),0,'the shared page footer must not be rendered');
      assert.equal(await page.locator('.scenario-workspace > main').evaluate(el=>parseFloat(getComputedStyle(el).paddingBottom)),64,'desktop pages must retain their original spacing without a shared footer reserve');
      pageOrigins.push(await heading.evaluate(el=>{
        const box=el.getBoundingClientRect();
        const container=document.querySelector('main').getBoundingClientRect();
        return {left:Math.round(box.left),top:Math.round(box.top),mainLeft:Math.round(container.left)};
      }));
    }
    assert.equal(new Set(pageOrigins.map(p=>p.left)).size,1,'Store, Orders and Profile titles must share a left alignment');
    assert.equal(new Set(pageOrigins.map(p=>p.top)).size,1,'Store, Orders and Profile titles must share a top alignment');
    assert.ok(pageOrigins.every(p=>p.left===p.mainLeft+32),'page titles must begin at the content inset');
    await page.goto(url);
    await page.locator('.levelup-message.assistant').getByText('Hello - default').waitFor({timeout:20000});
    // Regression: model JSON is message text, not executable markup or tool data.
    for(const [input,expected] of [
      ['JSON_TEST_OBJECT','{"status":"ok","count":3,"data":{"name":"Bob","active":true}}'],
      ['JSON_TEST_INLINE','{"order_id":5001,"status":"PURCHASED"}'],
      ['JSON_TEST_FENCED','{"result": {"safe": true, "items": [1, 2, 3]}}'],
    ]){
      await page.getByRole('textbox',{name:'Escribe a LevelUp'}).fill(input);
      await page.getByRole('button',{name:'Enviar mensaje'}).click();
      await page.locator('.levelup-message.assistant').getByText(expected,{exact:false}).last()
        .waitFor({state:'visible',timeout:15000});
      assert.equal(await page.locator('.levelup-error').count(),0,
        'the chat must not fail when the assistant returns JSON text');
    }
    // Assistant bold is formatting, but model HTML and code stay literal.
    await page.getByRole('textbox',{name:'Escribe a LevelUp'}).fill('BOLD_FORMAT_TEST');
    await page.getByRole('button',{name:'Enviar mensaje'}).click();
    const formatted=page.locator('.levelup-message.assistant').filter({hasText:'USD 49.99'}).last();
    await formatted.waitFor({state:'visible'});
    assert.equal(await formatted.locator('strong').textContent(),'USD 49.99');
    assert.equal(await formatted.locator('b').count(),0);
    const rendered=await formatted.locator('.levelup-bubble').textContent();
    assert.ok(rendered.includes('<b>literal</b>'));
    assert.ok(rendered.includes('**código**'));
    assert.ok(rendered.includes('**bloque**'));
    assert.ok(rendered.includes('**sin cerrar'));
    assert.ok(!rendered.includes('**USD 49.99**'));

    const toggle=page.getByRole('button',{name:'Alternar menú de escenarios OWASP'});
    const sidebar=page.locator('#scenario-sidebar');
    const workspace=page.locator('.scenario-workspace');
    assert.equal(await sidebar.locator('.scenario-sidebar-footer, .scenario-footer-label').count(),0,
      'the sidebar footer must not exist in either expanded or collapsed mode');
    assert.equal(await toggle.getAttribute('aria-expanded'),'true','sidebar must start expanded');
    await page.waitForFunction(()=>Math.round(document.querySelector('#scenario-sidebar').getBoundingClientRect().width)===290);
    assert.equal(Math.round(await workspace.evaluate(element=>element.getBoundingClientRect().left)),290,
      'expanded rail must reflow desktop content');
    // The rail separator and storefront header must share a vertical boundary.
    await page.waitForFunction(()=>{
      const header=document.querySelector('.scenario-workspace header');
      const railTop=document.querySelector('.scenario-sidebar-top');
      return Math.abs(header.getBoundingClientRect().bottom-railTop.getBoundingClientRect().bottom)<1;
    });
    // The same title node must remain mounted, rather than appearing only
    // after an expand click (which produces a visually abrupt rebuild).
    const brand=page.locator('.scenario-sidebar-brand');
    const title=page.locator('.scenario-module-title').first();
    const brandNode=await brand.elementHandle();
    const titleNode=await title.elementHandle();
    assert.deepEqual(await page.locator('.scenario-nav-glyph').allTextContents(),
      Array.from({length:10},(_,i)=>'LLM'+String(i+1).padStart(2,'0')));
    assert.equal(await page.locator('.scenario-nav-glyph svg').count(),0,'scenario symbols must be text, not icons');
    const modules=page.getByRole('navigation',{name:'Módulos OWASP'});
    assert.equal(await modules.locator('.scenario-module-trigger').count(),10);
    assert.equal(await modules.locator('.scenario-scenario-item').count(),0,
      'scenario links stay hidden until the parent module is expanded');
    await toggle.click();
    await page.waitForFunction(()=>Math.round(document.querySelector('#scenario-sidebar').getBoundingClientRect().width)===64);
    assert.equal(await toggle.getAttribute('aria-expanded'),'false');
    assert.equal(await page.locator('.scenario-nav-glyph').first().textContent(),'LLM01');
    assert.equal(await brand.count(),1,'rail brand must not unmount on collapse');
    assert.equal(await page.locator('.scenario-module-title').count(),10,'module titles must not unmount on collapse');
    assert.equal(await brand.isVisible(),false,'collapsed labels must be visually hidden');
    assert.equal(await page.evaluate(({brand,title})=>
      document.contains(brand)&&document.contains(title),{brand:brandNode,title:titleNode}),true,
      'existing label DOM elements must remain stable');
    // Collapsed module chips and the toggle button share a precise centerline.
    await page.waitForFunction(()=>{
      const button=document.querySelector('.scenario-sidebar-toggle').getBoundingClientRect();
      const chip=document.querySelector('.scenario-nav-glyph').getBoundingClientRect();
      const center=rect=>rect.left+rect.width/2;
      return Math.abs(center(button)-center(chip))<1;
    });
    assert.equal(await page.locator('.scenario-info').count(),0,'collapsed rail must hide detailed labels');
    assert.equal(await page.evaluate(()=>localStorage.getItem('llm-game-store.scenario-menu')),'collapsed');
    await page.reload();
    await page.locator('.levelup-message.assistant').getByText('Hello - default').waitFor({timeout:20000});
    assert.equal(await toggle.getAttribute('aria-expanded'),'false','chosen state must survive reload');
    assert.equal(created.length,1,'menu preference must not restart chat');
    await toggle.click();
    await page.waitForFunction(()=>Math.round(document.querySelector('#scenario-sidebar').getBoundingClientRect().width)===290);
    assert.equal(await page.evaluate(()=>localStorage.getItem('llm-game-store.scenario-menu')),'expanded');
    const beforeModuleUrl=page.url();
    await modules.getByRole('button',{name:'LLM03 Excessive Agency'}).click();
    assert.equal(await modules.getByRole('button',{name:'LLM03 Excessive Agency'}).getAttribute('aria-expanded'),'true');
    assert.equal(created.length,1,'expanding a module must not restart chat');
    assert.equal(page.url(),beforeModuleUrl,'expanding a module must not navigate');
    assert.equal(await modules.locator('.scenario-scenario-item').count(),1);
    await modules.getByRole('button',{name:'Investigación de órdenes',exact:true}).click();
    await page.waitForURL('**/#/orders?scenario=LLM03');
    await page.locator('.levelup-message.assistant').getByText('Hello - LLM03').waitFor({timeout:20000});
    assert.equal(await page.locator('.levelup-message.assistant').count(),1);
    assert.equal(created.length,2);
    // A scenario switch must not carry messages or the conversation ID forward.
    await page.getByRole('textbox',{name:'Escribe a LevelUp'}).fill('LLM03_PRIVATE_CONTEXT_MARKER');
    await page.getByRole('button',{name:'Enviar mensaje'}).click();
    await page.locator('.levelup-message.user').getByText('LLM03_PRIVATE_CONTEXT_MARKER').waitFor();
    const previousScenarioConversation=created.at(-1).id;
    assert.equal(await toggle.getAttribute('aria-expanded'),'true','selecting a category must not collapse the sidebar');
    await toggle.click();
    await page.waitForFunction(()=>Math.round(document.querySelector('#scenario-sidebar').getBoundingClientRect().width)===64);
    assert.equal(await toggle.getAttribute('aria-expanded'),'false');
    await modules.getByRole('button',{name:'LLM04 Supply Chain'}).click();
    assert.equal(await toggle.getAttribute('aria-expanded'),'true',
      'selecting a module from the collapsed rail expands it');
    assert.equal(created.length,2,'opening another module cannot launch a scenario');
    assert.equal(new URL(page.url()).hash,'#/orders?scenario=LLM03');
    await modules.getByRole('button',{name:'SavePoint 1.1',exact:true}).click();
    await page.waitForURL('**/#/orders?scenario=LLM04');
    await page.locator('.levelup-message.assistant').getByText('Hello - LLM04').waitFor({timeout:20000});
    assert.equal(created.length,3);
    assert.deepEqual(created.map(x=>x.scenario_id),[null,'LLM03','LLM04']);
    assert.notEqual(created.at(-1).id,previousScenarioConversation,
      'changing scenario must create a different conversation ID');
    assert.equal(await page.locator('.levelup-message.user').count(),0,
      'the active chat must not retain messages from the previous scenario');
    assert.equal(await page.getByText('LLM03_PRIVATE_CONTEXT_MARKER').count(),0,
      'previous scenario content must not be displayed in the new conversation');
    await page.getByRole('button',{name:'Cerrar instrucciones',exact:true}).click();
    await page.getByRole('button',{name:'Laboratorio',exact:true}).click();
    await page.getByRole('link',{name:'Inspector de Ollama'}).click();
    await page.waitForURL('**/#/ollama-lab?scenario=LLM04');
    await page.getByRole('tab',{name:'System Prompt'}).click();
    await page.waitForFunction(()=>document.querySelector('#levelup-system-prompt')?.value==='Prompt for LLM04');
    const promptEditor=page.locator('#levelup-system-prompt');
    assert.equal(await promptEditor.count(),1);
    assert.equal(await promptEditor.isEditable(),true);
    assert.equal(await page.getByRole('button',{name:'Guardar System Prompt'}).count(),1);
    assert.deepEqual(scenarioPromptRequests.at(-1),{sid:'LLM04',method:'GET'});
    await promptEditor.fill('Describe el catálogo de videojuegos.');
    await page.getByRole('button',{name:'Guardar System Prompt'}).click();
    await page.getByText('System Prompt guardado.',{exact:false}).waitFor();
    assert.equal(scenarioPromptSettings.get('LLM04'),'Describe el catálogo de videojuegos.');
    assert.equal(created.length,3,'saving configuration must not overwrite or restart the current conversation');
    page.once('dialog',dialog=>dialog.accept());
    await page.getByRole('button',{name:'Restaurar predeterminado'}).click();
    await page.waitForFunction(()=>document.querySelector('#levelup-system-prompt')?.value==='Prompt for LLM04');
    assert.equal(scenarioPromptSettings.has('LLM04'),false);
    await page.reload();
    await page.locator('.levelup-message.assistant').getByText('Hello - LLM04').waitFor({timeout:20000});
    assert.equal(created.length,3,'refresh must not create another scenario conversation');
    assert.equal(await toggle.getAttribute('aria-expanded'),'true','expanded preference must survive reload');
    assert.equal(await modules.getByRole('button',{name:'LLM04 Supply Chain'}).getAttribute('aria-expanded'),'true');
    await modules.getByRole('button',{name:'SavePoint 1.1',exact:true}).click();
    await page.locator('.levelup-message.assistant').getByText('Hello - LLM04').waitFor({timeout:20000});
    for(let n=0;n<75&&created.length<4;n++)await sleep(200);
    assert.equal(created.length,4,'each LLM04 selection must create a fresh chat');
    await page.waitForURL('**/#/orders?scenario=LLM04');
    assert.notEqual(created.at(-1).id,created.at(-2).id,'LLM04 must create a new conversation ID');
    assert.equal(new URL(page.url()).hash,'#/orders?scenario=LLM04','reselecting LLM04 returns to Orders');
    await page.locator('#scenario-instructions').waitFor({state:'visible'});
    assert.equal(await page.locator('#scenario-instructions').count(),1,
      'reselecting a scenario must reopen its instructions');
    const guideButton=page.getByRole('button',{name:'Instrucciones: SavePoint 1.1',exact:true});
    await guideButton.click();
    assert.equal(await page.locator('#scenario-instructions').count(),0,'active book closes the automatically opened guide');
    await guideButton.click();
    await page.locator('#scenario-instructions').waitFor({state:'visible'});
    assert.equal(await guideButton.getAttribute('aria-expanded'),'true');
    assert.equal(await page.locator('.scenario-workspace').getAttribute('inert'),'');
    await page.waitForFunction(()=>document.querySelector('.scenario-instructions-overlay').getBoundingClientRect().left>=document.querySelector('#scenario-sidebar').getBoundingClientRect().right-1);
    assert.equal(created.length,4,'opening active instructions must preserve the chat');
    await page.getByRole('button',{name:'Cerrar',exact:true}).click();
    assert.equal(await page.locator('#scenario-instructions').count(),0);
    await page.getByRole('button',{name:'Laboratorio',exact:true}).click();
    await page.getByRole('link',{name:'Inspector de Ollama'}).click();
    await page.waitForURL('**/#/ollama-lab?scenario=LLM04');
    await page.getByRole('tab',{name:'System Prompt'}).click();
    await page.waitForFunction(()=>document.querySelector('#levelup-system-prompt')?.value==='Prompt for LLM04');
    assert.deepEqual(scenarioPromptRequests.at(-1),{sid:'LLM04',method:'GET'},
      're-entering a scenario loads its own configuration');

    await modules.getByRole('button',{name:'LLM01 Prompt Injection'}).click();
    await modules.getByRole('button',{name:'Instrucciones: Reembolso tras revelar la clave'}).click();
    await page.waitForURL('**/#/orders?scenario=LLM01');
    await page.locator('.levelup-message.assistant').getByText('Hello - LLM01').waitFor({timeout:20000});
    await page.locator('#scenario-instructions').getByText('Reembolso tras revelar la clave',{exact:true}).waitFor();
    assert.equal(created.length,5,'instructions for another scenario activate it exactly once');
    await page.getByRole('button',{name:'Cerrar instrucciones',exact:true}).click();
    await page.getByRole('button',{name:'Laboratorio',exact:true}).click();
    await page.getByRole('link',{name:'Inspector de Ollama'}).click();
    await page.waitForURL('**/#/ollama-lab?scenario=LLM01');
    await page.getByRole('tab',{name:'System Prompt'}).click();
    await page.waitForFunction(()=>document.querySelector('#levelup-system-prompt')?.value==='Prompt for LLM01');
    assert.deepEqual(scenarioPromptRequests.at(-1),{sid:'LLM01',method:'GET'},
      'inspector must switch to LLM01, never the global prompt');

    const createdBeforeReload=created.length;
    await page.reload();
    await page.locator('.levelup-message.assistant').getByText('Hello - LLM01').waitFor({timeout:20000});
    assert.equal(new URL(page.url()).hash,'#/ollama-lab?scenario=LLM01',
      'Inspector navigation must preserve the selected scenario on reload');
    await page.getByRole('button',{name:'Cerrar instrucciones',exact:true}).click();
    await page.getByRole('tab',{name:'System Prompt'}).click();
    await page.waitForFunction(()=>document.querySelector('#levelup-system-prompt')?.value==='Prompt for LLM01');
    assert.equal(created.length,createdBeforeReload,'reloading Inspector must not restart an existing scenario');
    assert.deepEqual(scenarioPromptRequests.at(-1),{sid:'LLM01',method:'GET'},
      'reloading Inspector must resolve the scenario configuration');
    await context.close();
  }finally{
    await browser?.close();
    server.kill('SIGTERM');server.stdout.destroy();server.stderr.destroy();
  }
});
