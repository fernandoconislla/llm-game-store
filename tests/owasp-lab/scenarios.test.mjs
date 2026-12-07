import test from 'node:test';
import assert from 'node:assert/strict';
import {scenarios, runScenario, cardFields} from '../../public/owasp-lab/scenarios.mjs';

test('every mapping has a numbered case, a replay and a defense', () => {
  assert.deepEqual(scenarios.map(s=>s.id),Array.from({length:10},(_,i)=>'LLM'+String(i+1).padStart(2,'0')));
  for (const {title, risk, goal, failure, defense} of scenarios) {
    for (const value of [title,risk,goal,failure,defense]) assert.ok(value.trim());
  }
});
for (const {id} of scenarios) {
  test(id+' reference checks pass', async () => {
    const {passed,checks} = await runScenario(id);
    assert.ok(checks.length > 1);
    assert.deepEqual(checks.filter(c=>!c.passed),[]);
    assert.equal(passed,true);
  });
}
test('rejects an invalid case even if it resembles an object property', async () => {
  await assert.rejects(runScenario('constructor'),RangeError);
});
test('cards reject invalid values and construct only local catalog routes', () => {
  for (const id of [-1,0,1.2,Infinity,'42']) assert.equal(cardFields({id,cents:0,title:'Game'}),null);
  assert.equal(cardFields({id:42,cents:-100,title:'Game'}),null);
  assert.deepEqual(cardFields({id:42,cents:999,title:'<game>',href:'other'}),
    {title:'<game>',price:'$9.99',href:'/#/games/42'});
});
