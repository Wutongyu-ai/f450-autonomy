from pathlib import Path
import json
root=Path(__file__).resolve().parents[1]
for name,model,mission,fault in [
 ('image','base',{'visit_target':True},''),('low','payload',{},''),
 ('origin','base',{},'origin_shift'),('soak','base',{'hover_s':150.,'stage_timeout_s':190.,'total_timeout_s':230.},'')]:
    exp={'id':name,'model':'f450_like_v3_'+model,'task':'square','mission':mission,'fault':fault,'px4':{}}
    (root/'config/experiments'/('v3_'+name+'.json')).write_text(json.dumps(exp,indent=2))
