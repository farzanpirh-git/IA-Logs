ALTER TABLE chat_threads ADD COLUMN title_custom INTEGER NOT NULL DEFAULT 1 CHECK (title_custom IN (0,1));
UPDATE chat_threads SET title_custom=0 WHERE title='Dashboard investigation';
PRAGMA user_version=3;
