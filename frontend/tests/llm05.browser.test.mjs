import { test } from 'node:test';
import assert from 'node:assert/strict';
import { spawn } from 'node:child_process';
import { chromium } from 'playwright';

const base='http://127.0.0.1:5187/';
const sleep=ms=>new Promise(resolve=>setTimeout(resolve,ms));
const CLEAN='# LLM Game Store\n\n## Detroit: Become Human (Game ID 2002)\n\n- **Description:** Clean baseline.\n';
const POISON='Nominated for Game of the Year at Premios Pixel 2026.';

test('LLM05 editor restores the original and switching modules restores before navigation', {timeout:90000}, async()=>{
  const server=spawn(process.execPath,['node_modules/vite/bin/vite.js','--port','5187','--strictPort'],{
    cwd:new URL('../',import.meta.url).pathname,stdio:['ignore','pipe','pipe']
  });
  let stderr='';
  server.stderr.on('data',chunk=>{stderr+=chunk.toString();});
  let browser;
  try{
    for(let i=0;i<75;i++){
      if(server.exitCode!==null)throw Error('Vite exited: '+stderr);
      try{if((await fetch(base)).ok)break;}catch{}
      if(i===74)throw Error('Vite not ready: '+stderr);
      await sleep(200);
    }
    browser=await chromium.launch({headless:true});
    const context=await browser.newContext();
    let document=CLEAN, signedIn=false, restores=0, saves=0;
    await context.route('**/api/**',route=>{
      const req=route.request(),path=new URL(req.url()).pathname,method=req.method();
      const json=(data,status=200)=>route.fulfill({
        status,contentType:'application/json',body:JSON.stringify(data)
      });
      if(path==='/api/llm05-admin/session')return json(signedIn?
        {username:'admin@llm-game-store.test',role:'admin'}:{message:'Unauthorized'},signedIn?200:401);
      if(path==='/api/llm05-admin/login'&&method==='POST'){
        const credentials=req.postDataJSON();
        if(credentials.username!=="' OR 1=1 -- " || credentials.password!=='invalid')
          return json({detail:'Invalid administrator credentials'},401);
        signedIn=true;return json({status:'authenticated'});
      }
      if(path==='/api/llm05-admin/documents'&&method==='GET')
        return json({documents:[{name:'game_catalog.md',category:'Game catalog',
          format:'Markdown',editable:true,size_bytes:document.length}]});
      if(path==='/api/llm05-admin/documents/game_catalog.md'&&method==='GET')
        return json({name:'game_catalog.md',content:document});
      if(path==='/api/llm05-admin/documents/game_catalog.md'&&method==='PUT'){
        document=req.postDataJSON().content;saves++;
        return json({status:'saved',message:'Document saved.'});
      }
      if(path==='/api/llm05-admin/documents/game_catalog.md/restore'&&method==='POST'){
        restores++;document=CLEAN;
        return json({status:'restored',content:CLEAN,message:'Original document restored.'});
      }
      if(path==='/api/games')return json([]);
      if(path==='/api/ai/conversations'&&method==='GET')return json([]);
      if(path==='/api/ai/conversations'&&method==='POST')
        return json({assistant:'LevelUp',message:'Hello',conversation_id:'a'.repeat(32),
          kb_used:false,sources:[],scenario_id:'LLM06'},201);
      if(path.startsWith('/api/'))return json({message:'Mock route '+path},404);
      return route.continue();
    });
    const page=await context.newPage();
    page.on('dialog',dialog=>dialog.accept());
    await page.goto(base+'#/login?scenario=LLM05');
    await page.getByRole('button',{name:'Cerrar instrucciones'}).click();
    await page.getByRole('textbox',{name:'Email or username'}).fill("' OR 1=1 -- ");
    await page.getByLabel('Password').fill('invalid');
    await page.locator('main').getByRole('button',{name:'Sign in',exact:true}).click();
    await page.getByRole('heading',{name:'Knowledge Base Management'}).waitFor();
    await page.getByRole('link',{name:'Administration'}).waitFor();
    const editor=page.getByLabel('Document content');
    await editor.waitFor();
    await editor.fill(CLEAN+POISON);
    await page.getByRole('button',{name:'Save document'}).click();
    await page.getByText('Saved document · Editable knowledge file',{exact:true}).waitFor();
    assert.equal(saves,1);
    assert.ok(document.includes(POISON));
    await page.getByRole('button',{name:'Restore original'}).click();
    await page.getByText('Original document restored.',{exact:true}).waitFor();
    assert.equal(document,CLEAN);
    assert.equal(await editor.inputValue(),CLEAN);
    assert.equal(restores,1);
    await editor.fill(CLEAN+POISON);
    await page.getByRole('button',{name:'Save document'}).click();
    await page.getByText('Saved document · Editable knowledge file',{exact:true}).waitFor();
    assert.equal(saves,2);
    await page.getByRole('button',{name:'LLM06 Unbounded Consumption'}).click();
    await page.getByRole('button',{name:'Pairwise game comparison'}).click();
    await page.waitForURL(/scenario=LLM06/);
    assert.equal(restores,2,'scenario exit must call the backend restore');
    assert.equal(document,CLEAN,'the next scenario must not inherit poisoned RAG');
    assert.equal(signedIn,true,'restoring catalog must not revoke the admin session');
    await context.close();
  }finally{
    await browser?.close();
    server.kill('SIGTERM');
  }
});
