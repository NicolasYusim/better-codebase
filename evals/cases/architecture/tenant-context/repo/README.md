# Order event service

Run the current baseline with `npm test`. HTTP adapters call `setCurrentTenant`
before invoking `createOrder`; the service handles concurrent requests in one
Node.js process.
