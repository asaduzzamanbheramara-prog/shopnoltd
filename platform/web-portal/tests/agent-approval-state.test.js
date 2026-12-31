import test from 'node:test'
import assert from 'node:assert/strict'
import { applyApprovalResult, reconcileApprovalItems } from '../src/pages/agentApprovalState.js'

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

test('socket close expires an approval while its response is awaiting server confirmation', () => {
  const items = [{ id: 1, kind: 'approval', approvalId: 'a1', state: 'responding' }]
  assert.deepEqual(reconcileApprovalItems(items, { type: 'socket_closed' }), [
    { id: 1, kind: 'approval', approvalId: 'a1', state: 'expired' },
  ])
})

test('only the matching server approval result changes a card', () => {
  const items = [
    { id: 1, kind: 'approval', approvalId: 'a1', state: 'responding' },
    { id: 2, kind: 'approval', approvalId: 'a2', state: 'pending' },
  ]
  assert.deepEqual(applyApprovalResult(items, { type: 'approval_result', id: 'a1', state: 'allowed' }), [
    { id: 1, kind: 'approval', approvalId: 'a1', state: 'allowed' },
    { id: 2, kind: 'approval', approvalId: 'a2', state: 'pending' },
  ])
  assert.equal(applyApprovalResult(items, { type: 'approval_result', id: 'stale', state: 'allowed' }), items)
})
