import assert from 'node:assert/strict';
import { test } from 'node:test';

const controls = () => import('../public/controls.mjs');
test('number keys sort the selected parcel only into open, one-based engine lanes', async () => {
  const { keyAction } = await controls();
  assert.deepEqual(keyAction('1', { id: 3, lanes: [1, 2, 8] }), { type: 'sort', id: 3, lane: 1 });
  assert.deepEqual(keyAction('8', { id: 3, lanes: [1, 2, 8] }), { type: 'sort', id: 3, lane: 8 });
  assert.equal(keyAction('4', { id: 3, lanes: [1, 2, 8] }), null);
  assert.equal(keyAction('1', { lanes: [1, 2, 8] }), null);
});
test('pause, scan, and mute shortcuts resolve to usable actions', async () => {
  const { keyAction } = await controls();
  assert.deepEqual(keyAction(' ', { id: 'p1' }), { type: 'scan', id: 'p1' });
  assert.deepEqual(keyAction('Escape', { paused: true }), { type: 'resume' });
  assert.deepEqual(keyAction('M'), { type: 'mute' });
});

test('the training coach derives one next action from the saved parcel state', async () => {
  const { coachStep } = await controls();
  const s = { mode: 'tutorial', state: 'playing', correct: 1, quota: 3 };
  assert.equal(coachStep(s, { id: 2 }).action, 'scan');
  assert.equal(coachStep(s, { id: 2, scanning: true }).action, 'wait');
  assert.equal(coachStep(s, { id: 2 }, { lane: 8, name: 'Inspection', handling: 'Inspect label' }).action, 'handle');
  const sort = coachStep(s, { id: 2 }, { lane: 8, name: 'Inspection' });
  assert.equal(sort.action, 'sort');
  assert.equal(sort.lane, 8);
  assert.match(sort.title, /Inspection/);
  assert.equal(coachStep({ ...s, mode: 'career' }, { id: 2 }), null);
  assert.equal(coachStep({ ...s, state: 'paused' }, { id: 2 }), null);
});
