import { test, beforeEach } from 'node:test';
import assert from 'node:assert/strict';
import { withChatLock, readActive, writeActive, readVersion, nextVersion } from '../src/chatCoordination.ts';

function mockStorage(){
  const map=new Map();
  return {
    getItem:key=>map.has(key)?map.get(key):null,
    setItem:(key,value)=>map.set(key,String(value)),
    removeItem:key=>map.delete(key),
    clear:()=>map.clear()
  };
}
function mockLocks(){
  const chains=new Map();
  return {
    async request(key,options,callback){
      const prior=chains.get(key)||Promise.resolve();
      let release;
      const done=new Promise(resolve=>{release=resolve;});
      const tail=prior.then(()=>done);
      chains.set(key,tail);
      try {
        await prior;
        if(options.signal?.aborted)throw new DOMException('Aborted','AbortError');
        return await callback();
      } finally {
        release();
        if(chains.get(key)===tail)chains.delete(key);
      }
    }
  };
}
beforeEach(()=>{
  Object.defineProperty(globalThis,'navigator',{value:{locks:mockLocks()},configurable:true});
  Object.defineProperty(globalThis,'localStorage',{value:mockStorage(),configurable:true});
});

test('simultaneous operations on the same account never overlap',async()=>{
  let active=0,maxActive=0;
  const operations=Array.from({length:12},(_,n)=>withChatLock('user:101',async()=>{
    active++;
    maxActive=Math.max(maxActive,active);
    await new Promise(resolve=>setTimeout(resolve,2));
    active--;
    return n;
  }));
  const result=await Promise.all(operations);
  assert.equal(maxActive,1);
  assert.deepEqual(result,Array.from({length:12},(_,n)=>n));
});
test('different accounts are not blocked by each other',async()=>{
  let unlock;
  const gate=new Promise(resolve=>{unlock=resolve;});
  let started=false;
  const first=withChatLock('user:101',async()=>{await gate;});
  const second=withChatLock('user:102',async()=>{started=true;});
  await second;
  assert.equal(started,true);
  unlock();
  await first;
});
test('a rejected operation frees the shared lock',async()=>{
  await assert.rejects(withChatLock('user:101',async()=>{throw new Error('inference failed');}),/inference failed/);
  assert.equal(await withChatLock('user:101',async()=>42),42);
});
test('queued abort cannot run its operation',async()=>{
  let unlock;
  const gate=new Promise(resolve=>{unlock=resolve;});
  const first=withChatLock('user:101',async()=>{await gate;});
  const controller=new AbortController();
  let executed=false;
  const second=withChatLock('user:101',async()=>{executed=true;},controller.signal);
  controller.abort();
  unlock();
  await first;
  await assert.rejects(second,{name:'AbortError'});
  assert.equal(executed,false);
});
test('conversation revisions advance per account; active state is scoped',()=>{
  assert.equal(nextVersion('user:101'),1);
  assert.equal(nextVersion('user:101'),2);
  assert.equal(nextVersion('user:102'),1);
  assert.equal(readVersion('user:101'),2);
  assert.equal(readVersion('user:102'),1);
  writeActive('user:101','abc');
  assert.equal(readActive('user:101'),'abc');
  assert.equal(readActive('user:102'),undefined);
  writeActive('user:101');
  assert.equal(readActive('user:101'),undefined);
});
