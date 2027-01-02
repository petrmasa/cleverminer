import abc
import matplotlib.pyplot as plt
import seaborn as sns
import numpy as np
import pandas as pd
from textwrap import wrap


class guha_miner(abc.ABC):
    """
    Base class for one mining procedure (4ftMiner, CFMiner, SD4ftMiner,
    UICMiner). 

    verify() and initialize() are mandatory (and checked), so a missing 
    implementation fails at construction time
    """

    quantifier_names = set()
    handles_missing_values = False

    def __init__(self, engine):
        self.engine = engine

    @abc.abstractmethod
    def verify(self, cond, trace_cedent=None, traces=None):
        """Evaluate this procedure's quantifiers on a completed cedent set. Returns (bool, dict)."""

    @abc.abstractmethod
    def initialize(self, kwargs):
        """Validate this procedure's required inputs; set up task_actinfo['cedents_to_do']. Returns True/False."""

    def can_skip(self, base):
        """Pruning: can a partial rule with this base be skipped? Default: never skip. Used for optimizations (not to go to branches where no valid rule is possible)."""
        return False

    def _can_skip_base_relbase(self, base):
        """A simple optimization rule based on relbase, shared by FourFtMiner/CFMiner/UICMiner."""
        engine = self.engine
        if engine._opt_base is not None and engine._opt_base > base:
            return True
        if engine._opt_relbase is not None and engine._opt_relbase > base / engine.data["rows_count"]:
            return True
        return False

    def _default_cond_cedent(self):
        """Shared by FourFtMiner/SD4ftMiner/UICMiner's initialize(): builds
        the always-true 'cond' cedent used when the caller didn't supply an
        explicit cond. CFMiner doesn't use this -- cond is its mandatory
        primary cedent (by the design of CFMiner), never optional."""
        engine = self.engine
        c = engine.cedent
        c['cedent_type'] = 'cond'
        c['filter_value'] = engine._trail_minus1
        c['generated_string'] = '---'
        engine.task_actinfo['cedents_to_do'].append('cond')
        engine.task_actinfo['cedents'].append(c)

    @abc.abstractmethod
    def format_rule_detail(self, rule):
        """Print one rule's full detail (print_rule)."""

    @abc.abstractmethod
    def format_rule_list_header(self):
        """Column header line for print_rulelist. Returns str."""

    @abc.abstractmethod
    def format_rule_list_row(self, rule):
        """One rule's row for print_rulelist, minus the leading rule-id
        column (generic, added by the caller). Returns str."""

    @abc.abstractmethod
    def get_ruletext(self, rule):
        """Short one-line text for the rule (get_ruletext). Returns str."""

    @abc.abstractmethod
    def draw(self, rule_id):
        """Build the matplotlib figure for draw_rule. No return value --
        the caller (draw_rule) handles filename/show."""

    def _annotate_chart(self, ax, total, cnt=2):
        """Shared chart-annotation subroutine used by several miners' draw()."""
        y_lim = ax.axes.get_ylim()
        for p in ax.patches:
            percentage = '{:.1f}%'.format(100 * p.get_height() / total)
            x = p.get_x() + p.get_width() / 4  # - 0.05
            y = p.get_y() + p.get_height() - y_lim[1] / 8
            if p.get_height() < y_lim[1] / 8:
                y = p.get_y() + p.get_height() + y_lim[1] * 0.02
            ax.annotate(percentage, (x, y), size=23 / cnt)

    def _draw_cf_uic_chart(self, rule_id, is_uic):
        engine = self.engine
        fig, sc = plt.subplots(2, 2, gridspec_kw={'height_ratios': [3, 1]})
        targetvar = engine.result['taskinfo']['target']
        catnames = engine.result['datalabels']['catnames'][
            engine.result['datalabels']['varname'].index(engine.result['taskinfo']['target'])]
        h = engine.result["rules"][rule_id - 1]
        catdata = engine.get_hist(rule_id)
        if is_uic:
            catdata = h['params']['hist']
        else:
            catdata = engine.get_hist(rule_id)
        sc[0, 0] = sns.barplot(ax=sc[0, 0], x=catnames, y=catdata, color='lightsteelblue')

        grp_index = []
        grp_values = []
        if is_uic:
            grp_index = catnames
            grp_values = engine.get_hist(rule_id, fullCond=True)
        else:
            grp_index = engine.profiles['hist_target_entire_dataset_labels']
            grp_values = engine.profiles['hist_target_entire_dataset_values']
        sc[0, 1] = sns.barplot(ax=sc[0, 1], x=grp_index, y=grp_values, color="gray", edgecolor="black")

        self._annotate_chart(sc[0, 0], sum(catdata), len(catdata))
        self._annotate_chart(sc[0, 1], sum(grp_values), len(grp_values))

        sc[0, 0].set(xlabel=None, ylabel='Count')
        sc[0, 1].set(xlabel=None, ylabel='Count')

        lst = [catnames, catdata]
        df2 = pd.DataFrame(lst).transpose()
        df2.columns = [targetvar, 'No of observatios']

        colorheatmapB = sns.color_palette("Blues", as_cmap=True)
        colorheatmapG = sns.color_palette("Greys", as_cmap=True)

        sc[1, 0] = sns.heatmap(ax=sc[1, 0], data=np.asarray([catdata]), xticklabels=catnames,
                               yticklabels=False,
                               annot=True, cbar=False, fmt=".0f", cmap=colorheatmapB)

        sc[1, 0].set(xlabel=targetvar, ylabel='Count')

        sc[1, 1] = sns.heatmap(ax=sc[1, 1], data=np.asarray([grp_values]), xticklabels=grp_index,
                               yticklabels=False,
                               annot=True, cbar=False, fmt=".0f", cmap=colorheatmapG)

        sc[1, 1].set(xlabel=targetvar, ylabel='Count')
        addon = ""
        tit = 'Entire dataset'
        if is_uic:
            if len(h['cedents_struct']['cond']) > 0:
                tit = h['cedents_str']['cond']
                addon = " & " + h['cedents_str']['cond']
        sc[0, 1].set(title=tit)
        if is_uic:
            title0 = engine.result["rules"][rule_id - 1]['cedents_str']['ante'] + addon
        else:
            title0 = engine.result["rules"][rule_id - 1]['cedents_str']['cond']
        sc[0, 0].set(title="\n".join(wrap(title0, 30)))

        cedents = engine.result["rules"][rule_id - 1]['cedents_str']
        tit = "Condition : " + cedents['cond']
        if is_uic:
            tit = tit + "\nAntecedent : " + cedents['ante']
        fig.suptitle(tit, x=0, ha='left', size='small')

        fig.tight_layout()

    @abc.abstractmethod
    def get_fourfold(self, rule, order=0):
        """Fourfold table for the rule, or None (with an explanatory
        message) if this procedure doesn't have one."""

    @abc.abstractmethod
    def get_hist(self, rule, fullCond=True):
        """Histogram for the rule, or None (with an explanatory message)
        if this procedure doesn't have one."""

    @abc.abstractmethod
    def get_hist_cond(self, rule):
        """Histogram on the full/condition-only set, or None (with an
        explanatory message) if this procedure doesn't have one."""

    def get_quantifiers(self, rule):
        """All quantifiers computed for the rule. Default: rule['params']
        verbatim -- true for 4ftMiner/CFMiner/SD4ftMiner as-is; UICMiner
        overrides (see get_quantifiers's original branches)."""
        return rule['params']
