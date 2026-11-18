import json
import tempfile
import unittest
from pathlib import Path
from verify_sitl import verify


class AcceptanceTests(unittest.TestCase):
    def test_land_command_invalidates_failsafe_claim(self):
        with tempfile.TemporaryDirectory() as directory:
            p = Path(directory)
            (p/'result.json').write_text(json.dumps({'scenario':'heartbeat_loss','state':'FAILSAFE_VERIFIED'}))
            records = [{'type':'fault','time':5},
                       {'type':'command','time':6,'name':'land'},
                       {'type':'sample','time':7,'nav_state':18,'landed':True,'armed':False}]
            (p/'mission.jsonl').write_text('\n'.join(json.dumps(r) for r in records))
            with self.assertRaises(AssertionError):
                verify(p)
            self.assertFalse((p/'acceptance.json').exists())

    def test_missing_timesync_cannot_pass(self):
        with tempfile.TemporaryDirectory() as directory:
            p = Path(directory)
            states = ['PRESTREAM','MODE','ARM','TAKEOFF','HOVER']+['SQUARE']*4+['RETURN','LAND','DONE']
            (p/'result.json').write_text(json.dumps({'state':'DONE','events':[{'to':s} for s in states]}))
            (p/'mission.jsonl').write_text('')
            with self.assertRaisesRegex(AssertionError,'timesync'):
                verify(p)
            self.assertFalse((p/'acceptance.json').exists())
