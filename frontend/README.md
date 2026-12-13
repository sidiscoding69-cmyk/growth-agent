# Oldo Growth Agent — Frontend

Local operator dashboard built with Next.js (App Router), TypeScript and Tailwind. It talks to the FastAPI backend and never publishes anything: the flow is **Approve → Open & Copy → post manually → Mark Posted**.

## Run

```bash
npm install
npm run dev
```

The dev server listens on **http://127.0.0.1:3000**.

The API is expected at **http://127.0.0.1:8787/api**. Override with `NEXT_PUBLIC_API_BASE` if needed. Start the backend first; every page shows an "API unreachable" banner when it can't connect.

## Pages

Today, Review Queue, Accounts, Campaigns, Prompt Studio, Trends, Communities, Manual Intake, History, Settings.

## Themes

| Theme | Background | Accent |
| ----- | ---------- | ------ |
| Light | white | `#FF4500` (Reddit red) |
| Dark  | black (`#0a0a0a`) | `#39FF14` (Monster green) |

Colors are CSS variables in `src/app/globals.css`; toggle from the sidebar.

## Design notes

The shell (sidebar, header, stat cards, panels) is adapted from a Chronicle-style shadcn admin layout, kept lean and custom rather than a full clone. Shared UI lives in `src/components`, API client and types in `src/lib/api.ts`.
