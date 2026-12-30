TerraTrace AI frontend foundation built with Next.js, TypeScript, and Tailwind CSS.

## Getting Started

Install dependencies and run the development server:

```bash
npm install
npm run dev
```

Open [http://localhost:3000](http://localhost:3000). The landing page is `/`, and the dashboard shell is `/dashboard`.

Copy `.env.example` to `.env.local` to override `NEXT_PUBLIC_API_BASE_URL`. The default backend URL is `http://localhost:8000`.

## Verification

```bash
npm test
npm run lint
npm run build
```
