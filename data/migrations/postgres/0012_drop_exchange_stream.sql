-- 0012: the backend no longer streams from venues; the per-exchange switch and its feed.* settings go.
ALTER TABLE exchanges DROP COLUMN stream_enabled;
DELETE FROM settings WHERE key LIKE 'feed.%';
