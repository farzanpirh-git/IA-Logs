BEGIN IMMEDIATE;
ALTER TABLE chat_prompts ADD COLUMN kind TEXT NOT NULL DEFAULT 'legacy'
    CHECK (kind IN ('legacy', 'admin', 'effective'));
PRAGMA user_version = 2;
COMMIT;
