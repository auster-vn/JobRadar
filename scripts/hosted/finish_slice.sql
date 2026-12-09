UPDATE jobradar_private.crawl_scans
SET status=CASE WHEN NOT PAGE_DONE THEN 'queued' WHEN unverified>0 THEN 'partial' ELSE 'completed' END,
    last_error=CASE WHEN PAGE_DONE AND unverified>0 THEN 'unverified_details' END,
    attempt=NULL,lease_until=NULL,updated_at=now(),next_try=now(),failures=0
WHERE attempt='CLAIM_UUID';
