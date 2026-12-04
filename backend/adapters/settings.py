import json


class SQLiteSettings:
    def __init__(self, db):
        self.db = db

    def current(self):
        row = self.db.execute("SELECT * FROM app_settings WHERE id=1").fetchone()
        prompt = self.db.execute("SELECT id,version,instructions FROM chat_prompts WHERE id=?",
                                 (row["active_chat_prompt_id"],)).fetchone()
        return dict(retention=dict(rawDays=row["raw_retention_days"], parquetDays=row["parquet_retention_days"],
                                   sqliteDays=row["sqlite_retention_days"]),
                    email=dict(region=row["ses_region"], sender=row["ses_sender"]),
                    scoringQuestions=self.questions(),
                    chatPrompt=dict(id=str(prompt["id"]), version=prompt["version"],
                                    instructions=prompt["instructions"]) if prompt else None)

    def imported_bucket(self):
        rows = self.db.execute("SELECT DISTINCT manifest_bucket FROM log_batches WHERE status='imported' LIMIT 2").fetchall()
        return rows[0][0] if len(rows) == 1 else ""

    def endpoint_key(self):
        return self.db.execute("SELECT llm_endpoint_key FROM app_settings WHERE id=1").fetchone()[0]

    def save_endpoint(self, key):
        self.db.execute("UPDATE app_settings SET llm_endpoint_key=?,updated_at=unixepoch() WHERE id=1", (key,))

    def save_retention(self, raw, parquet, sqlite):
        self.db.execute("""UPDATE app_settings SET raw_retention_days=?,parquet_retention_days=?,
                           sqlite_retention_days=?,updated_at=unixepoch() WHERE id=1""", (raw, parquet, sqlite))

    def save_email(self, region, sender):
        self.db.execute("UPDATE app_settings SET ses_region=?,ses_sender=?,updated_at=unixepoch() WHERE id=1",
                        (region, sender))

    def questions(self):
        row = self.db.execute("""SELECT s.* FROM scoring_sets s
            JOIN app_settings c ON c.active_scoring_set_id=s.id WHERE c.id=1""").fetchone()
        if row:
            return dict(id=str(row["id"]), version=row["version"], questions=json.loads(row["questions_json"]))

    def save_questions(self, questions):
        current = self.questions()
        if current and current["questions"] == questions:
            return current
        new_id = self.db.execute("""INSERT INTO scoring_sets(version,questions_json)
            SELECT coalesce(max(version),0)+1,? FROM scoring_sets""", (json.dumps(questions),)).lastrowid
        self.db.execute("UPDATE app_settings SET active_scoring_set_id=?,updated_at=unixepoch() WHERE id=1", (new_id,))
        return self.questions()
