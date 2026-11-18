"""Create bounded, explicit experiment configurations; install only named generated models."""
import copy
import hashlib
import json
import math
import shutil
from pathlib import Path
from generate_model import generate

ROOT=Path(__file__).resolve().parents[1]
PX4=Path('/opt/f450/PX4-Autopilot')
BOUNDS={'MPC_XY_P':(0.6,1.2),'MPC_XY_VEL_MAX':(0.5,3.0),'MPC_Z_VEL_MAX_UP':(0.5,2.0),
        'MPC_Z_VEL_MAX_DN':(0.5,1.5),'RTL_RETURN_ALT':(3,6),'RTL_DESCEND_ALT':(1,3),'RTL_LAND_DELAY':(0,3)}


def run_parameters(exp, model):
    overrides=exp.get('px4',{})
    for key,value in overrides.items():
        if key not in BOUNDS or not isinstance(value,(int,float)) or not BOUNDS[key][0]<=value<=BOUNDS[key][1]:
            raise ValueError('Out-of-bounds parameter '+key)
    c=model['assumptions']; p=model['derived']; a=c['diagonal_motor_distance_m']/(2*math.sqrt(2))
    params={'SDLOG_MODE':1,'MPC_XY_P':0.95,'MPC_XY_VEL_MAX':1.5,'MPC_Z_VEL_MAX_UP':1.0,'MPC_Z_VEL_MAX_DN':0.7,
            'RTL_RETURN_ALT':5.0,'RTL_DESCEND_ALT':2.0,'RTL_LAND_DELAY':0.0}
    params.update(overrides)
    # Analytic feedforward only; not a measured hover-throttle calibration.
    params['MPC_THR_HOVER']=p['total_mass_kg']*9.80665/(4*c['thrust_coefficient_N_per_rad_s_squared']*1000**2)
    cg=p['body_cg_flu_m']; total=p['total_mass_kg']; bm=p['body_mass_kg']
    cg=[bm*cg[0]/total,bm*cg[1]/total,(bm*cg[2]+4*c['rotor_mass_kg']*0.06)/total]
    for i,(x,y) in enumerate([(a,-a),(-a,a),(a,a),(-a,-a)]):
        params.update({f'CA_ROTOR{i}_PX':x-cg[0],f'CA_ROTOR{i}_PY':-(y-cg[1]),f'CA_ROTOR{i}_PZ':-(0.06-cg[2]),
                       f'CA_ROTOR{i}_KM':c['torque_thrust_ratio_m']*(1 if i<2 else -1)})
    return params


def prepare_run(path,out):
    exp=json.loads(path.read_text()); model=json.loads((ROOT/'models/generated'/exp['model']/'parameters.json').read_text())
    params=run_parameters(exp,model)
    out.mkdir(parents=True,exist_ok=True)
    installed=PX4/'Tools/simulation/gz/models'/exp['model']/'model.sdf'
    if installed.exists():
        digest=hashlib.sha256(installed.read_bytes()).hexdigest()
        if digest!=model['sdf_sha256']: raise ValueError('Installed SDF differs from manifest')
        shutil.copy2(installed,out/'installed-model.sdf')
        (out/'installed-model-sha256.txt').write_text(digest+'\n')
    shutil.copy2(path,out/'experiment.json'); shutil.copy2(ROOT/'models/generated'/exp['model']/'parameters.json',out/'model-parameters.json')
    (out/'requested-px4-parameters.json').write_text(json.dumps(params,indent=2))
    (out/'experiment-parameters.sh').write_text('\n'.join(f'param set {key} {value:.9g} || exit 1' for key,value in params.items())+'\nparam show -a > "$F450_RUN_DIR/all-parameters.txt"\n')
    snapshot(out)


def snapshot(out):
    hashes={}
    sources=list((ROOT/'src/f450_mission/f450_mission').glob('*.py'))+list((ROOT/'scripts').glob('*.sh'))+list((ROOT/'src/f450_interfaces/msg').glob('*.msg'))
    sources += [ROOT/'tools/prepare_experiments.py',ROOT/'tools/generate_model.py']
    for p in sources:
        relative=p.relative_to(ROOT); target=out/'source-snapshot'/relative
        target.parent.mkdir(parents=True,exist_ok=True); shutil.copy2(p,target)
        hashes[str(relative)]=hashlib.sha256(p.read_bytes()).hexdigest()
    (out/'source-sha256.json').write_text(json.dumps(hashes,indent=2))


def main():
    base=json.loads((ROOT/'config/f450_like.json').read_text())
    variants={'base':{},'payload':{'payload_mass_kg':0.25},'heavy':{'dry_mass_kg_including_rotors':1.30},
              'inertia':{'inertia_scale':1.4},'cg':{'payload_mass_kg':0.2,'payload_position_flu_m':[0.04,0.02,0.06]},
              'esc_slow':{'esc_time_constant_up_s':0.08,'esc_time_constant_down_s':0.12},'voltage_low':{'supply_voltage_V':12.0}}
    manifests={}
    for name,changes in variants.items():
        c=copy.deepcopy(base); c.update(changes); model='f450_like_'+name
        manifests[name]=generate(c,model,ROOT/'models/generated')
        if Path('/etc/f450-isolated').exists():
            shutil.copytree(ROOT/'models/generated'/model,PX4/'Tools/simulation/gz/models'/model,dirs_exist_ok=True)
    experiments=[]
    def add(name,repeats=1,variant='base',fault='',mission=None,px4=None,task='square'):
        for rep in range(1,repeats+1):
            experiments.append({'id':f'{name}_r{rep:02}','model':'f450_like_'+variant,'fault':fault,
                'mission':mission or {},'px4':px4 or {},'task':task,'replicate':rep,'seed':100+rep,'seed_applied':False,
                'scope':'ASSUMED F450-like SITL, not measured hardware'})
    add('nominal',3); add('takeoff',2,task='takeoff')
    for variant in ('payload','heavy','inertia','cg','esc_slow','voltage_low'): add(variant,2,variant=variant)
    add('altitude_5_speed_1',2,mission={'altitude':5.0},px4={'MPC_XY_VEL_MAX':1.0})
    add('altitude_2_speed_2',2,mission={'altitude':2.0},px4={'MPC_XY_VEL_MAX':2.0})
    add('vision_target',2,mission={'visit_target':True})
    add('gateway_exit',fault='gateway_exit',mission={'visit_target':True})
    add('disturbance',2,fault='disturbance')
    for fault in ('telemetry_delay','telemetry_loss','position_invalid','estimator_reset','cancel','route_breach',
                  'return_telemetry_loss','land_command_drop','battery_low','mode_reject','coordinate_error','target_jump','vision_loss','gps_loss',
                  'heartbeat_burst','heartbeat_loss','agent_restart','node_exit'):
        add(fault,2 if fault in ('heartbeat_loss','agent_restart','node_exit') else 1,fault=fault,
            mission={'visit_target':True} if fault in ('coordinate_error','target_jump','vision_loss','return_telemetry_loss') else ({'stage_timeout_s':10.0} if fault=='mode_reject' else {}))
    for p in (0.75,1.15):
        for variant in ('base','payload'): add(f'tune_p{p}_{variant}',2,variant=variant,px4={'MPC_XY_P':p})
    folder=ROOT/'config/experiments'; folder.mkdir(parents=True,exist_ok=True)
    for exp in experiments: (folder/(exp['id']+'.json')).write_text(json.dumps(exp,indent=2))
    (ROOT/'config/experiment-matrix.json').write_text(json.dumps(experiments,indent=2))
    (ROOT/'models/sensitivity.json').write_text(json.dumps({k:v['derived'] for k,v in manifests.items()},indent=2))
    print(f'Prepared {len(experiments)} experiments and {len(manifests)} assumed models')

if __name__=='__main__':
    import sys
    if len(sys.argv)==3: prepare_run(Path(sys.argv[1]),Path(sys.argv[2]))
    else: main()
