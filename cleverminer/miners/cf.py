from ..miner_base import guha_miner


class cf_miner(guha_miner):
    # Quantifier names verify() reads: upper-case names are matched case-insensitively, lower-case
    # names exactly as written.
    quantifier_names = {'BASE', 'RELBASE', 'S_UP', 'S_DOWN', 'S_ANY_UP', 'S_ANY_DOWN', 'MAX', 'MIN', 'RELMAX',
                        'RELMAX_LEQ', 'RELMIN', 'RELMIN_LEQ', 'AAD', 'RELRANGE_LEQ',
                        'aad_weights', 'min_step_size', 'min_rel_step_size'}

    def verify(self, cond, trace_cedent=None, traces=None):
        engine = self.engine
        _cond = cond
        base = engine._bitcount(_cond)
        hist = []
        delta=[]
        act=0
        last=0
        way=0
        s_up=0
        s_down=0
        s_any_up=0
        s_any_down=0
        s_up_tmp=0
        s_down_tmp=0
        min_step_size=None
        min_rel_step_size=None
        min_max_rel_diff_leq=None
        if ('min_step_size' in engine.quantifiers):
            min_step_size=engine.quantifiers.get('min_step_size')
        if ('min_rel_step_size' in engine.quantifiers):
            min_rel_step_size=engine.quantifiers.get('min_rel_step_size')
            if min_rel_step_size>=1 and min_rel_step_size<100:
                min_rel_step_size=min_rel_step_size/100
        is_aad_active=0
        aad=0
        aad_weights=[]
        if ('aad_weights' in engine.quantifiers):
            is_aad_active=1
            hist_full=[]
            aad_weights=engine.quantifiers.get('aad_weights')
        dmt=engine.data["dm"][engine.data["varname"].index(engine.kwargs.get('target'))]
        def eval_step_size(act,last):
            res=True
            if (act>last):
                if not(min_step_size is None or act>=last+min_step_size):
                    res=False
                if not(min_rel_step_size is None or act>=last*(1+min_rel_step_size)):
                    res=False
            if (act<last):
                if not(min_step_size is None or act<=last-min_step_size):
                    res=False
                if not(min_rel_step_size is None or act<=last*(1-min_rel_step_size)):
                    res=False
            return res
        for i in range (len(dmt)):
            #first compute next variables
            last=act
            act=engine._bitcount(_cond&dmt[i])
            hist.append(act)
            if i>0:
                if (act>last):
                    if (way==1) and (eval_step_size(act,last)):
                        s_up_tmp+=1
                    else:
                        if eval_step_size(act,last):
                            s_up_tmp=1
                        else:
                            s_up_tmp=0
                    if s_up_tmp>s_up:
                        s_up=s_up_tmp
                    way=1
                    if eval_step_size(act,last):
                        s_any_up+=1
                if (act<last):
                    if (way==-1) and (eval_step_size(act,last)):
                        s_down_tmp+=1
                    else:
                        if eval_step_size(act,last):
                            s_down_tmp = 1
                        else:
                            s_down_tmp = 0
                    if s_down_tmp>s_down:
                        s_down=s_down_tmp
                    way=-1
                    if eval_step_size(act,last):
                        s_any_down += 1
                if (act==last):
                    way=0
                    s_down_tmp=0
                    s_up_tmp=0
            # then compute aad
            if (is_aad_active):
                act_full=engine._bitcount(dmt[i])
                hist_full.append(act_full)

        if (is_aad_active &sum(hist)>0):
            for i in range(len(dmt)):
                if hist_full[i]>0:
                    if hist[i]/sum(hist)>hist_full[i]/sum(hist_full):
                        aad+= aad_weights[i]* ((hist[i]/sum(hist)) / (hist_full[i]/sum(hist_full)) -1)


        res = True
        for q in engine.quantifiers.keys():
            if q.upper()=='BASE':
                res = res and (engine.quantifiers.get(q)<=base)
            if q.upper() == 'RELBASE':
                res = res and (engine.quantifiers.get(q) <= base*1.0/engine.data["rows_count"])
            if q.upper() == 'S_UP':
                res = res and (engine.quantifiers.get(q) <= s_up)
            if q.upper() == 'S_DOWN':
                res = res and (engine.quantifiers.get(q) <= s_down)
            if q.upper() == 'S_ANY_UP':
                res = res and (engine.quantifiers.get(q) <= s_any_up)
            if q.upper() == 'S_ANY_DOWN':
                res = res and (engine.quantifiers.get(q) <= s_any_down)
            if q.upper() == 'MAX':
                res = res and (engine.quantifiers.get(q) <= max(hist))
            if q.upper() == 'MIN':
                res = res and (engine.quantifiers.get(q) <= min(hist))
            if q.upper() == 'RELMAX':
                if sum(hist)>0:
                    res = res and (engine.quantifiers.get(q) <= max(hist)*1.0/sum(hist))
                else:
                    res = False
            if q.upper() == 'RELMAX_LEQ':
                if sum(hist)>0:
                    res = res and (engine.quantifiers.get(q) >= max(hist)*1.0/sum(hist))
                else:
                    res = False
            if q.upper() == 'RELMIN':
                if sum(hist)>0:
                    res = res and (engine.quantifiers.get(q) <= min(hist)*1.0/sum(hist))
                else:
                    res = False
            if q.upper() == 'RELMIN_LEQ':
                if sum(hist) > 0:
                    res = res and (engine.quantifiers.get(q) >= min(hist) * 1.0 / sum(hist))
                else:
                    res = False
            if q.upper() == 'AAD':
                res = res and (engine.quantifiers.get(q) <= aad)
            if q.upper() =='RELRANGE_LEQ':
                relrange_leq=engine.quantifiers.get(q)
                if relrange_leq>=1 and relrange_leq<100:
                    relrange_leq=relrange_leq*1.0/100
                relmin=min(hist)*1.0/sum(hist)
                relmax = max(hist) * 1.0 / sum(hist)
                res = res and (relrange_leq >= relmax-relmin)
        params = {}
        if res==True:
            if engine.verbosity['debug']:
                print("Rule found: base: " + str(base) + ", hist: "+str(hist)+", max: " + str(max(hist)) + ", min: "+str(min(hist))+ ", s_up: "+ str(s_up) + ", s_down: " + str(s_down))
            engine.stats['total_valid'] += 1
            params["base"] = base
            params["rel_base"] = base*1.0/engine.data["rows_count"]
            params["s_up"]=s_up
            params["s_down"] = s_down
            params["s_any_up"] = s_any_up
            params["s_any_down"] = s_any_down
            params["max"]=max(hist)
            params["min"] = min(hist)
            if engine.verbosity['debug']:
                params["rel_max"] = max(hist)*1.0/engine.data["rows_count"]
                params["rel_min"] = min(hist)*1.0/engine.data["rows_count"]
            if sum(hist)>0:
                params["rel_max"] = max(hist)*1.0/sum(hist)
                params["rel_min"] = min(hist)*1.0/sum(hist)
            else:
                params["rel_max"] = 0
                params["rel_min"] = 0
            params["hist"] = hist
            if is_aad_active:
                params["aad"]=aad
                params["hist_full"]=hist_full
                params["rel_hist"]=[a/sum(hist) for a in hist]
                params["rel_hist_full"] = [a/sum(hist_full) for a in hist_full]
        if engine.verbosity['debug']:
            print("Info: base: " + str(base) + ", hist: "+str(hist)+", max: " + str(max(hist)) + ", min: "+str(min(hist))+ ", s_up: "+ str(s_up) + ", s_down: " + str(s_down))
        return res , params

    def initialize(self, kwargs):
        engine = self.engine
        engine.task_actinfo['cedents_to_do']=['cond']
        if kwargs.get('target',None) == None:
            print("ERROR: no target variable defined for CF Miner")
            return False
        targetvar=kwargs.get('target',None)
        engine.profiles['hist_target_entire_dataset_labels'] = engine.data["catnames"][engine.data["varname"].index(engine.kwargs.get('target'))]
        dmt = engine.data["dm"][engine.data["varname"].index(engine.kwargs.get('target'))]

        lst = []
        for i in range(len(dmt)):
            act = engine._bitcount(dmt[i])
            lst.append(act)
        engine.profiles['hist_target_entire_dataset_values']=lst
        if not(engine._check_cedents(['cond'],**kwargs)):
            return False
        if not(kwargs.get('target') in engine.data["varname"]):
            print("ERROR: target parameter is not variable. Please check spelling of variable name in parameter 'target'.")
            return False
        if ("aad" in engine.quantifiers):
            if not("aad_weights" in engine.quantifiers):
                print("ERROR: for aad quantifier you need to specify aad weights.")
                return False
            if not(len(engine.quantifiers.get("aad_weights"))==len(engine.data["dm"][engine.data["varname"].index(engine.kwargs.get('target'))])):
                print("ERROR: aad weights has different number of weights than classes of target variable.")
                return False
        return True

    def can_skip(self, base):
        return self._can_skip_base_relbase(base)

    def format_rule_detail(self, h):
        print("")
        print(f"Rule id : {h['rule_id']}")
        print("")
        addon=""
        if ('aad' in h['params']):
            addon="aad : "+str(h['params']['aad'])
        print(
            f"Base : {'{:5d}'.format(h['params']['base'])}  Relative base : {'{:.3f}'.format(h['params']['rel_base'])}  Steps UP (consecutive) : {'{:5d}'.format(h['params']['s_up'])}  Steps DOWN (consecutive) : {'{:5d}'.format(h['params']['s_down'])}  Steps UP (any) : {'{:5d}'.format(h['params']['s_any_up'])}  Steps DOWN (any) : {'{:5d}'.format(h['params']['s_any_down'])}  Histogram maximum : {'{:5d}'.format(h['params']['max'])}  Histogram minimum : {'{:5d}'.format(h['params']['min'])}  Histogram relative maximum : {'{:.3f}'.format(h['params']['rel_max'])} Histogram relative minimum : {'{:.3f}'.format(h['params']['rel_min'])} {addon}")
        print("")
        print(f"Condition  : {h['cedents_str']['cond']}")
        print("")
        catlst = self.engine.get_category_names(self.engine.result["taskinfo"]["target"])
        print(f"Categories in target variable  {catlst}")
        print(f"Histogram                      {h['params']['hist']}")
        if ('aad' in h['params']):
            print(f"Histogram on full set          {h['params']['hist_full']}")
            print(f"Relative histogram             {h['params']['rel_hist']}")
            print(f"Relative histogram on full set {h['params']['rel_hist_full']}")

    def format_rule_list_header(self):
        return "RULEID BASE  S_UP  S_DOWN Condition"

    def format_rule_list_row(self, h):
        ln = " " + "{:5d}".format(h["params"]["base"]) +" " + "{:5d}".format(h["params"]["s_up"]) + " " + "{:5d}".format(h["params"]["s_down"])
        ln = ln + " " + h["cedents_str"]["cond"]
        return ln

    def get_ruletext(self, h):
        return " " + h["cedents_str"]["cond"]

    def draw(self, rule_id):
        self._draw_cf_uic_chart(rule_id, is_uic=False)

    def get_fourfold(self, h, order=0):
        print("Error: fourfold for CFMiner is not defined")
        return None

    def get_hist(self, h, fullCond=True):
        return h['params']['hist']

    def get_hist_cond(self, h):
        return h['params']['hist']

