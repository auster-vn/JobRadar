import postgres from "npm:postgres@3.4.7";

const sql = postgres(Deno.env.get("SUPABASE_DB_URL")!, {
  max: 2, prepare: false, connect_timeout: 5, idle_timeout: 5,
});
const json = (data: unknown, status = 200) =>
  Response.json(data, {status, headers: {"cache-control":"no-store"}});

Deno.serve(async (req) => {
  if (!["GET","POST"].includes(req.method)) {
    return new Response(null,{status:405,headers:{allow:"GET, POST"}});
  }
  const key = req.headers.get("X-JobRadar-Cron-Key") ?? "";
  if (!/^[0-9a-f]{64}$/.test(key)) return json({error:"unauthorized"},401);
  try {
    const [auth] = await sql`SELECT EXISTS (SELECT FROM vault.decrypted_secrets
      WHERE name='jobradar_daily_cron_key' AND extensions.digest(decrypted_secret,'sha256')
      =extensions.digest(${key}::text,'sha256')) AS ok`;
    if (!auth.ok) return json({error:"unauthorized"},401);
    if (req.method === "POST") {
      const [run] = await sql`SELECT jobradar_private.start_crawl() AS added`;
      return json({status:run.added ? "accepted" : "already_triggered",sources:run.added},
        run.added ? 202 : 200);
    }
    const [clock] = await sql`SELECT (now() AT TIME ZONE 'Asia/Ho_Chi_Minh')::date::text AS day`;
    const day = new URL(req.url).searchParams.get("day") ?? clock.day;
    const stamp = new Date(day + "T00:00:00Z");
    if (!/^\d{4}-\d{2}-\d{2}$/.test(day) || !Number.isFinite(stamp.getTime()) ||
        stamp.toISOString().slice(0,10) !== day) return json({error:"invalid_day"},400);
    const sources = await sql`SELECT source,runner,status,last_render_error,(cursor_state->>'page')::integer AS page,
      coalesce((cursor_state->>'total_pages')::integer,
        CASE WHEN status='completed' OR (status='partial' AND last_error='unverified_details')
             THEN pages_read END) AS total_pages,
      CASE WHEN status='retry' THEN next_try END AS retry_at,
      pages_read,examined,observations,jobs_new,jobs_updated,unverified,ineligible,unavailable,duplicates_skipped,
      last_error,updated_at FROM jobradar_private.crawl_scans WHERE day=${day} ORDER BY source`;
    const batches = await sql`SELECT r.day::text,r.source,r.attempt AS batch_id,
      CASE WHEN r.status='running' AND r.lease_until<=now() THEN 'interrupted' ELSE r.status END AS status,
      r.started_at,b.completed_at,b.jobs_found,b.jobs_new,b.jobs_updated,b.errors,r.last_error
      FROM jobradar_private.daily_scrapes r LEFT JOIN public.scrape_batches b ON b.id=r.attempt
      WHERE r.day=${day} ORDER BY r.source`;
    return json({day,sources,batches});
  } catch {
    return json({error:"trigger_unavailable"},503);
  }
});
