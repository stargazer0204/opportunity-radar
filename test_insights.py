import unittest
from insights import summarize

class InsightTests(unittest.TestCase):
    def test_counts_use_clear_denominators(self):
        def row(id,**kw):
            return {"id":id,"kind":"Internship","work_mode":"remote","geo_scope":"india","active":True,
                    "stale":False,"stage":"","applied_on":"","deadline_soon":False,"followup_due":False,**kw}
        rows=[row("active",stage="Interview",applied_on="2026-12-01",followup_due=True),
              row("unknown",work_mode="unknown",geo_scope="unknown",stale=True),
              row("restricted",geo_scope="restricted"),
              row("event",kind="Competition",work_mode="na",stage="Registered",deadline_soon=True),
              row("archived",active=False,stage="Rejected",applied_on="2026-10-01")]
        d=summarize(rows)
        self.assertEqual((d["active_work"],d["unknown_mode"],d["india_remote"],d["cached_work"]),(3,1,1,1))
        self.assertEqual(d["pipeline"],{"Interview":1,"Registered":1,"Rejected":1})
        self.assertEqual((d["applied_with_date"],d["deadline_soon"],d["followup_due"]),(2,1,1))
        self.assertEqual(d["by_kind"],{"Internship":3,"Competition":1})
        self.assertEqual(summarize([])["active_work"],0)
