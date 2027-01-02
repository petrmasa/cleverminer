from ..miner_base import guha_miner
import matplotlib.pyplot as plt
import seaborn as sns
import numpy as np
from math import isqrt
from textwrap import wrap

# quantifiers with bounds: name in the task (upper case) -> name in the result
_BOUNDED = {'BASE': 'base', 'RELBASE': 'rel_base', 'PIM': 'conf', 'CONF': 'conf', 'AAD': 'aad', 'BAD': 'bad', 'LIFT': 'lift',
            'DBLPIM': 'dblpim', 'EQUIV': 'equiv'}
_BOUND_LIMITS = {q + suffix for q in _BOUNDED for suffix in ('_LOW', '_HIGH')}


def fourft_bounds(low, high, unknown=0, a_or_out=0, a_or_out_known=0, rows_count=1):
    """
    Smallest and largest value of every 4ft quantifier over all completions of missing values.

    :param low: [a, b, c, d], rows that are certainly in the cell
    :param high: [a, b, c, d], rows that can be in the cell
    :param unknown: rows that can be in any cell (both antecedent and succedent are unknown)
    :param a_or_out: rows with an unknown condition that can be in a, without the rows in unknown
    :param a_or_out_known: rows in a_or_out with antecedent and succedent certainly true
    :param rows_count: number of rows of the dataset
    :return: dictionary quantifier: (smallest, largest); aad, bad and lift are (None, None) if undefined
    """
    al, bl, cl, dl = low
    ah, bh, ch, dh = high
    not_a = bh + ch - unknown
    a_or_d = ah + dh - unknown
    res = {
        'base': (al, ah),
        'rel_base': (al / rows_count, ah / rows_count),
        'conf': (al / (al + bh) if al > 0 else 0, ah / (ah + bl) if ah > 0 else 0),
        'dblpim': (al / (al + not_a) if al > 0 else 0, ah / (ah + bl + cl) if ah > 0 else 0),
        'equiv': ((al + dl) / (al + dl + not_a) if al + dl > 0 else 0,
                  a_or_d / (a_or_d + bl + cl) if a_or_d > 0 else 0),
    }

    if ah == 0:
        aad_low, aad_high = (-1, -1) if bh > 0 and ch > 0 else (None, None)
    else:
        # best: b and c as small as possible, the rows that can be in d and not in a are there; a grows from
        # a0 first by rows from outside the condition, then by rows from d. The aad grows and then falls in
        # both parts, so the best tables are next to the two peaks.
        d = dh - unknown
        bc = bl * cl
        a0 = ah - unknown - a_or_out
        a1 = a0 + a_or_out
        tables = []
        for peak in (isqrt(bc), isqrt(bc) + 1):
            a = max(min(max(peak, a1), ah), 1)
            tables.append((a, bl, cl, d + ah - a))
        if a_or_out > 0:
            d += unknown
            peak = (bc + isqrt(bc * bc + d * bc * (bl + cl + d))) // d if d > 0 else a1
            tables.append((min(max(peak, a0, 1), a1), bl, cl, d))
            tables.append((min(max(peak + 1, a0, 1), a1), bl, cl, d))
        aad_high = max(a * (a + b + c + d) / (a + b) / (a + c) - 1 for a, b, c, d in tables)
        if al == 0:
            aad_low = -1
        else:
            # worst: b and c as large as possible and as equal as possible; the aad grows and then falls
            # with a, so the worst a is one of the limits
            b = bh - unknown
            c = ch - unknown
            to_b = min(max((c + unknown - b) // 2, 0), unknown)
            b += to_b
            c += unknown - to_b
            aad_low = min(a * (a + b + c + dl) / (a + b) / (a + c) - 1 for a in (al, al + a_or_out_known))
    res['aad'] = (aad_low, aad_high)
    res['bad'] = (None, None) if aad_high is None else (0 - aad_high, 0 - aad_low)
    res['lift'] = (None, None) if aad_high is None else (aad_low + 1, aad_high + 1)
    return res


class fourft_miner(guha_miner):
    # Quantifier names verify() reads: upper-case names are matched case-insensitively, lower-case
    # names exactly as written.
    quantifier_names = {'BASE', 'RELBASE', 'PIM', 'CONF', 'AAD', 'BAD', 'LIFT', 'DBLPIM', 'EQUIV', 'LAMBDA', 'FN'} | _BOUND_LIMITS

    handles_missing_values = True

    def mask_for_pruning(self, mask):
        # the base compared with the limit is counted in possible_bits in the mode optimistic, otherwise in certain_bits
        n = self.engine.data["rows_count"]
        if self.engine.options['missing_values_handling'] == 'optimistic':
            return mask >> n
        return mask & ((1 << n) - 1)

    def _verify_with_unknown(self, v, trace_cedent, traces):
        engine = self.engine
        mode = engine.options['missing_values_handling']
        n = engine.data["rows_count"]
        count = engine._bitcount
        full = (1 << n) - 1
        if engine.data["has_possible_bits"]:
            ante_certain, succ_certain, cond_certain = v['ante'] & full, v['succ'] & full, v['cond'] & full
            ante_possible, succ_possible, cond_possible = v['ante'] >> n, v['succ'] >> n, v['cond'] >> n
        else:
            ante_certain, succ_certain, cond_certain = ante_possible, succ_possible, cond_possible = v['ante'], v['succ'], v['cond']
        low = [count(ante_certain & succ_certain & cond_certain), count(ante_certain & ~succ_possible & cond_certain),
               count(~ante_possible & succ_certain & cond_certain), count(~ante_possible & ~succ_possible & cond_certain)]
        if engine.data["has_possible_bits"]:
            high = [count(ante_possible & succ_possible & cond_possible), count(ante_possible & ~succ_certain & cond_possible),
                    count(~ante_certain & succ_possible & cond_possible), count(~ante_certain & ~succ_certain & cond_possible)]
            both_unknown = ante_possible & ~ante_certain & succ_possible & ~succ_certain
            cond_unknown = cond_possible & ~cond_certain
            bounds = fourft_bounds(low, high, count(both_unknown & cond_possible),
                                   count(ante_possible & succ_possible & cond_unknown & ~both_unknown),
                                   count(ante_certain & succ_certain & cond_unknown), n)
        else:
            high = low
            bounds = fourft_bounds(low, high, rows_count=n)
        if mode == 'delete':
            values = {q: b[0] for q, b in fourft_bounds(low, low, rows_count=n).items()}
        else:
            values = {q: b[0 if mode == 'secured' else 1] for q, b in bounds.items()}
        # aad, bad and lift are undefined in a completion where no row satisfies the antecedent or the succedent;
        # a limit on the smallest value does not hold there
        can_be_undefined = count(ante_certain & cond_certain) == 0 or count(succ_certain & cond_certain) == 0
        for q, limit in engine.quantifiers.items():
            quantifier, _, bound = q.upper().partition('_')
            if quantifier in _BOUNDED:
                name = _BOUNDED[quantifier]
                value = {'LOW': bounds[name][0], 'HIGH': bounds[name][1]}.get(bound, values[name])
                if value is None or value < limit:
                    return False, {}
                if can_be_undefined and name in ('aad', 'bad', 'lift') and (bound == 'LOW' or (mode == 'secured' and not bound)):
                    return False, {}
            elif q.upper() in ('LAMBDA', 'FN') and not self._check_lambda(limit, low, trace_cedent, traces):
                return False, {}
        engine.stats['total_valid'] += 1
        params = {q: values[q] for q in ('base', 'rel_base', 'conf', 'aad', 'bad', 'lift')}
        params["fourfold"] = low
        params["fourfold_high"] = high
        for q, (smallest, largest) in bounds.items():
            params[q + "_low"] = smallest
            params[q + "_high"] = largest
        return True, params

    def _check_lambda(self, fn, ff, trace_cedent, traces):
        argcnt = fn.__code__.co_argcount
        if argcnt == 1:
            return fn(ff)
        if argcnt == 2:
            return fn(ff, {'datalabels': {'varname': self.engine.data["varname"], 'catnames': self.engine.data["catnames"]},
                           'trace_cedent': trace_cedent, 'traces': traces})
        print(f"Unsupported number of arguments for lambda function ({argcnt} for procedure SD4ft-Miner")
        return True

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
        if engine.options['missing_values_handling'] != 'none':
            return self._verify_with_unknown(v, _trace_cedent, _traces)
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
            if q.upper() == 'LIFT':
                res = res and lift is not None and engine.quantifiers.get(q) <= lift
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
                res = res and self._check_lambda(engine.quantifiers.get(q), [a,b,c,d], _trace_cedent, _traces)
            params = {}
        if res==True:
            engine.stats['total_valid'] += 1
            params["base"] = base
            params["rel_base"] = base*1.0/engine.data["rows_count"]
            params["conf"]=pim
            params["aad"]=aad
            params["bad"]=bad
            params["lift"]=lift
            params["fourfold"] = [a,b,c,d]
        return res , params

    def format_rule_detail(self, h):
        print("")
        print(f"Rule id : {h['rule_id']}")
        print("")
        print(f"Base : {'{:5d}'.format(h['params']['base'])}  Relative base : {'{:.3f}'.format(h['params']['rel_base'])}  CONF : {'{:.3f}'.format(h['params']['conf'])}  AAD : {'{:+.3f}'.format(h['params']['aad'])}  BAD : {'{:+.3f}'.format(h['params']['bad'])}")
        if 'conf_low' in h['params']:
            print("")
            print("Smallest and largest value over all completions of missing values:")
            for name, label, fmt in (('base', 'Base', '{:5d}'), ('rel_base', 'Relative base', '{:.3f}'), ('conf', 'CONF', '{:.3f}'),
                                     ('aad', 'AAD', '{:+.3f}'), ('bad', 'BAD', '{:+.3f}'), ('lift', 'Lift', '{:.3f}')):
                print(f"  {label:<13} : {fmt.format(h['params'][name + '_low'])} .. {fmt.format(h['params'][name + '_high'])}")
        print("")
        print("Cedents:")
        print(f"  antecedent : {h['cedents_str']['ante']}")
        print(f"  succcedent : {h['cedents_str']['succ']}")
        print(f"  condition  : {h['cedents_str']['cond']}")
        print("")
        print("Fourfold table" + (" (only rows where the rule can be evaluated)" if 'conf_low' in h['params'] else ""))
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
        # with missing values handled, the fourfold table has only the rows where the rule can be evaluated
        with_unknown = 'conf_low' in self.engine.result["rules"][rule_id - 1]['params']
        sc[0, 1].set(title='All evaluated rows' if with_unknown else 'Entire dataset')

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
        if engine.options['missing_values_handling'] == 'none' and any(q.upper() in _BOUND_LIMITS for q in engine.quantifiers):
            print("Error: quantifiers ending with _low and _high need option missing_values_handling 'delete', 'secured' or 'optimistic'.")
            return False
        if engine.options['missing_values_handling'] in ('secured', 'optimistic') and any(q.upper() in ('LAMBDA', 'FN') for q in engine.quantifiers):
            print("Error: a lambda quantifier cannot be used with missing_values_handling 'secured' or 'optimistic', its bounds are not known.")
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

