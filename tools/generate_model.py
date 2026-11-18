"""Generate self-contained primitive-geometry F450-like SDF from explicit assumptions."""
import argparse
import copy
import hashlib
import json
import math
from pathlib import Path
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]


def properties(c):
    if c['status'] != 'ASSUMED_NOT_MEASURED':
        raise ValueError('This generator has no hardware calibration evidence')
    for k in ('diagonal_motor_distance_m','dry_mass_kg_including_rotors','battery_mass_kg',
              'rotor_mass_kg','inertia_scale','propeller_radius_m','supply_voltage_V',
              'nominal_voltage_V','esc_time_constant_up_s','esc_time_constant_down_s',
              'thrust_coefficient_N_per_rad_s_squared','max_rotor_speed_rad_s_at_nominal_voltage'):
        if not math.isfinite(c[k]) or c[k] <= 0:
            raise ValueError(k)
    if c['payload_mass_kg'] < 0 or not math.isfinite(c['payload_mass_kg']):
        raise ValueError('payload')
    for key in ('battery_position_flu_m','payload_position_flu_m','dry_body_inertia_kgm2'):
        if len(c[key]) != 3 or not all(math.isfinite(v) for v in c[key]): raise ValueError(key)
    principal=c['dry_body_inertia_kgm2']
    if min(principal)<=0 or 2*max(principal)>sum(principal): raise ValueError('dry inertia')
    if not math.isfinite(c['torque_thrust_ratio_m']) or c['torque_thrust_ratio_m']<=0: raise ValueError('moment constant')
    dry = c['dry_mass_kg_including_rotors']-4*c['rotor_mass_kg']
    if dry <= 0: raise ValueError('dry body mass')
    parts = [(dry,[0,0,0],c['dry_body_inertia_kgm2']),
             (c['battery_mass_kg'],c['battery_position_flu_m'],[0.00004,0.00035,0.00038]),
             (c['payload_mass_kg'],c['payload_position_flu_m'],[0,0,0])]
    body_mass = sum(p[0] for p in parts)
    cg = [sum(m*p[i] for m,p,_ in parts)/body_mass for i in range(3)]
    tensor = [[0.0]*3 for _ in range(3)]
    for mass,pos,diag in parts:
        r = [pos[i]-cg[i] for i in range(3)]
        for i in range(3):
            for j in range(3):
                tensor[i][j] += ((diag[i] if i==j else 0) + mass*((sum(x*x for x in r) if i==j else 0)-r[i]*r[j]))*c['inertia_scale']
    diag = [tensor[i][i] for i in range(3)]
    if min(diag)<=0 or max(diag)>sum(diag)-max(diag): raise ValueError('unphysical inertia')
    total = body_mass+4*c['rotor_mass_kg']
    omega = c['max_rotor_speed_rad_s_at_nominal_voltage']*c['supply_voltage_V']/c['nominal_voltage_V']
    thrust = 4*c['thrust_coefficient_N_per_rad_s_squared']*omega**2
    return {'total_mass_kg':total,'body_mass_kg':body_mass,'body_cg_flu_m':cg,
            'body_inertia_tensor_kgm2':tensor,'maximum_rotor_speed_rad_s':omega,
            'static_max_total_thrust_N':thrust,'static_thrust_weight_ratio':thrust/(total*9.80665),
            'hover_rotor_speed_rad_s':math.sqrt(total*9.80665/(4*c['thrust_coefficient_N_per_rad_s_squared']))}


def child(parent, tag, text):
    el=ET.SubElement(parent,tag); el.text=str(text); return el


def geometry(link, name, shape, size, pose='0 0 0 0 0 0', collision=False):
    el=ET.SubElement(link,'collision' if collision else 'visual',name=name)
    child(el,'pose',pose); g=ET.SubElement(ET.SubElement(el,'geometry'),shape)
    if shape=='box': child(g,'size',size)
    else:
        child(g,'radius',size[0]); child(g,'length',size[1])


def generate(c,name,out):
    if not name.startswith('f450_like_') or not all(x.isalnum() or x=='_' for x in name): raise ValueError('model name')
    p=properties(c)
    tree=ET.parse(ROOT/'models/templates/x500_base.sdf'); model=tree.getroot().find('model'); model.set('name',name)
    a=c['diagonal_motor_distance_m']/(2*math.sqrt(2))
    for link in model.findall('link'):
        for elem in list(link):
            if elem.tag in {'visual','collision'}: link.remove(elem)
        inert=link.find('inertial')
        for elem in list(inert): inert.remove(elem)
        if link.get('name')=='base_link':
            child(inert,'mass',p['body_mass_kg']); child(inert,'pose',' '.join(map(str,p['body_cg_flu_m']))+' 0 0 0')
            t=p['body_inertia_tensor_kgm2']; inertia=ET.SubElement(inert,'inertia')
            for key,i,j in [('ixx',0,0),('iyy',1,1),('izz',2,2),('ixy',0,1),('ixz',0,2),('iyz',1,2)]: child(inertia,key,t[i][j])
            geometry(link,'body','box','0.18 0.12 0.10')
            geometry(link,'body_collision','box','0.18 0.12 0.10',collision=True)
            for yaw in [math.pi/4,-math.pi/4]: geometry(link,'arm_'+str(yaw),'box',f"{c['diagonal_motor_distance_m']} 0.02 0.02",f'0 0 0 0 0 {yaw}')
            if c['payload_mass_kg']:
                geometry(link,'payload','box','0.08 0.08 0.06',' '.join(map(str,c['payload_position_flu_m']))+' 0 0 0')
        else:
            i=int(link.get('name').split('_')[1]); x,y=[(a,-a),(-a,a),(a,a),(-a,-a)][i]
            link.find('pose').text=f'{x} {y} 0.06 0 0 0'
            m=c['rotor_mass_kg']; r=c['propeller_radius_m']; child(inert,'mass',m)
            inertia=ET.SubElement(inert,'inertia')
            for k,v in [('ixx',m*r*r/4),('iyy',m*r*r/4),('izz',m*r*r/2)]: child(inertia,k,v)
            geometry(link,'propeller','cylinder',(r,0.003))
    motors=ET.parse(ROOT/'models/templates/x500_motors.sdf').getroot().find('model')
    for plugin in motors.findall('plugin'):
        plugin=copy.deepcopy(plugin)
        for key,val in {'timeConstantUp':c['esc_time_constant_up_s'],'timeConstantDown':c['esc_time_constant_down_s'],
                        'maxRotVelocity':p['maximum_rotor_speed_rad_s'],'motorConstant':c['thrust_coefficient_N_per_rad_s_squared'],
                        'momentConstant':c['torque_thrust_ratio_m']}.items(): plugin.find(key).text=str(val)
        model.append(plugin)
    folder=out/name; folder.mkdir(parents=True,exist_ok=True)
    ET.indent(tree); tree.write(folder/'model.sdf',encoding='utf-8',xml_declaration=True)
    (folder/'model.config').write_text(f'<model><name>{name}</name><version>2</version><sdf version="1.9">model.sdf</sdf><description>ASSUMED F450-like, not calibrated hardware</description></model>')
    manifest={'model':name,'assumptions':c,'derived':p,'sdf_sha256':hashlib.sha256((folder/'model.sdf').read_bytes()).hexdigest()}
    (folder/'parameters.json').write_text(json.dumps(manifest,indent=2))
    return manifest


if __name__=='__main__':
    parser=argparse.ArgumentParser(); parser.add_argument('--config',type=Path,default=ROOT/'config/f450_like.json')
    parser.add_argument('--name',default='f450_like_base'); parser.add_argument('--out',type=Path,default=ROOT/'models/generated')
    args=parser.parse_args(); print(json.dumps(generate(json.loads(args.config.read_text()),args.name,args.out),indent=2))
