import test from 'node:test'
import assert from 'node:assert/strict'
import { reconcileApprovalItems } from '../src/pages/agentApprovalState.js'

test('ordinary state updates do not expire pending approvals', () => {
  const items = [
    { id: 1, kind: 'approval', state: 'pending' },
    { id: 2, kind: 'tool', result: null },
  ]
  assert.equal(reconcileApprovalItems(items, { type: 'state', running: true }), items)
  assert.equal(reconcileApprovalItems(items, { type: 'state', running: false }), items)
  assert.equal(items[0].state, 'pending')
})

test('socket close expires pending approvals but preserves completed cards', () => {
  const items = [
    { id: 1, kind: 'approval', state: 'pending' },
    { id: 2, kind: 'approval', state: 'allowed' },
    { id: 3, kind: 'text', text: 'still visible' },
  ]
  assert.deepEqual(reconcileApprovalItems(items, { type: 'socket_closed' }), [
    { id: 1, kind: 'approval', state: 'expired' },
    { id: 2, kind: 'approval', state: 'allowed' },
    { id: 3, kind: 'text', text: 'still visible' },
  ])
})
