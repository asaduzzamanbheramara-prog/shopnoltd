import test from 'node:test'
import assert from 'node:assert/strict'
import { markPendingApprovalsExpired } from '../src/pages/agentApprovalState.js'

test('socket close expires pending approvals but preserves completed cards', () => {
  const items = [
    { id: 1, kind: 'approval', state: 'pending' },
    { id: 2, kind: 'approval', state: 'allowed' },
    { id: 3, kind: 'text', text: 'still visible' },
  ]
  assert.deepEqual(markPendingApprovalsExpired(items), [
    { id: 1, kind: 'approval', state: 'expired' },
    { id: 2, kind: 'approval', state: 'allowed' },
    { id: 3, kind: 'text', text: 'still visible' },
  ])
})

test('expiration returns a new array without mutating the existing conversation', () => {
  const pending = { id: 1, kind: 'approval', state: 'pending' }
  const items = [pending]
  const result = markPendingApprovalsExpired(items)
  assert.notEqual(result, items)
  assert.equal(items[0].state, 'pending')
  assert.equal(result[0].state, 'expired')
})
