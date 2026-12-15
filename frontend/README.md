# PaySplit frontend

React + Vite app for PaySplit. See the [main README](../README.md) for what PaySplit does, live links, and how to run the whole project.

```bash
npm ci
npm run dev      # http://localhost:5173
```

Use Cloudflare Pages with the frontend directory as project root, npm run build as the build command and dist as output. The Pages Function forwards /api requests to the PaySplit Render backend. Leave VITE_API_URL unset. Local development uses the Vite proxy. Set PAYSPLIT_DEV_API only to target a trusted alternate backend during development.
