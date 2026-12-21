"""SQLite metrics over a single local snapshot; no network or telemetry."""
import sqlite3

def summarize(items):
    with sqlite3.connect(":memory:") as db:
        db.execute("""
            CREATE TABLE opportunity (
                id TEXT PRIMARY KEY, kind TEXT NOT NULL, work_mode TEXT NOT NULL,
                geo_scope TEXT NOT NULL, active INTEGER NOT NULL,
                stale INTEGER NOT NULL, stage TEXT NOT NULL,
                applied_on TEXT NOT NULL, deadline_soon INTEGER NOT NULL,
                followup_due INTEGER NOT NULL
            )""")
        db.executemany("INSERT INTO opportunity VALUES (?,?,?,?,?,?,?,?,?,?)",(
            (r["id"],r["kind"],r["work_mode"],r["geo_scope"],bool(r["active"]),
             bool(r["stale"]),r["stage"],r["applied_on"],
             bool(r["deadline_soon"]),bool(r["followup_due"])) for r in items
        ))
        q="""
          SELECT COUNT(*) AS jobs,
                 COALESCE(SUM(work_mode='unknown'),0) AS unknown,
                 COALESCE(SUM(work_mode='remote' AND geo_scope IN ('india','worldwide')),0) AS india_remote,
                 COALESCE(SUM(stale),0) AS cached
          FROM opportunity WHERE active=1 AND kind NOT IN ('Competition','Funding')
        """
        total,unknown,india_remote,cached=db.execute(q).fetchone()
        stage=dict(db.execute("""
            SELECT stage,COUNT(*) FROM opportunity WHERE stage<>'' GROUP BY stage ORDER BY COUNT(*) DESC,stage
        """))
        by_kind=dict(db.execute("""
            SELECT kind,COUNT(*) FROM opportunity WHERE active=1 GROUP BY kind ORDER BY COUNT(*) DESC,kind
        """))
        applied,deadline,followup=db.execute("""
            SELECT COALESCE(SUM(applied_on<>''),0), COALESCE(SUM(deadline_soon),0),
                   COALESCE(SUM(followup_due),0)
            FROM opportunity WHERE stage<>''
        """).fetchone()
        return {"active_work":total,"unknown_mode":unknown,"india_remote":india_remote,"cached_work":cached,
                "by_kind":by_kind,"pipeline":stage,"applied_with_date":applied,"deadline_soon":deadline,"followup_due":followup}
