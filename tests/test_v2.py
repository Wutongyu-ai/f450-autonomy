import copy
import json
import math
from pathlib import Path
import tempfile
import unittest
import xml.etree.ElementTree as ET
from generate_model import properties, generate
from prepare_experiments import run_parameters
from f450_mission.vision import TargetFilter, tracking_healthy
from f450_mission.battery import Battery

ROOT=Path(__file__).resolve().parents[1]

class ModelTests(unittest.TestCase):
    def setUp(self): self.c=json.loads((ROOT/'config/f450_like.json').read_text())
    def test_mass_conservation(self):
        self.assertAlmostEqual(properties(self.c)['total_mass_kg'],1.4)
        self.c['payload_mass_kg']=.25
        self.assertAlmostEqual(properties(self.c)['total_mass_kg'],1.65)
    def test_parallel_axis_and_offset(self):
        p=properties(self.c); self.c.update(payload_mass_kg=.2,payload_position_flu_m=[.04,.02,.06]); q=properties(self.c)
        self.assertGreater(q['body_cg_flu_m'][0],0)
        self.assertNotEqual(q['body_inertia_tensor_kgm2'][0][1],0)
        self.assertGreater(q['body_inertia_tensor_kgm2'][2][2],p['body_inertia_tensor_kgm2'][2][2])
    def test_voltage_squared_thrust_limit(self):
        p=properties(self.c); self.c['supply_voltage_V']/=2; q=properties(self.c)
        self.assertAlmostEqual(q['static_max_total_thrust_N']/p['static_max_total_thrust_N'],.25)
    def test_invalid_physical_parameters(self):
        for key,value in [('payload_mass_kg',-1),('dry_body_inertia_kgm2',[1,1,4]),('battery_position_flu_m',[float('nan'),0,0]),('rotor_mass_kg',1)]:
            c=copy.deepcopy(self.c); c[key]=value
            with self.subTest(key=key),self.assertRaises(ValueError): properties(c)
    def test_rotor_layout_and_allocation_frames(self):
        with tempfile.TemporaryDirectory() as d:
            m=generate(self.c,'f450_like_test',Path(d)); params=run_parameters({},m)
            model=ET.parse(Path(d)/'f450_like_test/model.sdf').getroot().find('model')
            for i in range(4):
                xyz=list(map(float,model.find(f"link[@name='rotor_{i}']/pose").text.split()[:3]))
                self.assertAlmostEqual(params[f'CA_ROTOR{i}_PY'],-xyz[1])
            self.assertEqual(len(model.findall('plugin')),4)
            self.assertAlmostEqual(sum(float(x.find('inertial/mass').text) for x in model.findall('link')),1.4)
    def test_parameter_search_boundaries(self):
        m={'assumptions':self.c,'derived':properties(self.c)}
        for bad in ({'COM_ARM_AUTH_REQ':0},{'MPC_XY_P':1.21},{'MPC_XY_P':float('nan')}):
            with self.assertRaises(ValueError): run_parameters({'px4':bad},m)

class VisionTests(unittest.TestCase):
    def test_gateway_watchdog(self):
        self.assertTrue(tracking_healthy('TRACKING',1,1.1))
        for state,stamp,now in [('LOST',1,1.1),('CONFIRMING',1,1.1),('TRACKING',1,1.7),('TRACKING',2,1),('TRACKING',float('-inf'),1)]:
            self.assertFalse(tracking_healthy(state,stamp,now))
    def test_filter_configuration_rejects_invalid_thresholds(self):
        for kw in ({'confidence':1.1},{'max_age':0},{'lost_after':float('nan')},{'max_jump':-1},{'confirmations':0},{'confirmations':1.5}):
            with self.assertRaises(ValueError): TargetFilter(**kw)
    def detection(self,f,t,**kw):
        args=dict(p=(1,2,3),frame='map',stamp=t,clock=t,receipt=t,confidence=.9,track=1,tracking=1); args.update(kw)
        return f.update(**args)
    def test_confirmation_loss_reacquisition(self):
        f=TargetFilter()
        self.assertFalse(self.detection(f,1)); self.assertFalse(self.detection(f,1.1)); self.assertTrue(self.detection(f,1.2))
        self.assertEqual(f.state(1.3),'TRACKING'); self.assertEqual(f.state(2),'LOST')
        self.assertFalse(self.detection(f,2.1)); self.assertEqual(f.state(2.1),'CONFIRMING')
    def test_frame_timestamp_confidence_rejection(self):
        for kw in ({'frame':'camera_optical'},{'stamp':0},{'stamp':2},{'confidence':.69},{'confidence':1.1},{'p':(1,float('nan'),3)}):
            with self.subTest(kw=kw): self.assertFalse(self.detection(TargetFilter(),1,**kw))
    def test_replay_jump_and_explicit_loss(self):
        f=TargetFilter(); self.detection(f,1)
        self.assertFalse(self.detection(f,1)); self.assertEqual(f.reason,'nonmonotonic timestamp')
        self.assertFalse(self.detection(f,1.1,p=(10,2,3))); self.assertEqual(f.last,(1,2,3))
        self.detection(f,1.2,tracking=2); self.assertEqual(f.state(1.2),'LOST')
    def test_new_track_requires_confirmation(self):
        f=TargetFilter()
        for t in (1,1.1,1.2): self.detection(f,t)
        self.assertFalse(self.detection(f,1.3,track=2)); self.assertEqual(f.state(1.3),'CONFIRMING')
    def test_malformed_input_and_backward_clock(self):
        for p in (None,(),(1,2),('x',2,3)):
            self.assertFalse(self.detection(TargetFilter(),1,p=p))
        f=TargetFilter(); self.detection(f,1); self.assertEqual(f.state(.5),'LOST')

class BatteryTests(unittest.TestCase):
    def test_charge_integration_and_sag(self):
        b=Battery(); unloaded=b.step(0,0); loaded=b.step(10,0)
        self.assertAlmostEqual(unloaded-loaded,.6)
        b.step(4,1800); self.assertAlmostEqual(b.soc,.5)
    def test_bounds(self):
        b=Battery(); b.step(100,3600); self.assertEqual(b.soc,0)
        with self.assertRaises(ValueError): b.step(-1,1)
        with self.assertRaises(ValueError): Battery(capacity_ah=0)
