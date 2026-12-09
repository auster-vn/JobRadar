UPDATE jobradar_private.crawl_scans SET status=CASE WHEN v->>'status'='retry' AND failures>=3
          THEN 'failed' ELSE v->>'status' END,failures=failures+1,last_error=v->>'reason',
          request_interval_seconds=CASE WHEN runner='python' AND v->>'reason'='http_429'
            THEN least(30,2*greatest(request_interval_seconds,CASE source WHEN 'topcv' THEN 10 ELSE 5 END))
            ELSE request_interval_seconds END,
          next_try=now()+make_interval(secs=>(v->>'delay')::integer),attempt=NULL,
          lease_until=NULL,updated_at=now()
          FROM (SELECT convert_from(decode('ENCODED_RESULT','base64'),'UTF8')::jsonb v) doc
          WHERE attempt='CLAIM_UUID';
