from ..miner_base import guha_miner
import matplotlib.pyplot as plt
import seaborn as sns
import numpy as np
from textwrap import wrap


class fourft_miner(guha_miner):
    # Quantifier names verify() reads: upper-case names are matched case-insensitively, lower-case
    # names exactly as written.
    quantifier_names = {'BASE', 'RELBASE', 'PIM', 'CONF', 'AAD', 'BAD', 'DBLPIM', 'EQUIV', 'LAMBDA', 'FN'}

    def verify(self, cond, trace_cedent=None, traces=None):
        engine = self.engine
        _cond = cond
        _trace_cedent = trace_cedent
        _traces = traces
        v = {}
        ii = 0
        for c in engine.task_actinfo['cedents']:
            v[c['cedent_type']] = c['filter_value']
            ii = ii + 1
        #for a,b,c,d calculation, we should have ALL information in integer (1 << (rows_count+1) ADDED to be able to do safe negations
        trail = 1 << engine.data["rows_count"]
        _ante_cond = v['ante'] & v['cond']
        _n_succ = ~(trail | v['succ'])
        _n_ante = ~(trail | v['ante'])
        a = engine._bitcount(_ante_cond & v['succ'])
        base = a
        pim = 0
        if base>0:
            pim = base * 1.0 / engine._bitcount(_ante_cond)
        b = engine._bitcount(_ante_cond & _n_succ)
        c = engine._bitcount(_n_ante & v['succ'] & v['cond'])
        d = engine._bitcount(_n_ante & _n_succ & v['cond'])
        aad = 0
        lift = 0
        if (a + b) * (a + c) > 0:
            aad = a * (a + b + c + d) / (a + b) / (a + c) - 1
            lift = aad + 1
        else:
            aad = None
            lift = None
        bad = 0
        if (a + b) * (a + c) > 0:
            bad = 1 - a * (a + b + c + d) / (a + b) / (a + c)
        else:
            bad = None
        res = True
        for q in engine.quantifiers.keys():
            if q.upper() =='BASE':
                res = res and (engine.quantifiers.get(q)<=base)
            if q.upper() == 'RELBASE':
                res = res and (engine.quantifiers.get(q) <= base*1.0/engine.data["rows_count"])
            if (q.upper() == 'PIM') or (q.upper() == 'CONF'):
                res = res and (engine.quantifiers.get(q) <= pim)
            if q.upper() == 'AAD':
                if aad != None:
                    res = res and (engine.quantifiers.get(q) <= aad)
                else:
                    res = False
            if q.upper() == 'BAD':
                if bad !=None:
                    res = res and (engine.quantifiers.get(q) <= bad)
                else:
                    res = False
            if q.upper() == 'DBLPIM': #founded equivatence
                if a+b+c >0:
                    quant = engine.quantifiers.get(q)
                    res = res and ( quant <= a/(a+b+c))
                else:
                    res = False
            if q.upper() == 'EQUIV': #founded equivatence
                if a+b+c+d >0:
                    quant = engine.quantifiers.get(q)
                    res = res and ( quant <= (a+d)/(a+b+c+d))
                else:
                    res = False
            if q.upper() == 'LAMBDA' or q.upper() == 'FN':
                fn = engine.quantifiers.get(q)
                ff = [a,b,c,d]
                argcnt=fn.__code__.co_argcount
                #res = res and fn(ff)
                if argcnt == 1:
                    res = res and fn(ff)
                elif argcnt == 2:
                    dd={}
                    datalabels = {}
                    datalabels["varname"] = engine.data["varname"]
                    datalabels["catnames"] = engine.data["catnames"]
                    dd['datalabels']=datalabels
                    dd['trace_cedent']=_trace_cedent
                    dd['traces'] = _traces
                    res = res and fn(ff, dd)
                else:
                    print(f"Unsupported number of arguments for lambda function ({argcnt} for procedure SD4ft-Miner")
            params = {}
        if res==True:
            engine.stats['total_valid'] += 1
            params["base"] = base
            params["rel_base"] = base*1.0/engine.data["rows_count"]
            params["conf"]=pim
            params["aad"]=aad
            params["bad"]=bad
            params["fourfold"] = [a,b,c,d]
        return res , params

    def format_rule_detail(self, h):
        print("")
        print(f"Rule id : {h['rule_id']}")
        print("")
        print(f"Base : {'{:5d}'.format(h['params']['base'])}  Relative base : {'{:.3f}'.format(h['params']['rel_base'])}  CONF : {'{:.3f}'.format(h['params']['conf'])}  AAD : {'{:+.3f}'.format(h['params']['aad'])}  BAD : {'{:+.3f}'.format(h['params']['bad'])}")
        print("")
        print("Cedents:")
        print(f"  antecedent : {h['cedents_str']['ante']}")
        print(f"  succcedent : {h['cedents_str']['succ']}")
        print(f"  condition  : {h['cedents_str']['cond']}")
        print("")
        print("Fourfold table")
        print(f"    |  S  |  ¬S |")
        print(f"----|-----|-----|")
        print(f" A  |{'{:5d}'.format(h['params']['fourfold'][0])}|{'{:5d}'.format(h['params']['fourfold'][1])}|")
        print(f"----|-----|-----|")
        print(f"¬A  |{'{:5d}'.format(h['params']['fourfold'][2])}|{'{:5d}'.format(h['params']['fourfold'][3])}|")
        print(f"----|-----|-----|")

    def format_rule_list_header(self):
        return "RULEID BASE  CONF  AAD    Rule"

    def format_rule_list_row(self, h):
        if self.engine.verbosity['debug']:
           print(f"{h['params']}")
        ln = " " + "{:5d}".format(h["params"]["base"]) +" " + "{:.3f}".format(h["params"]["conf"]) + " " + "{:+.3f}".format(h["params"]["aad"])
        ln = ln + " " + h["cedents_str"]["ante"] + " => " + h["cedents_str"]["succ"] + " | " + h["cedents_str"]["cond"]
        return ln

    def get_ruletext(self, h):
        return " " + h["cedents_str"]["ante"] + " => " + h["cedents_str"]["succ"] + " | " + h["cedents_str"]["cond"]

    def draw(self, rule_id):
        fig, sc = plt.subplots(2, 2)
        catnames = ['S', 'not S']
        antenames = ['A', 'not A']
        fft = self.engine.get_fourfold(rule_id)

        dataA = [fft[0], fft[1]]
        dataNotA = [fft[2], fft[3]]
        dataF = [fft[0] + fft[2], fft[1] + fft[3]]
        sc[0, 0] = sns.barplot(ax=sc[0, 0], x=catnames, y=dataA, color='lightsteelblue')

        self._annotate_chart(sc[0, 0], fft[0] + fft[1])

        sc[0, 1] = sns.barplot(ax=sc[0, 1], x=catnames, y=dataF, color="gray", edgecolor="black")

        self._annotate_chart(sc[0, 1], sum(fft))

        sc[0, 0].set(xlabel=None, ylabel='Count')
        sc[0, 1].set(xlabel=None, ylabel='Count')

        colorheatmapB = sns.color_palette("Blues", as_cmap=True)
        colorheatmapG = sns.color_palette("Greys", as_cmap=True)

        sc[1, 0] = sns.heatmap(ax=sc[1, 0], data=[dataA, dataNotA], xticklabels=catnames,
                               yticklabels=antenames,
                               annot=True, cbar=False, fmt=".0f", cmap=colorheatmapB)

        sc[1, 0].set(xlabel=None, ylabel='Count')

        sc[1, 1] = sns.heatmap(ax=sc[1, 1], data=np.asarray([dataF]), xticklabels=catnames,
                               yticklabels=False,
                               annot=True, cbar=False, fmt=".0f", cmap=colorheatmapG)

        sc[1, 1].set(xlabel=None, ylabel='Count')

        title0 = self.engine.result["rules"][rule_id - 1]['cedents_str']['ante']
        sc[0, 0].set(title="\n".join(wrap(title0, 30)))
        sc[0, 1].set(title='Entire dataset')

        cedents = self.engine.result["rules"][rule_id - 1]['cedents_str']
        fig.suptitle(
            "Antecedent : " + cedents['ante'] + "\nSuccedent : " + cedents['succ'] + "\nCondition : " +
            cedents[
                'cond'], x=0, ha='left', size='small')
        fig.tight_layout()

    def get_fourfold(self, h, order=0):
        return h['params']['fourfold']

    def get_hist(self, h, fullCond=True):
        print("Error: 4ft-Miner has no histogram")
        return None

    def get_hist_cond(self, h):
        print("Error: 4ft-Miner has no histogram")
        return None

    def initialize(self, kwargs):
        engine = self.engine
        if not(engine._check_cedents(['ante','succ'],**kwargs)):
            return False
        _cond=kwargs.get("cond")
        if _cond != None:
            engine.task_actinfo['cedents_to_do'].append('cond')
        else:
            self._default_cond_cedent()
        engine.task_actinfo['cedents_to_do'].append('ante')
        engine.task_actinfo['cedents_to_do'].append('succ')
        return True

    def can_skip(self, base):
        return self._can_skip_base_relbase(base)

