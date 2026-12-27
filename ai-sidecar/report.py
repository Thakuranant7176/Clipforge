"""Last-day source outcomes, retained even when Activity is dismissed."""
import time
import logging
from fastapi import APIRouter
import quality_store

router=APIRouter(prefix='/reports')
DAY=86400


def connect():
    db=quality_store.connect()
    db.executescript("""
        CREATE TABLE IF NOT EXISTS source_reports(
          session TEXT PRIMARY KEY, finished REAL, outcome TEXT, seconds REAL, reclaimed INTEGER);
        CREATE TABLE IF NOT EXISTS reclaimed_recordings(
          session TEXT PRIMARY KEY, removed REAL, bytes INTEGER);
    """)
    return db


def finished(job,outcome):
    try:
        with connect() as db:
            db.execute('INSERT OR REPLACE INTO source_reports VALUES(?,?,?,?,?)',
                       (job['id'],time.time(),outcome,job.get('analyzed_seconds') or 0,job.get('reclaimed_bytes') or 0))
    except Exception:
        logging.getLogger('clipforge').warning('Could not record job summary')


def reclaimed(session,size):
    try:
        with connect() as db:
            db.execute('INSERT OR IGNORE INTO reclaimed_recordings VALUES(?,?,?)',(session,time.time(),size))
    except Exception:
        logging.getLogger('clipforge').warning('Could not record transfer cleanup')


@router.get('/overnight')
def overnight_report():
    import social
    import overnight
    since=time.time()-DAY
    with social.connect():pass
    with overnight.connect():pass
    with connect() as db:
        results=db.execute("""SELECT * FROM source_reports WHERE finished>=?""",(since,)).fetchall()
        summary=dict(since=since,completed=0,rejected=0,failed=0,shorts=0,highlights=0,
                     seconds=0,reclaimed=0,verified=0,reviews=0,access=0,missing=0)
        for r in results:
            if r['outcome'] in ('completed','rejected','failed'):summary[r['outcome']]+=1
            summary['seconds']+=r['seconds']
            summary['reclaimed']+=r['reclaimed']
        summary['reclaimed']+=db.execute('SELECT coalesce(sum(bytes),0) FROM reclaimed_recordings WHERE removed>=?',(since,)).fetchone()[0]
        summary['access']=db.execute("SELECT COUNT(*) FROM night_sources WHERE state='needs_access'").fetchone()[0]
        summary['reviews']=db.execute("""SELECT COUNT(*) FROM quality_candidates WHERE state='ready for review'
                                          AND asset IS NOT NULL AND output IS NULL""").fetchone()[0]
        # Count verified private deliveries of recent exports, not public posts.
        summary['verified']=db.execute("""SELECT COUNT(*) FROM social_deliveries d JOIN social_exports e
            ON e.id=d.clip AND e.group_id IS d.group_id
            WHERE e.created>=? AND d.state='verified' AND d.remote IS NOT NULL""",(since,)).fetchone()[0]
        if db.execute("SELECT 1 FROM sqlite_master WHERE name='editorial_exports'").fetchone():
            for row in db.execute("""SELECT c.output,c.state,json_extract(c.original,'$.output_mode') AS mode
              FROM editorial_exports e JOIN quality_candidates c ON c.id=e.clip AND e.path=c.output
              WHERE e.created>=? AND c.state='exported'""",(since,)):
                if not quality_store.available(row['output']):summary['missing']+=1
                else:summary['highlights' if row['mode']=='highlights' else 'shorts']+=1
        return summary
