# GharWork Backend

REST API for the GharWork home-services app.

## Tech
- Node.js + Express (ES modules)
- CORS, morgan logging, dotenv config

## Getting started
```bash
npm install
cp .env.example .env   # then fill values
npm run dev            # starts on http://localhost:4000
```

## Scripts
- `npm run dev` — start with auto-reload (nodemon)
- `npm start` — start once (node)

## Endpoints
- `GET /health` — service health check
- `GET /api` — API root

## Structure
```
src/
├─ server.js        # entry point
├─ app.js           # express app + middleware
├─ routes/          # route definitions
├─ controllers/     # request handlers
├─ models/          # data models
└─ middleware/      # custom middleware (auth, validation, ...)
```

## Notes
- This is a starting scaffold. Add a database, authentication, and input
  validation before exposing any real endpoints.
- The frontend lives in a separate repository (`Ghar.work`).
