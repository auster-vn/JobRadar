CREATE EXTENSION IF NOT EXISTS pg_cron;
-- UTC, after the 07:05 collector and its fallback in Vietnam, with a later catch-up.
SELECT cron.schedule('jobradar-publish-pilot-reports', '35 0,1,12 * * *',
  'SELECT jobradar_private.publish_report()');
