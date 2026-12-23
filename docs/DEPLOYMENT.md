# Production deployment

One process serves the API and the web app from the same address. Put HTTPS in front of it.

## With Docker

Not yet built or run on a machine with Docker: check this path before relying on it.

1. On a server with a domain name, copy the project and create `.env`:

```
APP_ENV=production
SIGN_IN=firebase
POSTGRES_PASSWORD=<long random value>
FIREBASE_PROJECT_ID=...
FIREBASE_API_KEY=...
FIREBASE_AUTH_DOMAIN=...
FIREBASE_APP_ID=...
ALLOWED_ORIGINS=https://zenora.example.org
ADMIN_EMAILS=you@example.org
```

2. Run `docker compose up -d --build`. The first start loads data and trains the starter models.
3. Add HTTPS. With Caddy, the whole configuration is:

```
zenora.example.org {
    request_body {
        max_size 60MB
    }
    reverse_proxy 127.0.0.1:8000
}
```

4. Add the domain to Firebase authorised domains.

If the proxy is not on the same network address as the app sees, set `FORWARDED_ALLOW_IPS` to the proxy's address. Otherwise the sign-in rate limit treats every visitor as one.

## Without Docker

Follow the README with `DATABASE_URL` pointing to PostgreSQL and `APP_ENV=production`, and run uvicorn under a service manager. Managed hosts that run a Dockerfile also work if they offer PostgreSQL and a persistent disk for `data/` and `models/`.

## What production mode enforces

The server refuses to start if the Firebase emulator is set, if Firebase settings are missing, or if an allowed origin is not HTTPS. Cookies become Secure and HSTS is sent.

## Before you go live

- [ ] Back up the database, `data/` and `models/` together
- [ ] Complete and legally review the Terms and Privacy pages
- [ ] Choose a map tile provider. OpenStreetMap's public tiles are for light use
- [ ] Check the Open-Meteo licence. Its free tier is for non-commercial use
- [ ] Add monitoring on `/api/health`

## Scaling limits

Run one app process. The sign-in rate limit and the two-job compute limit live in memory, and experiments run inside the request. For more users, move those to Redis and a job queue.
