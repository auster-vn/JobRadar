import postgres from "npm:postgres@3.4.7";
import assets from "./assets.json" with { type: "json" };
import { collect, type Source } from "./boards.ts";

declare const EdgeRuntime: { waitUntil(task: Promise<unknown>): void };
const sql = postgres(Deno.env.get("SUPABASE_DB_URL")!, {
  max: 2,
  prepare: false,
  connect_timeout: 5,
  idle_timeout: 5,
});
const json = (data: unknown, status = 200) =>
  Response.json(data, { status, headers: { "cache-control": "no-store" } });
type Claim = { source: Source; attempt: string; started_at: Date };
const day = sql`(now() AT TIME ZONE 'Asia/Ho_Chi_Minh')::date`;

async function run(claim: Claim) {
  const { source, attempt, started_at } = claim;
  try {
    const { rows, errors, reason, counts } = await collect(source);
    const payload = {
      id: attempt,
      source,
      started: started_at.toISOString(),
      errors,
      counts,
      normalizer: "pilot-v1",
      rows,
    };
    const bytes = new TextEncoder().encode(JSON.stringify(payload));
    let binary = "";
    for (const byte of bytes) binary += String.fromCharCode(byte);
    // The immutable template accepts one base64 literal. Source text never becomes SQL.
    const statement = assets.sql.replace("ENCODED_JOB_BATCH", btoa(binary));
    await sql.begin(async (tx) => {
      const [current] = await tx`SELECT 1 FROM jobradar_private.daily_scrapes
        WHERE attempt=${attempt} AND status='running' FOR UPDATE`;
      if (!current) return;
      await tx.unsafe(statement).simple();
      await tx`UPDATE jobradar_private.daily_scrapes r SET status=b.status,last_error=${
        reason || null
      }
        FROM public.scrape_batches b WHERE r.attempt=${attempt} AND b.id=r.attempt`;
    });
  } catch {
    console.error("ingestion failed", source, attempt);
    await sql`UPDATE jobradar_private.daily_scrapes SET status='failed',last_error='batch_write_failed'
      WHERE attempt=${attempt} AND status='running'`;
  }
}

Deno.serve(async (req) => {
  if (!["POST", "GET"].includes(req.method)) {
    return new Response(null, { status: 405, headers: { allow: "GET, POST" } });
  }
  const key = req.headers.get("X-JobRadar-Cron-Key") ?? "";
  if (!/^[0-9a-f]{64}$/.test(key)) return json({ error: "unauthorized" }, 401);
  try {
    const [auth] = await sql`SELECT EXISTS (SELECT FROM vault.decrypted_secrets
      WHERE name='jobradar_daily_cron_key'
      AND extensions.digest(decrypted_secret,'sha256')=extensions.digest(${key}::text,'sha256')) AS ok`;
    if (!auth.ok) return json({ error: "unauthorized" }, 401);
    if (req.method === "GET") {
      const batches =
        await sql`SELECT r.day::text,r.source,r.attempt AS batch_id,
          CASE WHEN r.status='running' AND r.lease_until <= now()
            THEN 'interrupted' ELSE r.status END AS status,
          r.started_at,b.completed_at,b.jobs_found,b.jobs_new,b.jobs_updated,b.errors,r.last_error
        FROM jobradar_private.daily_scrapes r LEFT JOIN public.scrape_batches b ON b.id=r.attempt
        WHERE r.day=${day} ORDER BY r.source`;
      return json({ batches });
    }
    const claims = await sql<
      Claim[]
    >`INSERT INTO jobradar_private.daily_scrapes AS r (day,source,status)
      SELECT ${day},source,'running' FROM unnest(ARRAY['itviec','topcv','vietnamworks']) AS source
      ORDER BY source ON CONFLICT(day,source) DO UPDATE SET attempt=gen_random_uuid(),started_at=now(),
        status='running',last_error=NULL,lease_until=now()+interval '4 minutes'
      WHERE (r.status='running' AND r.lease_until <= now()) OR
        (r.status IN ('failed','partial') AND r.started_at < now()-interval '4 minutes')
      RETURNING source,attempt,started_at`;
    if (!claims.length) return json({ status: "already_triggered" });
    EdgeRuntime.waitUntil(Promise.allSettled(claims.map(run)));
    return json({
      status: "accepted",
      batches: claims.map((c) => ({ source: c.source, batch_id: c.attempt })),
    }, 202);
  } catch {
    return json({ error: "trigger_unavailable" }, 503);
  }
});
