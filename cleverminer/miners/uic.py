from ..miner_base import guha_miner


class uic_miner(guha_miner):
    # Quantifier names verify() reads: upper-case names are matched case-insensitively, lower-case
    # names exactly as written.
    quantifier_names = {'BASE', 'RELBASE', 'AAD_SCORE', 'RELEVANT_CAT_BASE', 'RELEVANT_BASE_LIFT', 'aad_weights'}

    def verify(self, cond, trace_cedent=None, traces=None):
        engine = self.engine
        _cond = cond
        v = {}
        ii = 0
        for c in engine.task_actinfo['cedents']:
            v[c['cedent_type']] = c['filter_value']
            ii = ii + 1
        if engine.verbosity['debug']:
            print (c['cedent_type'] + " : " + str(c['filter_value']))
        base = engine._bitcount(_cond)
        hist = []
        act = 0
        is_aad_active = 0
        aad_score = 0
        aad_weights = []
        hist_full = []
        if ('aad_weights' in engine.quantifiers):
            aad_weights = engine.quantifiers.get('aad_weights')
            is_aad_active = 1
        dmt = engine.data["dm"][engine.data["varname"].index(engine.kwargs.get('target'))]
        for i in range(len(dmt)):
            # first compute next variables
            last = act
            act = engine._bitcount(_cond & dmt[i])
            hist.append(act)
            # then compute aad
            act_full = engine._bitcount(v['cond']&dmt[i])
            hist_full.append(act_full)

        relevant_cat_base = 0
        relevant_cat_base_full = 0
        if (is_aad_active & sum(hist) > 0):
            for i in range(len(dmt)):
                if hist_full[i] > 0:
                    if hist[i] / sum(hist) > hist_full[i] / sum(hist_full):
                        aad_score += aad_weights[i] * ((hist[i] / sum(hist)) / (hist_full[i] / sum(hist_full)) - 1)
                if aad_weights[i]>0:
                    relevant_cat_base += hist[i]
                    relevant_cat_base_full += hist_full[i]
        relevant_base_lift = 0
        if sum(hist)>0 and relevant_cat_base_full>0:
            relevant_base_lift = (relevant_cat_base / sum(hist)) / (relevant_cat_base_full/sum(hist_full))
        #by definition, sum(hist_full)>=sum(hist) & relevant_cal_base_full>relevant_cat_base


        res = True
        for q in engine.quantifiers.keys():
            if q.upper() == 'BASE':
                res = res and (engine.quantifiers.get(q) <= base)
            if q.upper() == 'RELBASE':
                res = res and (engine.quantifiers.get(q) <= base * 1.0 / engine.data["rows_count"])
            if q.upper() == 'AAD_SCORE':
                res = res and (engine.quantifiers.get(q) <= aad_score)
            if q.upper() == 'RELEVANT_CAT_BASE':
                res = res and (engine.quantifiers.get(q) <= relevant_cat_base)
            if q.upper() == 'RELEVANT_BASE_LIFT':
                res = res and (engine.quantifiers.get(q) <= relevant_base_lift)
        params = {}
        if res == True:
            engine.stats['total_valid'] += 1
            params["base"] = base
            params["rel_base"] = base * 1.0 / engine.data["rows_count"]
            params["hist"] = hist
            params["aad_score"] = aad_score
            params["hist_cond"] = hist_full
            params["rel_hist"] = [a / sum(hist) for a in hist]
            params["rel_hist_cond"] = [a / sum(hist_full) for a in hist_full]
            params["relevant_base_lift"] = relevant_base_lift
            params["relevant_cat_base"] = relevant_cat_base
            params["relevant_cat_base_full"] = relevant_cat_base_full
        return res, params

    def initialize(self, kwargs):
        engine = self.engine
        if not (engine._check_cedents(['ante'], **kwargs)):
            return False
        _cond = kwargs.get("cond")
        if _cond != None:
            engine.task_actinfo['cedents_to_do'].append('cond')
        else:
            self._default_cond_cedent()
            if engine.verbosity['debug']:
                print(engine.task_actinfo['cedents'][-1]['filter_value'])
        engine.task_actinfo['cedents_to_do'].append('ante')
        if kwargs.get('target',None) == None:
            print("ERROR: no succedent/target variable defined for UIC Miner")
            return False
        if not(kwargs.get('target') in engine.data["varname"]):
            print("ERROR: target parameter is not variable. Please check spelling of variable name in parameter 'target'.")
            return False
        if ("aad_score" in engine.quantifiers):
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
        addon = ""
        if ('aad_score' in h['params']):
            addon = "aad score : " + str(h['params']['aad_score'])
        print(
            f"Base : {'{:5d}'.format(h['params']['base'])}  Relative base : {'{:.3f}'.format(h['params']['rel_base'])}   {addon}")
        print("")
        print(f"Condition  : {h['cedents_str']['cond']}")
        print(f"Antecedent : {h['cedents_str']['ante']}")
        print("")
        print(f"Histogram                                        {h['params']['hist']}")
        if ('aad_score' in h['params']):
            print(f"Histogram on full set with condition             {h['params']['hist_cond']}")
            print(f"Relative histogram                               {h['params']['rel_hist']}")
            print(f"Relative histogram on full set with condition    {h['params']['rel_hist_cond']}")
        catnames=self.engine.result['datalabels']['catnames'][self.engine.result['datalabels']['varname'].index(self.engine.result['taskinfo']['target'])]
        print(" ")
        print("Interpretation:")
        for idx in range(len(catnames)):
          uplift = 0
          if h['params']['rel_hist'][idx]>0:
              uplift = h['params']['rel_hist'][idx]/h['params']['rel_hist_cond'][idx]
          sentence_prefix=''
          if not(h['cedents_str']['cond']=='---'):
              sentence_prefix="For "+h['cedents_str']['cond']+": "

          print(f"    {sentence_prefix}{self.engine.result['taskinfo']['target']}({catnames[idx]}) has occurence {'{:.1%}'.format(h['params']['rel_hist_cond'][idx])}, with antecedent it has occurence {'{:.1%}'.format(h['params']['rel_hist'][idx])}, that is {'{:.3f}'.format(uplift)} times more.")

    def format_rule_list_header(self):
        return "RULEID BASE  AAD_SCORE  Rule"

    def format_rule_list_row(self, h):
        ln = " " + "{:5d}".format(h["params"]["base"]) +" " + "{:.3f}".format(h["params"]["aad_score"])
        ln = ln + "     " + h["cedents_str"]["ante"] + " => " + self.engine.result['taskinfo']['target'] + "(*) | " + h["cedents_str"]["cond"]
        return ln

    def get_ruletext(self, h):
        return "     " + h["cedents_str"]["ante"] + " => " + self.engine.result['taskinfo']['target'] + "(*) | " + h["cedents_str"]["cond"]

    def draw(self, rule_id):
        self._draw_cf_uic_chart(rule_id, is_uic=True)

    def get_fourfold(self, h, order=0):
        print("Unsupported task type for rule details")
        return None

    def get_hist(self, h, fullCond=True):
        res = None
        if fullCond:
            res = h['params']['hist_cond']
        else:
            res = h['params']['hist']
        return res

    def get_hist_cond(self, h):
        return h['params']['hist_cond']

    def get_quantifiers(self, rule):
        print("Unsupported task type for rule details")
        return None

