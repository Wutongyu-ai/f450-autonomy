import unittest
from analyze_v2 import acceptance

class EvidenceTests(unittest.TestCase):
    def audit(self,**kw):
        a=dict(armed=True,offboard=True,airborne=True,final_disarmed=True,final_landed=True,
               failsafe=True,native_land_before_external_land=True,nav_states=[14,18],span_m={'x':4,'y':4})
        a.update(kw); return a
    def test_no_log_not_success(self):
        self.assertFalse(acceptance({}, {'state':'DONE'},{'safe_state':True},[],[],'')['passed'])
    def test_external_land_cannot_mask_native_protection(self):
        a=acceptance({'fault':'heartbeat_loss'},{},{'safe_state':True},[self.audit(native_land_before_external_land=False)],
                     [{'type':'fault','name':'heartbeat_loss'}],'')
        self.assertFalse(a['passed'])
    def test_expected_abort_is_safe_test_success(self):
        a=acceptance({'fault':'cancel'},{'state':'FAILED'},{'safe_state':True},[self.audit()],
                     [{'type':'fault','name':'cancel'}],'')
        self.assertTrue(a['passed'])
    def test_fake_square_rejected(self):
        a=acceptance({}, {'state':'DONE'},{'safe_state':True},[self.audit(span_m={'x':0,'y':0})],[],'')
        self.assertFalse(a['passed'])
    def test_unsupported_gps_not_pass(self):
        a=acceptance({'fault':'gps_loss'},{'state':'FAILED'},{'safe_state':True},[self.audit()],
                     [{'type':'fault','name':'gps_loss'}],'Failure injection disabled')
        self.assertFalse(a['passed'])
        self.assertFalse(a['checks']['native_injection_supported'])
        self.assertFalse(a['checks']['gps_fix_lost_in_ulog'])
