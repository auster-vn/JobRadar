BEGIN;
-- Lock the current attempt before taking the shared import lock. A late worker cannot
-- replace the result of a newer attempt. The same attempt can be replayed.
DO $guard$
BEGIN
  PERFORM 1 FROM jobradar_private.daily_scrapes
  WHERE attempt='CLAIM_UUID' AND source='CLAIM_SOURCE' FOR UPDATE;
  IF NOT FOUND THEN RAISE EXCEPTION 'Daily scrape attempt superseded'; END IF;
END $guard$;
BATCH_TRANSACTION_BODY
UPDATE jobradar_private.daily_scrapes r
SET status=b.status, last_error=CASE WHEN b.errors>0 THEN 'python_collection_incomplete' END
FROM public.scrape_batches b WHERE b.id='CLAIM_UUID' AND r.attempt=b.id;
COMMIT;
