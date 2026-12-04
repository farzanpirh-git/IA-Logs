from backend.application.reports import utc


_SELECT = """SELECT i.*,g.normalized_pattern AS title FROM incidents i JOIN log_groups g ON g.id=i.group_id"""


def incident(row):
    resolved = row["resolved_at"] is not None
    return dict(id=str(row["id"]), templateId=str(row["group_id"]), title=row["title"],
                cluster=row["cluster"], namespace=row["namespace"], openedAt=utc(row["opened_at"]),
                lastSeenAt=utc(row["last_seen_at"]), status="resolved" if resolved else "open",
                resolvedAt=utc(row["resolved_at"]) if resolved else None,
                resolvedBy=str(row["resolved_by"]) if resolved else None,
                rootCause=row["root_cause"], resolution=row["resolution"])


class SQLiteIncidents:
    def __init__(self, db):
        self.db = db

    def get(self, identifier):
        row = self.db.execute(_SELECT + " WHERE CAST(i.id AS TEXT)=?", (identifier,)).fetchone()
        return incident(row) if row else None

    def page(self, page, size):
        total = self.db.execute("SELECT count(*) FROM incidents").fetchone()[0]
        offset = (page - 1) * size
        rows = self.db.execute(_SELECT + " ORDER BY i.opened_at DESC,i.id DESC LIMIT ? OFFSET ?",
                               (size, min(offset, total)))
        return dict(items=[incident(row) for row in rows], page=page, pageSize=size, total=total)

    def resolve(self, identifier, actor, resolution, cause):
        result = self.db.execute("""UPDATE incidents SET resolved_by=?,resolved_at=unixepoch(),resolution=?,root_cause=?
                                    WHERE CAST(id AS TEXT)=? AND resolved_at IS NULL""",
                                 (actor, resolution, cause, identifier))
        return result.rowcount == 1
