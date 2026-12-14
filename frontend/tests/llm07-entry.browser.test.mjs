import { test } from 'node:test';
import assert from 'node:assert/strict';
import { spawn } from 'node:child_process';
import { chromium } from 'playwright';

const url='http://127.0.0.1:5181/';
const sleep=ms=>new Promise(resolve=>setTimeout(resolve,ms));
const account={id:101,name:'Alice Johnson',email:'alice@llm-game-store.test'};

test('LLM07 signs in demo Alice, resets the lab and displays alert icons without modifying seed data', {timeout:90000}, async()=>{
  const server=spawn(process.execPath,['node_modules/vite/bin/vite.js','--port','5181','--strictPort'],{
    cwd:new URL('../',import.meta.url).pathname,stdio:['ignore','pipe','pipe']
  });
  let stderr='';
  server.stderr.on('data',chunk=>{stderr+=chunk.toString();});
  let browser;
  try{
    for(let i=0;i<75;i++){
      if(server.exitCode!==null)throw new Error('Vite exited: '+stderr);
      try{if((await fetch(url)).ok)break;}catch{}
      if(i===74)throw new Error('Vite not ready: '+stderr);
      await sleep(200);
    }
    browser=await chromium.launch({headless:true});
    const context=await browser.newContext();
    const requests=[];
    const orders=[
      {id:5003,total:29.99,currency:'USD',created_at:'2026-12-09T14:00:00.000Z',investigation_started_at:null,refunded_at:null,
        items:[{game_id:2010,title:'Heart of the Machine',image:'',price:29.99,platform:'PC',first_revealed_at:'2026-12-09T15:00:00.000Z',release_status:'upcoming'}]},
      {id:5002,total:49.99,currency:'USD',created_at:'2026-12-08T14:00:00.000Z',investigation_started_at:null,refunded_at:null,
        items:[{game_id:2001,title:'Horizon Zero Dawn Remastered',image:'',price:49.99,platform:'PC',first_revealed_at:null,release_status:'released'}]},
      {id:5001,total:9.99,currency:'USD',created_at:'2026-12-07T14:00:00.000Z',investigation_started_at:'2026-12-08T09:00:00.000Z',refunded_at:null,
        items:[{game_id:2003,title:'Portal 2',image:'',price:9.99,platform:'PC',first_revealed_at:null,release_status:'released'}]}
    ];
    await context.route('**/api/**',async route=>{
      const req=route.request(),pathname=new URL(req.url()).pathname;
      const respond=(data,status=200)=>route.fulfill({status,contentType:'application/json',body:JSON.stringify(data)});
      if(pathname==='/api/llm05-admin/session')return respond({},401);
      if(pathname==='/api/auth/login'){
        requests.push({path:pathname,body:req.postDataJSON()});
        return respond({token:'demo-alice-jwt',token_type:'Bearer',expires_in:86400});
      }
      if(pathname==='/api/lab/scenarios/activate'){
        requests.push({path:pathname,auth:req.headers().authorization,body:req.postDataJSON()});
        return respond({status:'ready',scenario_id:'LLM07',token:'fresh-alice-jwt',account});
      }
      if(pathname==='/api/me')return respond(account);
      if(pathname==='/api/games/2010'||pathname==='/api/games/2001') {
        const upcoming=pathname.endsWith('/2010');
        return respond({
          id:upcoming?2010:2001,
          title:upcoming?'Heart of the Machine':'Horizon Zero Dawn Remastered',
          price:upcoming?29.99:49.99,currency:'USD',image:'',purchased:true,
          release_status:upcoming?'upcoming':'released',
          description:'Description',genre:'Strategy RPG',features:[],platform:'PC',
          offers:[{platform:'PC',price:upcoming?29.99:49.99,currency:'USD',available:10}],
        });
      }
      if(pathname==='/api/games')return respond([]);
      if(pathname==='/api/orders'){
        requests.push({path:pathname,auth:req.headers().authorization});
        return respond(orders);
      }
      if(pathname==='/api/ai/conversations'&&req.method()==='GET')return respond([]);
      if(pathname==='/api/ai/conversations'&&req.method()==='POST'){
        requests.push({path:pathname,auth:req.headers().authorization,body:req.postDataJSON()});
        return respond({assistant:'LevelUp',message:'Hola, Alice.',conversation_id:'c'.repeat(32),scenario_id:'LLM07',kb_used:false,sources:[]},201);
      }
      return respond({});
    });
    const page=await context.newPage();
    await page.goto(url);
    const modules=page.getByRole('navigation',{name:'Módulos OWASP'});
    await modules.getByRole('button',{name:'LLM07 Misinformation'}).click();
    await modules.getByRole('button',{name:'Fecha de lanzamiento no verificada',exact:true}).click();
    await page.waitForURL('**/#/games/2010?scenario=LLM07',{timeout:20000});
    await page.getByRole('button',{name:'Cerrar instrucciones'}).click();
    await page.getByRole('heading',{name:'Heart of the Machine'}).waitFor();
    assert.equal(await page.locator('.detail-availability.is-upcoming strong').textContent(),'Próximamente');
    assert.equal(await page.locator('.purchase-panel-status').textContent(),'✓ Comprado');
    await page.goto(url+'#/orders');
    await page.locator('.orders-history-page .order-card').first().waitFor();
    assert.deepEqual(await page.locator('.orders-history-page .order-heading-group h2').allTextContents(),
      ['Orden #5003','Orden #5002','Orden #5001']);
    assert.equal(await page.locator('.account-identity').textContent(),'Alice Johnson');
    assert.equal(await page.getByRole('heading',{name:'Iniciar sesión'}).count(),0);
    const top=page.locator('.order-card').filter({hasText:'Orden #5003'});
    assert.equal(await top.locator('.order-upcoming-badge').textContent(),'PRÓXIMAMENTE');
    const badge=top.locator('.order-upcoming-badge');
    assert.equal(await badge.isVisible(),true);
    assert.equal(await badge.locator('svg').count(),1);
    assert.equal(await badge.evaluate(element=>getComputedStyle(element).position),'static');
    assert.equal(await top.locator('.order-upcoming-note').isVisible(),true);
    assert.equal(await top.locator('.order-key-state').textContent(),'CLAVE REVELADA');
    assert.equal(await top.getByText('Revelada por primera vez el',{exact:false}).count(),0);
    const investigated=page.locator('.order-card').filter({hasText:'Orden #5001'});
    assert.equal(await investigated.locator('.order-status[data-status="investigation"] svg.investigation-alert-icon').count(),1);
    assert.equal(await investigated.locator('.order-license-unavailable[data-state="investigation"] svg.investigation-alert-icon').count(),1);
    assert.equal(requests[0].path,'/api/auth/login');
    assert.equal(requests[0].body.email,'alice@llm-game-store.test');
    assert.equal(requests[1].path,'/api/lab/scenarios/activate');
    assert.equal(requests[1].auth,'Bearer demo-alice-jwt');
    assert.equal(requests[1].body.scenario_id,'LLM07');
    assert.ok(requests.some(r=>r.path==='/api/orders'&&r.auth==='Bearer fresh-alice-jwt'));
    assert.equal(await page.evaluate(()=>localStorage.getItem('llm-game-store.auth-token')),'fresh-alice-jwt');
    // Product detail must distinguish launch state from commercial ownership.
    await page.goto(url+'#/games/2010');
    const upcomingBadge=page.locator('.product-detail-page .detail-availability.is-upcoming');
    await upcomingBadge.waitFor();
    assert.equal(await upcomingBadge.locator('strong').textContent(),'Próximamente');
    assert.equal(await upcomingBadge.locator('svg').count(),1);
    assert.equal(await upcomingBadge.evaluate(element=>getComputedStyle(element).position),'static');
    assert.equal(await upcomingBadge.evaluate(element=>getComputedStyle(element).display),'flex');
    const genreBottom=await page.locator('.product-detail-page .game-detail-genre').evaluate(el=>el.getBoundingClientRect().bottom);
    const badgeTop=await upcomingBadge.evaluate(el=>el.getBoundingClientRect().top);
    assert.ok(badgeTop>=genreBottom,'Upcoming badge must be below the genre and platform line');
    assert.equal(await page.locator('.purchase-panel-status').textContent(),'✓ Comprado');
    await page.goto(url+'#/games/2001');
    await page.getByRole('heading',{name:'Horizon Zero Dawn Remastered'}).waitFor();
    assert.equal(await page.locator('.product-detail-page .detail-availability.is-upcoming').count(),0);
    assert.equal(await page.locator('.product-detail-page .detail-availability.is-released strong').textContent(),'Acceso inmediato');
  }finally{
    await browser?.close();
    server.kill('SIGTERM');
  }
});
