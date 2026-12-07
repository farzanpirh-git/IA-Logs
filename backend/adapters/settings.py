import json

from backend.domain.scoring_questions import BOOTSTRAP_QUESTION, default_definitions, definitions
from backend.application.chat import DEFAULT_PROMPT, LEGACY_DEFAULT_PROMPT


class SQLiteSettings:
    def __init__(self, db):
        self.db = db

    def current(self):
        row = self.db.execute("SELECT * FROM app_settings WHERE id=1").fetchone()
        return dict(retention=dict(rawDays=row["raw_retention_days"], parquetDays=row["parquet_retention_days"],
                                   sqliteDays=row["sqlite_retention_days"]),
                    email=dict(region=row["ses_region"], sender=row["ses_sender"]),
                    scoringQuestions=self.questions(),
                    chatPrompt=self.chat_prompt())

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
            items = definitions(json.loads(row["questions_json"]))
            return dict(id=str(row["id"]), version=row["version"],
                        questions=[item["question"] for item in items], definitions=items)

    def initialize_questions(self):
        row = self.db.execute("""SELECT s.questions_json FROM scoring_sets s
            JOIN app_settings c ON c.active_scoring_set_id=s.id WHERE c.id=1""").fetchone()
        if row is None or json.loads(row[0]) == [BOOTSTRAP_QUESTION]:
            self.activate_defaults()

    def activate_defaults(self):
        current = self.questions()
        if current and current["definitions"] == default_definitions():
            return current
        return self._insert_questions(default_definitions())

    def _insert_questions(self, items):
        new_id = self.db.execute("""INSERT INTO scoring_sets(version,questions_json)
            SELECT coalesce(max(version),0)+1,? FROM scoring_sets""", (json.dumps(items),)).lastrowid
        self.db.execute("UPDATE app_settings SET active_scoring_set_id=?,updated_at=unixepoch() WHERE id=1", (new_id,))
        return self.questions()

    def save_questions(self, questions):
        current = self.questions()
        if current is None or len(questions) != len(current["questions"]):
            raise ValueError("Keep the existing number and order of scoring questions")
        wording = [question.strip() for question in questions]
        if any(not question for question in wording):
            raise ValueError("Each scoring question needs nonblank wording")
        if current["questions"] == wording:
            return current
        items = [dict(item, question=question) for item, question in zip(current["definitions"], wording)]
        return self._insert_questions(items)

    def chat_prompt(self):
        row = self.db.execute("""SELECT p.* FROM chat_prompts p
            JOIN app_settings c ON c.active_chat_prompt_id=p.id WHERE c.id=1""").fetchone()
        if row:
            return dict(id=str(row["id"]), version=row["version"], instructions=row["instructions"])

    def initialize_chat_prompt(self):
        current = self.chat_prompt()
        if current is None or not current["instructions"].strip() or current["instructions"].strip() == LEGACY_DEFAULT_PROMPT:
            return self.save_chat_prompt(DEFAULT_PROMPT)
        return current

    def save_chat_prompt(self, instructions):
        current = self.chat_prompt()
        if current and current["instructions"] == instructions:
            return current
        identifier = self.db.execute("""INSERT INTO chat_prompts(version,instructions,kind)
            SELECT coalesce(max(version),0)+1,?,'admin' FROM chat_prompts""", (instructions,)).lastrowid
        self.db.execute("UPDATE app_settings SET active_chat_prompt_id=?,updated_at=unixepoch() WHERE id=1", (identifier,))
        return self.chat_prompt()
