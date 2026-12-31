// Approval cards remain pending across ordinary Agent state/tool messages.
// A pending approval is expired only when its owning UI socket is closed.
export function reconcileApprovalItems(items, event) {
  if (event?.type !== 'socket_closed') return items
  return items.map((item) => (
    item?.kind === 'approval' && ['pending', 'responding'].includes(item.state)
      ? { ...item, state: 'expired' }
      : item
  ))
}

export function applyApprovalResult(items, event) {
  if (event?.type !== 'approval_result' || typeof event.id !== 'string') return items
  const match = items.some((item) => item?.kind === 'approval' && item.approvalId === event.id)
  if (!match) return items
  const state = ['allowed', 'denied', 'expired'].includes(event.state) ? event.state : 'expired'
  return items.map((item) => (
    item?.kind === 'approval' && item.approvalId === event.id
      ? { ...item, state }
      : item
  ))
}
