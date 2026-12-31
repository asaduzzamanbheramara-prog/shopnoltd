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
