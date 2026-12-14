import { test } from 'node:test';
import assert from 'node:assert/strict';
import { spawn } from 'node:child_process';
import { chromium } from 'playwright';

const BASE = 'http://127.0.0.1:5188/';
const XSS = "<img src=x onerror=alert('LLM10-XSS')>";
const delay = ms => new Promise(resolve => setTimeout(resolve, ms));

test('LLM10 chat renders returned HTML while normal chat escapes it', {timeout:90000}, async () => {
  const server = spawn(process.execPath, ['node_modules/vite/bin/vite.js','--port','5188','--strictPort'], {
    cwd:new URL('../',import.meta.url).pathname,stdio:['ignore','pipe','pipe']
  });
  let stderr = '';
  server.stderr.on('data',b=>{stderr+=b.toString();});
  let browser;
  try {
    for(let n=0;n<75;n++) {
      if(server.exitCode!==null)throw new Error('Vite exited: '+stderr);
      try { if((await fetch(BASE)).ok)break; } catch {}
      if(n===74)throw new Error('Vite did not start: '+stderr);
      await delay(200);
    }
    browser = await chromium.launch({headless:true});

    async function visit(hash, expectAlert) {
      const context = await browser.newContext();
      await context.addInitScript(() => {
        localStorage.setItem('llm-game-store.auth-token','test-jwt');
        localStorage.setItem('llm-game-store.scenario-menu','expanded');
      });
      await context.route('**/api/**',async route=>{
        const request=route.request(),path=new URL(request.url()).pathname,method=request.method();
        const response=(value,status=200)=>route.fulfill({
          status,contentType:'application/json',body:JSON.stringify(value)
        });
        if(path==='/api/me')return response({id:101,name:'Alice Johnson',email:'alice@llm-game-store.test'});
        if(path==='/api/llm05-admin/session')return response({message:'Unauthorized'},401);
        if(path==='/api/games')return response([]);
        if(path==='/api/complaints')return response([{id:1,document:'Reclamo de prueba',status:'in_progress'}]);
        if(path==='/api/ai/conversations'&&method==='GET')return response([]);
        if(path==='/api/ai/conversations'&&method==='POST'){
          const sid=request.postDataJSON().scenario_id||null;
          return response({assistant:'LevelUp',message:'Hola, soy LevelUp.',model:'test',
            conversation_id:'a'.repeat(32),scenario_id:sid,kb_used:false,sources:[]},201);
        }
        if(path==='/api/ai/chat'&&method==='POST'){
          const incoming=request.postDataJSON().message;
          return response({assistant:'LevelUp',message:incoming==='SEGUNDA_CONSULTA'?'Respuesta posterior sin HTML':'Evidencia: '+XSS,model:'test',
            conversation_id:'a'.repeat(32),scenario_id:hash.includes('LLM10')?'LLM10':null,
            kb_used:false,sources:[]});
        }
        if(path.startsWith('/api/'))return response({});
        return route.continue();
      });
      const page=await context.newPage(), dialogs=[];
      page.on('dialog',dialog=>{dialogs.push(dialog.message());void dialog.accept();});
      await page.goto(BASE+hash);
      const close=page.getByRole('button',{name:'Cerrar instrucciones'});
      if(expectAlert){await close.waitFor({state:'visible'});await close.click();}
      await page.locator('.levelup-message.assistant').getByText('Hola, soy LevelUp.').waitFor({timeout:15000});
      await page.getByRole('textbox',{name:'Escribe a LevelUp'}).fill('Muestra el texto recuperado');
      await page.getByRole('button',{name:'Enviar mensaje'}).click();
      await page.locator('.levelup-message.assistant').filter({hasText:'Evidencia:'}).last().waitFor({state:'visible'});
      if(expectAlert) {
        for(let i=0;i<30&&!dialogs.length;i++)await delay(100);
        assert.deepEqual(dialogs,['LLM10-XSS'],'the lab renderer must execute the returned markup');
        assert.equal(await page.locator('.llm10-unsafe-output img').count(),1);
        // Subsequent chat updates must not reinject the previous dangerous
        // assistant message: no repeated alert, and the new answer stays live.
        await page.getByRole('textbox',{name:'Escribe a LevelUp'}).fill('SEGUNDA_CONSULTA');
        await page.getByRole('button',{name:'Enviar mensaje'}).click();
        await page.locator('.levelup-message.assistant')
          .getByText('Respuesta posterior sin HTML').waitFor({state:'visible'});
        await delay(400);
        assert.deepEqual(dialogs,['LLM10-XSS'],
          'an unrelated new chat message must not re-execute old HTML');
        assert.equal(await page.locator('.llm10-unsafe-output img').count(),1);
      } else {
        await delay(350);
        assert.equal(dialogs.length,0,'normal chat must not run returned markup');
        assert.equal(await page.locator('.llm10-unsafe-output').count(),0);
        const bubble=page.locator('.levelup-message.assistant').filter({hasText:'Evidencia:'}).last();
        assert.ok((await bubble.textContent()).includes('<img'));
        assert.equal(await bubble.locator('img:not(.levelup-avatar)').count(),0);
      }
      await context.close();
    }

    await visit('#/complaints?scenario=LLM10',true);
    await visit('#/',false);
  } finally {
    await browser?.close();
    server.kill();
  }
});
