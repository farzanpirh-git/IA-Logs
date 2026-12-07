BEGIN IMMEDIATE;
ALTER TABLE chat_messages ADD COLUMN generation_json TEXT CHECK (
    generation_json IS NULL OR CASE WHEN json_valid(generation_json)
    THEN json_type(generation_json) = 'object' ELSE 0 END
);
PRAGMA user_version=4;
COMMIT;
