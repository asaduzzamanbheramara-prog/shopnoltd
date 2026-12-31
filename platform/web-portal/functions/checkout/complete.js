// Payment gateways return the customer with a POST; reload the page with GET.
export function onRequestPost({ request }) {
  const url = new URL(request.url)
  return new Response(null, { status: 303, headers: { Location: url.pathname + url.search } })
}
