# Private access to standalone LevelUp

## Decision and status

LevelUp is served at `/chat` on the same FastAPI origin as the storefront. Docker publishes only loopback port 8800 by default; neither Ollama nor SQLite needs any inbound connection. No persistent remote host or private web URL has been provisioned. A temporary cloud-browser view is not an acceptance environment.

An existing Kali/Linux computer that can run the Docker stack is the simplest initial host if it can stay on during testing. A private server already controlled by the owner is another option. Do not publish a public tunnel or expose the loopback-only service directly. Hosting must preserve the same auth, database, and model runtime; a static replica cannot validate this flow.

## Private deployment checklist

1. Start the validated branch on the chosen host, with Compose's loopback binding unchanged. Verify `/chat` and real model inference locally.
2. Add authenticated private access, for example [Tailscale Serve](https://tailscale.com/docs/features/tailscale-serve) to proxy the loopback service to HTTPS only for authorized devices on the owner's private network. Confirm the intended access policy for the host and browser device, and use **Serve**, not public Funnel.
3. Share the actual HTTPS address returned by the authorized host. In a web browser, open the address while connected to the private network, reach `/chat` without needing the storefront, sign in, send two messages, reload, and sign back in to restore the previous chat.
4. Confirm that a device outside the allowed private network cannot reach the service, and that Alice and Bob cannot read one another's conversations. Do not share demo account credentials beyond the intended viewers.
