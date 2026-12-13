UPDATE jobradar_private.crawl_scans r SET cursor_state=v->'cursor', pages_read=r.pages_read+(v->>'pages_read')::int,
duplicates_skipped=duplicates_skipped+coalesce((c->>'duplicates')::int,0),
examined=examined+(c->>'examined')::int,ineligible=ineligible+(c->>'ineligible')::int,
unverified=unverified+(c->>'unverified')::int,unavailable=unavailable+(c->>'unavailable')::int,
observations=observations+b.jobs_found,jobs_new=r.jobs_new+b.jobs_new,jobs_updated=r.jobs_updated+b.jobs_updated
FROM (SELECT v,v->'counts' c FROM (SELECT convert_from(decode('ENCODED_RESULT','base64'),'UTF8')::jsonb v) doc) stats,
public.scrape_batches b WHERE r.attempt='CLAIM_UUID' AND b.id=r.attempt;
