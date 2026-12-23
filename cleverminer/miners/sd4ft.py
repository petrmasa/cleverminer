from ..miner_base import guha_miner
import matplotlib.pyplot as plt
import seaborn as sns
from textwrap import wrap


class sd4ft_miner(guha_miner):
    # Quantifier names verify() reads: upper-case names are matched case-insensitively, lower-case
    # names exactly as written.
    quantifier_names = {'FRSTBASE', 'BASE1', 'SCNDBASE', 'BASE2', 'FRSTRELBASE', 'RELBASE1', 'SCNDRELBASE', 'RELBASE2',
                        'FRSTPIM', 'PIM1', 'FRSTCONF', 'CONF1', 'SCNDPIM', 'PIM2', 'SCNDCONF', 'CONF2',
                        'DELTAPIM', 'DELTACONF', 'RATIOPIM', 'RATIOCONF', 'RATIOPIM_LEQ', 'RATIOCONF_LEQ',
                        'LAMBDA', 'FN'}

    def verify(self, cond, trace_cedent=None, traces=None):
        engine = self.engine
        _cond = cond
        v = {}
        ii = 0
        for c in engine.task_actinfo['cedents']:
            v[c['cedent_type']] = c['filter_value']
            ii = ii + 1
        base1 = engine._bitcount(v['ante'] & v['succ'] & v['cond'] & v['frst'])
        base2 = engine._bitcount(v['ante'] & v['succ'] & v['cond'] & v['scnd'])
        pim = None
        pim1 = 0
        pim2 = 0
        if base1 > 0:
            pim1 = engine._bitcount(v['ante'] & v['succ'] & v['cond']& v['frst']) * 1.0 / engine._bitcount(v['ante'] & v['cond']& v['frst'])
        if base2 > 0:
            pim2 = engine._bitcount(v['ante'] & v['succ'] & v['cond']& v['scnd']) * 1.0 / engine._bitcount(v['ante'] & v['cond']& v['scnd'])
        # for a,b,c,d calculation, we should have ALL information in integer (1 << (rows_count+1) ADDED to be able to do safe negations
        trail = 1 << engine.data["rows_count"]
        a1 = engine._bitcount(v['ante'] & v['succ'] & v['cond']& v['frst'])
        b1 = engine._bitcount(v['ante'] & ~(trail | v['succ']) & v['cond']& v['frst'])
        c1 = engine._bitcount(~(trail | v['ante']) & v['succ'] & v['cond']& v['frst'])
        d1 = engine._bitcount(~(trail | v['ante']) & ~(trail | v['succ']) & v['cond']& v['frst'])
        a2 = engine._bitcount(v['ante'] & v['succ'] & v['cond']& v['scnd'])
        b2 = engine._bitcount(v['ante'] & ~(trail | v['succ']) & v['cond']& v['scnd'])
        c2 = engine._bitcount(~(trail | v['ante']) & v['succ'] & v['cond']& v['scnd'])
        d2 = engine._bitcount(~(trail | v['ante']) & ~(trail | v['succ']) & v['cond']& v['scnd'])
        res = True
        for q in engine.quantifiers.keys():
            if (q.upper() == 'FRSTBASE') | (q.upper() == 'BASE1'):
                res = res and (engine.quantifiers.get(q) <= base1)
            if (q.upper() == 'SCNDBASE') | (q.upper() == 'BASE2'):
                res = res and (engine.quantifiers.get(q) <= base2)
            if (q.upper() == 'FRSTRELBASE') | (q.upper() == 'RELBASE1'):
                res = res and (engine.quantifiers.get(q) <= base1 * 1.0 / engine.data["rows_count"])
            if (q.upper() == 'SCNDRELBASE') | (q.upper() == 'RELBASE2'):
                res = res and (engine.quantifiers.get(q) <= base2 * 1.0 / engine.data["rows_count"])
            if (q.upper() == 'FRSTPIM') | (q.upper() == 'PIM1') | (q.upper()=='FRSTCONF') | (q.upper()=='CONF1'):
                res = res and (engine.quantifiers.get(q) <= pim1)
            if (q.upper() == 'SCNDPIM') | (q.upper() == 'PIM2') | (q.upper()=='SCNDCONF') | (q.upper()=='CONF2'):
                res = res and (engine.quantifiers.get(q) <= pim2)
            if (q.upper() == 'DELTAPIM') | (q.upper() == 'DELTACONF'):
                res = res and (engine.quantifiers.get(q) <= pim1 - pim2)
            if (q.upper() == 'RATIOPIM') | (q.upper() == 'RATIOCONF') :
                if (pim2>0):
                    res = res and (engine.quantifiers.get(q) <= pim1*1.0 / pim2)
                else:
                    res = False
            if (q.upper() == 'RATIOPIM_LEQ') | (q.upper() == 'RATIOCONF_LEQ'):
                if (pim2 > 0):
                    res = res and (engine.quantifiers.get(q) >= pim1 * 1.0 / pim2)
                else:
                    res = False
            if q.upper() == 'LAMBDA' or q.upper() == 'FN':
                fn = engine.quantifiers.get(q)
                argcnt=fn.func_code.co_argcount
                ff1 = [a1, b1, c1, d1]
                ff2 = [a2, b2, c2, d2]
                if argcnt==2:
                    res = res and fn(ff1,ff2)
                elif argcnt==3:
                    res = res and fn(ff1,ff2,None)
                else:
                    print(f"Unsupported number of arguments for lambda function ({argcnt} for procedure SD4ft-Miner")
        params = {}
        if res == True:
            engine.stats['total_valid'] += 1
            params["base1"] = base1
            params["base2"] = base2
            params["rel_base1"] = base1 * 1.0 / engine.data["rows_count"]
            params["rel_base2"] = base2 * 1.0 / engine.data["rows_count"]
            params["conf1"] = pim1
            params["conf2"] = pim2
            params["deltaconf"] = pim1 - pim2
            if (pim2>0):
                params["ratioconf"] = pim1*1.0 / pim2
            else:
                params["ratioconf"] = None
            params["fourfold1"] = [a1, b1, c1, d1]
            params["fourfold2"] = [a2, b2, c2, d2]
        return res, params

    def initialize(self, kwargs):
        # optional cedents MUST go first in code (workarounded: it is considered as done / appended to list of processed cedents)
        # going second mean that first real cedent will not apply and second optional will be missing
        engine = self.engine
        if not(engine._check_cedents(['ante','succ','frst','scnd'],**kwargs)):
            return False
        _cond = kwargs.get("cond")
        if _cond != None:
            engine.task_actinfo['cedents_to_do'].append('cond')
        else:
            self._default_cond_cedent()
        engine.task_actinfo['cedents_to_do'].append('frst')
        engine.task_actinfo['cedents_to_do'].append('scnd')
        engine.task_actinfo['cedents_to_do'].append('ante')
        engine.task_actinfo['cedents_to_do'].append('succ')
        return True

    def can_skip(self, base):
        engine = self.engine
        if engine._opt_base1 is not None and engine._opt_base2 is not None:
            if max(engine._opt_base1, engine._opt_base2) > base:
                return True
        if engine._opt_relbase1 is not None and engine._opt_relbase2 is not None:
            if max(engine._opt_relbase1, engine._opt_relbase2) > base / engine.data["rows_count"]:
                return True
        return False

    def format_rule_detail(self, h):
        print("")
        print(f"Rule id : {h['rule_id']}")
        print("")
        print(f"Base1 : {'{:5d}'.format(h['params']['base1'])} Base2 : {'{:5d}'.format(h['params']['base2'])}  Relative base 1 : {'{:.3f}'.format(h['params']['rel_base1'])} Relative base 2 : {'{:.3f}'.format(h['params']['rel_base2'])} CONF1 : {'{:.3f}'.format(h['params']['conf1'])}  CONF2 : {'{:+.3f}'.format(h['params']['conf2'])}  Delta Conf : {'{:+.3f}'.format(h['params']['deltaconf'])} Ratio Conf : {'{:+.3f}'.format(h['params']['ratioconf'])}")
        print("")
        print("Cedents:")
        print(f"  antecedent : {h['cedents_str']['ante']}")
        print(f"  succcedent : {h['cedents_str']['succ']}")
        print(f"  condition  : {h['cedents_str']['cond']}")
        print(f"  first set  : {h['cedents_str']['frst']}")
        print(f"  second set : {h['cedents_str']['scnd']}")
        print("")
        print("Fourfold tables:")
        print(f"FRST|  S  |  ¬S |  SCND|  S  |  ¬S |");
        print(f"----|-----|-----|  ----|-----|-----| ")
        print(f" A  |{'{:5d}'.format(h['params']['fourfold1'][0])}|{'{:5d}'.format(h['params']['fourfold1'][1])}|   A  |{'{:5d}'.format(h['params']['fourfold2'][0])}|{'{:5d}'.format(h['params']['fourfold2'][1])}|")
        print(f"----|-----|-----|  ----|-----|-----|")
        print(f"¬A  |{'{:5d}'.format(h['params']['fourfold1'][2])}|{'{:5d}'.format(h['params']['fourfold1'][3])}|  ¬A  |{'{:5d}'.format(h['params']['fourfold2'][2])}|{'{:5d}'.format(h['params']['fourfold2'][3])}|")
        print(f"----|-----|-----|  ----|-----|-----|")

    def format_rule_list_header(self):
        return "RULEID BASE1 BASE2 RatioConf DeltaConf Rule"

    def format_rule_list_row(self, h):
        ln = " " + "{:5d}".format(h["params"]["base1"]) + " "+ "{:5d}".format(h["params"]["base2"]) +"    " + "{:.3f}".format(h["params"]["ratioconf"]) + "    " + "{:+.3f}".format(h["params"]["deltaconf"])
        ln = ln + "  " + h["cedents_str"]["ante"] + " => " + h["cedents_str"]["succ"]  +" | " + h["cedents_str"]["cond"] + " : " + h["cedents_str"]["frst"] + " x " + h["cedents_str"]["scnd"]
        return ln

    def get_ruletext(self, h):
        return "  " + h["cedents_str"]["ante"] + " => " + h["cedents_str"]["succ"] + " | " + h["cedents_str"]["cond"] + " : " + h["cedents_str"]["frst"] + " x " + h["cedents_str"]["scnd"]

    def draw(self, rule_id):
        fig, sc = plt.subplots(2, 2)
        catnames = ['S', 'not S']
        antenames = ['A', 'not A']

        fft1 = self.engine.get_fourfold(rule_id, order=1)
        fft2 = self.engine.get_fourfold(rule_id, order=2)

        dataA1 = [fft1[0], fft1[1]]
        dataNotA1 = [fft1[2], fft1[3]]
        dataF1 = [fft1[0] + fft1[2], fft1[1] + fft1[3]]
        dataA2 = [fft2[0], fft2[1]]
        dataNotA2 = [fft2[2], fft2[3]]
        dataF2 = [fft2[0] + fft2[2], fft2[1] + fft2[3]]
        sc[0, 0] = sns.barplot(ax=sc[0, 0], x=catnames, y=dataA1, color='orange')

        self._annotate_chart(sc[0, 0], fft1[0] + fft1[1])

        sc[0, 1] = sns.barplot(ax=sc[0, 1], x=catnames, y=dataA2, color="green")

        self._annotate_chart(sc[0, 1], fft2[0] + fft2[1])

        sc[0, 0].set(xlabel=None, ylabel='Count')
        sc[0, 1].set(xlabel=None, ylabel='Count')

        colorheatmapB = sns.color_palette("Oranges", as_cmap=True)
        colorheatmapG = sns.color_palette("Greens", as_cmap=True)

        sc[1, 0] = sns.heatmap(ax=sc[1, 0], data=[dataA1, dataNotA1], xticklabels=catnames,
                               yticklabels=antenames, annot=True, cbar=False, fmt=".0f", cmap=colorheatmapB)

        sc[1, 0].set(xlabel=None, ylabel='Count')

        sc[1, 1] = sns.heatmap(ax=sc[1, 1], data=[dataA2, dataNotA2], xticklabels=catnames,
                               yticklabels=False,
                               annot=True, cbar=False, fmt=".0f", cmap=colorheatmapG)

        sc[1, 1].set(xlabel=None, ylabel='Count')

        title0 = self.engine.result["rules"][rule_id - 1]['cedents_str']['frst']
        sc[0, 0].set(title="\n".join(wrap(title0, 30)))
        title1 = self.engine.result["rules"][rule_id - 1]['cedents_str']['scnd']
        sc[0, 1].set(title="\n".join(wrap(title1, 30)))

        cedents = self.engine.result["rules"][rule_id - 1]['cedents_str']
        fig.suptitle(
            "Antecedent : " + cedents['ante'] + "\nSuccedent : " + cedents['succ'] + "\nCondition : " +
            cedents[
                'cond'] + "\nFirst : " + cedents['frst'] + "\nSecond : " + cedents['scnd'], x=0, ha='left',
            size='small')

        fig.tight_layout()

    def get_fourfold(self, h, order=0):
        if order==1:
            return h['params']['fourfold1']
        if order==2:
            return h['params']['fourfold2']
        print("Error: for SD4ft-Miner, you need to provide order of fourfold table in order= parameter (valid values are 1,2).")
        return None

    def get_hist(self, h, fullCond=True):
        print("Error: SD4ft-Miner has no histogram")
        return None

    def get_hist_cond(self, h):
        print("Error: SD4ft-Miner has no histogram")
        return None

