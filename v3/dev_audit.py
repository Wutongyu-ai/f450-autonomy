from suite import ROOT,inventory,inspect,write
frozen_candidate=inventory()
for folder in sorted((ROOT/'evidence/development').iterdir()):
    if folder.is_dir():
        case=folder.name.split('-')[1]
        try: result=inspect(folder,case,int((folder/'process-exit-code.txt').read_text()),frozen_candidate)
        except Exception as exc: result={'pass':False,'error':repr(exc)}
        write(folder/'development-audit.json',result)
        print(case,result)
