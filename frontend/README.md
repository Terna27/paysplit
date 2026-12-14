# PaySplit frontend

React + Vite app for PaySplit. See the [main README](../README.md) for what PaySplit does, live links, and how to run the whole project.

```bash
echo "VITE_API_URL=http://localhost:4000" > .env
npm install
npm run dev      # http://localhost:5173
```

`VITE_API_URL` is the address of the PaySplit API. On Vercel it is set as a project environment variable (type **Config**, not Secret) and the site must be redeployed after changing it.
