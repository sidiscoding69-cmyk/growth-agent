/**
 * Seed Oldo product + allowlisted subreddits + Ollama OpenAI-compatible settings
 * into the OctoSift SQLite DB. Run from the OctoSift checkout:
 *
 *   cd integrations/octosift/repo
 *   pnpm exec tsx ../seed-oldo.ts
 */
import { resolve } from 'node:path';
import { fileURLToPath } from 'node:url';
import { openDatabase } from './repo/src/core/db/client.ts';
import { getProduct, insertProduct, listProducts, updateProduct, watchSubreddit } from './repo/src/core/db/queries/products.ts';
import { parseEnv } from './repo/src/core/env.ts';
import { loadDotEnv } from './repo/src/core/load-env.ts';
import type { ProductProfile } from './repo/src/core/profile/types.ts';
import { createSettingsStore } from './repo/src/core/settings/store.ts';

const PRODUCT_ID = 'oldo';
const SUBREDDITS = ['anime', 'CharacterRant', 'truegaming', 'books', 'television', 'IndieGaming'];

const profile: ProductProfile = {
  name: 'Oldo',
  url: 'https://oldo.social',
  product_type: 'mobile_app',
  audience: 'consumers',
  one_liner: 'Oldo helps people have deeper conversations about stories they love.',
  what_it_does: [
    'Hosts thoughtful discussion threads around anime, history, philosophy, and games',
    'Surfaces conversation starters and character/theme takes',
    'Lets people continue debates beyond a single comment thread',
  ],
  who_it_is_for: [
    'Fans who write longform takes about media',
    'People looking for discussion partners beyond hot takes',
    'Viewers who want ending-explained and theory conversations',
  ],
  problems_solved: [
    'Shallow comment sections that die after a few replies',
    'Hard to find people who want longer character or theme debates',
    'Interest in a show/game with nowhere structured to talk',
  ],
  not_for: [
    'Spammy self-promotion without joining the conversation',
    'People looking for piracy links or spoilers dumps only',
    'B2B SaaS buyers',
  ],
  pricing: 'Free consumer social product at oldo.social',
  alternatives: ['Reddit threads', 'Discord servers', 'Twitter/X threads'],
  buyer_phrases: [
    'looking for discussion',
    'anyone else think',
    'ending explained',
    'character analysis',
    'unpopular opinion',
    'where do people talk about',
    'need someone to debate',
    'theory about',
  ],
  open_questions: [],
  best_customer: 'Someone mid-series who wants a thoughtful back-and-forth, not a link dump.',
  misconceptions: 'Oldo is not a spam bot farm; replies should add value first.',
  never_reply_to: 'Rule-breaking posts, homework dumps, or communities that ban promotion.',
  include_links: true,
  reddit_username: null,
  founder_notes: [
    'Prefer helpful comments that invite continued discussion on Oldo only when natural.',
    'Respect subreddit promotion norms; when unclear, draft carefully without hard selling.',
  ],
  short:
    'Oldo is a consumer app for deeper media conversations (anime, history, philosophy, games). Best fit: people seeking discussion partners or longform takes. Not for spam or promo-only replies.',
};

function main(): void {
  const repoDir = resolve(fileURLToPath(new URL('.', import.meta.url)), 'repo');
  process.chdir(repoDir);
  loadDotEnv();
  const parsed = parseEnv(process.env);
  if (!parsed.ok) {
    process.stderr.write(`Invalid environment:\n${parsed.errors.join('\n')}\n`);
    process.exit(2);
  }

  const db = openDatabase({ path: resolve(repoDir, parsed.env.DATABASE_PATH) });
  const now = Math.floor(Date.now() / 1000);
  const existing = getProduct(db, PRODUCT_ID);
  if (existing) {
    updateProduct(db, PRODUCT_ID, { profile }, now);
    process.stdout.write(`Updated product ${PRODUCT_ID}\n`);
  } else {
    insertProduct(db, { id: PRODUCT_ID, profile, now });
    process.stdout.write(`Inserted product ${PRODUCT_ID}\n`);
  }

  for (const name of SUBREDDITS) {
    watchSubreddit(db, PRODUCT_ID, name, now);
  }
  process.stdout.write(`Watching subreddits: ${SUBREDDITS.join(', ')}\n`);

  const settings = createSettingsStore(db);
  settings.set('onboarding.completed', true);
  settings.set('ai.compatibleBaseUrl', 'http://127.0.0.1:11434/v1');
  settings.set('ai.stages', {
    triage: { provider: 'openai_compatible', model: 'qwen3.5:2b' },
    qualify: { provider: 'openai_compatible', model: 'qwen3.5:2b' },
    draft: { provider: 'openai_compatible', model: 'qwen3.5:2b' },
    review: { provider: 'openai_compatible', model: 'qwen3.5:2b' },
  });
  settings.set('ai.prices', {
    'qwen3.5:2b': { inputPerMillionUsd: 0, outputPerMillionUsd: 0 },
  });
  settings.set('budget.perRunUsd', 0);
  settings.set('budget.perDayUsd', 0);
  settings.set('reddit.source', 'session');
  settings.set('reddit.failover', true);

  const products = listProducts(db);
  db.$client.close();
  process.stdout.write(
    `Seed complete. products=${products.length} ollama=http://127.0.0.1:11434/v1 model=qwen3.5:2b\n`,
  );
}

main();
