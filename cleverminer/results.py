import pickle
import json
import os
import urllib
from datetime import datetime
from time import strftime
from time import gmtime
import matplotlib.pyplot as plt

from .miners import get_miner


class _results_mixin:
    def print_summary(self):
        """
        Prints the task processing summary.
        """
        if not(self._is_calculated()):
            print("ERROR: Task has not been calculated.")
            return
        print("")
        print("CleverMiner task processing summary:")
        print("")
        print(f"Task type : {self.result['taskinfo']['task_type']}")
        print(f"Number of verifications : {self.result['summary_statistics']['total_verifications']}")
        print(f"Number of rules : {self.result['summary_statistics']['valid_rules']}")
        print(f"Total time needed : {strftime('%Hh %Mm %Ss', gmtime(self.result['summary_statistics']['time_total']))}")
        if self.verbosity['debug']:
            print(f"Total time needed : {self.result['summary_statistics']['time_total']}")
        print(f"Time of data preparation : {strftime('%Hh %Mm %Ss', gmtime(self.result['summary_statistics']['time_prep']))}")
        print(f"Time of rule mining : {strftime('%Hh %Mm %Ss', gmtime(self.result['summary_statistics']['time_processing']))}")
        print("")

    def print_hypolist(self):
        """
        Prints the list of rules.
        """
        self.print_rulelist();

    def print_rulelist(self, sortby=None, storesorted=False):
        """
        Prints the list of rules.
        :param str sortby: name of the quantifier by which output will be sorted
        :param bool storesorted: whether to keep sorted dataframe or not
        """
        if not(self._is_calculated()):
            print("ERROR: Task has not been calculated.")
            return

        def get_sortby_parameter(item):
            params = item["params"]
            return params.get(sortby, 0)

        print("")
        print("List of rules:")
        print(self.miner.format_rule_list_header())
        rulelist = self.result["rules"]
        if sortby is not None:
            rulelist = sorted(rulelist, key=get_sortby_parameter, reverse=True)
            if storesorted:
                self.result["rules"] = rulelist

        for h in rulelist:
            # by the printed id, so that hiding follows the rule when the list is sorted
            if self.hidearray is not None and self.hidearray[h["rule_id"] - 1]:
                continue
            ln = "{:6d}".format(h["rule_id"]) + self.miner.format_rule_list_row(h)
            print(ln)
        print("")

    def hide_rules(self, hidearray=None):
        """
        Hides rules in the output of print_rulelist(). Hidden rules stay in the result and are available through
        the other methods.
        :param list hidearray: list of booleans, one per rule (True = hidden); None cancels any hiding
        """
        if hidearray is None:
            self.reset_hiding()
            return
        if not(self._is_calculated()):
            print("ERROR: Task has not been calculated.")
            return
        if len(hidearray) != self.get_rulecount():
            print("ERROR: Provided list has invalid length. You should provide a list with length of the rulelist.")
        elif not all(isinstance(x, bool) for x in hidearray):
            print("ERROR: parameter need to be list of booleans with the length of the rulelist.")
        else:
            self.hidearray = list(hidearray)

    def hide_rule(self, rule_id):
        """
        Hides a single rule in the output of print_rulelist().
        :param int rule_id: rule to hide
        """
        self._set_hidden(rule_id, True)

    def unhide_rule(self, rule_id):
        """
        Shows a previously hidden rule again.
        :param int rule_id: rule to unhide
        """
        self._set_hidden(rule_id, False)

    def _set_hidden(self, rule_id, hidden):
        if not(self._is_calculated()):
            print("ERROR: Task has not been calculated.")
            return
        if not 0 < rule_id <= self.get_rulecount():
            print("WARNING: rule id is not in the defined range, procedure call will be ignored")
            return
        if self.hidearray is None:
            self.hidearray = [False] * self.get_rulecount()
        self.hidearray[rule_id - 1] = hidden

    def reset_hiding(self):
        """
        Cancels any rule hiding.
        """
        self.hidearray = None

    def is_hidden(self, rule_id):
        """
        Returns True if the rule is hidden.
        :param int rule_id: identification of the rule (rule number)
        :return: True if hidden, False if not, None if there is no such rule
        :rtype: bool
        """
        if not(self._is_calculated()):
            print("ERROR: Task has not been calculated.")
            return
        if not 0 < rule_id <= self.get_rulecount():
            print("WARNING: rule id is not in the defined range, will return None")
            return None
        return self.hidearray is not None and self.hidearray[rule_id - 1]

    def is_not_hidden(self, rule_id):
        """
        Returns True if the rule is not hidden.
        :param int rule_id: identification of the rule (rule number)
        :return: True if not hidden, False if hidden, None if there is no such rule
        :rtype: bool
        """
        hidden = self.is_hidden(rule_id)
        return None if hidden is None else not hidden

    def print_hypo(self, rule_id):
        """
        Prints the specified rule to the text output
        :param rule_id: identification of the rule (rule number) to be printed
        """
        self.print_rule(rule_id)

    def print_rule(self, rule_id):
        """
        Prints the specified rule to the text output
        :param rule_id: identification of the rule (rule number) to be printed
        """
        if not(self._is_calculated()):
            print("ERROR: Task has not been calculated.")
            return
        print("")
        if 0 < rule_id <= len(self.result["rules"]):
            h = self.result["rules"][rule_id-1]
            self.miner.format_rule_detail(h)
            print("")
        else:
            print("No such rule.")

    def get_ruletext(self,rule_id):
        """
        Gets text for the rule. Can be used in further processing.
        :param int rule_id: identification of the rule (rule number)
        :return: text for the specified rule
        :rtype: str
        """
        if not(self._is_calculated()):
            print("ERROR: Task has not been calculated.")
            return
        if rule_id<=0 or rule_id>self.get_rulecount():
            if self.get_rulecount() == 0:
                print("No such rule. There are no rules in result.")
            else:
                print(f"No such rule ({rule_id}). Available rules are 1 to {self.get_rulecount()}")
            return None
        h = self.result["rules"][rule_id-1]
        return self.miner.get_ruletext(h)

    def draw_rule(self, rule_id, show=True, filename=None):
        """
        Show illustration chart for the specified rule.
        :param int rule_id: identification of the rule (rule number) to be shown
        :param bool show: whether to show chart to graphical output or not
        :param str filename: if specified, chart will be saved into this filename
        """
        if not (self._is_calculated()):
            print("ERROR: Task has not been calculated.")
            return
        print("")
        if 0 < rule_id <= len(self.result["rules"]):
            self.miner.draw(rule_id)
            if filename is not None:
                plt.savefig(filename)
            if show:
                plt.show()

            print("")
        else:
            print("No such rule.")

    def get_rulecount(self, not_hidden_only=False):
        """
        Gets number of rules.
        :param bool not_hidden_only: count only the rules that are not hidden
        :return: number of rules in the resultset
        :rtype: int
        """
        if not(self._is_calculated()):
            print("ERROR: Task has not been calculated.")
            return
        if not_hidden_only and self.hidearray is not None:
            return self.hidearray.count(False)
        return len(self.result["rules"])

    def get_fourfold(self, rule_id, order=0):
        """
        Gets a fourfold table for a specified rule.
        :param int rule_id: identification of the rule (rule number)
        :param int order: order of the fourfold table to be returned where more than one fourfold table is available (used for SD4ft-Miner, possible values are 1 and 2)
        :return: fourfold table as array of four integers
        :rtype: list
        """
        if not (self._is_calculated()):
            print("ERROR: Task has not been calculated.")
            return
        if 0 < rule_id <= len(self.result["rules"]):
            h = self.result["rules"][rule_id-1]
            return self.miner.get_fourfold(h, order)
        else:
            print("No such rule.")

    def get_hist(self, rule_id,fullCond=True):
        """
        Gets a histogram for the specified rule.
        :param int rule_id: identification of the rule (rule number)
        :param bool fullCond: (applicable for UIC Miner only) when True, show full histogram (given only by condition), when False, histogram given by condition and antecedent is shown
        :return: histogram as array of integers with length of unique values of the target variable
        :rtype: list
        """
        if not(self._is_calculated()):
            print("ERROR: Task has not been calculated.")
            return
        if 0 < rule_id <= len(self.result["rules"]):
            h = self.result["rules"][rule_id-1]
            return self.miner.get_hist(h, fullCond)
        else:
            print("No such rule.")

    def get_hist_cond(self, rule_id):
        """
        Gets a histogram on a full dataset (given by condition in case of UIC Miner)
        :param rule_id: identification of the rule (rule number)
        :return: histogram as array of integers with length of unique values of the target variable
        :rtype: list
        """
        if not(self._is_calculated()):
            print("ERROR: Task has not been calculated.")
            return

        if 0 < rule_id <= len(self.result["rules"]):
            h = self.result["rules"][rule_id - 1]
            return self.miner.get_hist_cond(h)
        else:
            print("No such rule.")

    def get_quantifiers(self, rule_id, order=0):
        """
        Gets a list of all quantifiers available for the rule


        :param int rule_id: identification of the rule (rule number)
        :param int order: (depreciated; kept for compatibility for a limited time)
        :return: dictionary with quantifiers and their values
        :rtype: list
        """
        if not(self._is_calculated()):
            print("ERROR: Task has not been calculated.")
            return None

        if 0 < rule_id <= len(self.result["rules"]):
            h = self.result["rules"][rule_id - 1]
            return self.miner.get_quantifiers(h)
        else:
            print("No such rule.")

    def get_varlist(self):
        """
        Gets a list of variables in the processed dataset
        :return [str]: array of variable names
        """

        return self.result["datalabels"]["varname"]

    def get_category_names(self,varname=None,varindex=None):
        """
        Gets a list of category names for a required variable. The variable can be specified either by name or the index in variable list. Either varname or varindex must be specified.
        :param str varname: name of the variable
        :param int varindex: index of the variable
        :return: list of category names for a required variable
        :rtype: list
        """
        idx=0
        if varindex is not None:
            if idx >= 0 & idx < len(self.get_varlist()):
                idx = varindex
            else:
                print("Error: no such variable.")
                return
        if (varname is not None):
            arr = self.get_varlist()
            idx=arr.index(varname)
            if idx == -1 | idx < 0 | idx >= len(self.get_varlist()):
                print("Error: no such variable.")
                return
        return self.result["datalabels"]["catnames"][idx]

    def print_data_definition(self):
        """
        Prints how CleverMiner understands categorical pandas dataset to be processed. Shows a list of variabes with number of categories for each variable.
        """
        lst = self.get_varlist()
        print(f"Dataset has {len(lst)} variables.") 
        for v in lst:
            catlst=self.get_category_names(v)
            catlst2 = ""
            for catname in catlst:
                catlst2 = catlst2 + str(catname) + " "
            catlst2 = catlst2[:-1]
            print(f"Variable {v} has {len(catlst)} categories: {catlst2}")

    def _is_calculated(self):
        """
        Internal routine.

        :return bool: True if task has been calculated, False otherwise
        """
        res=False
        if 'taskinfo' in self.result:
            res=True
        return res

    def save(self, fname, savedata=False, embeddata=True, fmt='pickle'):
        if not (self._is_calculated()):
            print("ERROR: Task has not been calculated.")
            return None
        tc = {'program': 'CleverMiner', 'version': self.get_version_string()}
        dts = {}
        dts['control'] = tc
        dts['result'] = self.result
        dts['stats'] = self.stats
        dts['options'] = self.options
        dts['profiles'] = self.profiles  # added into 119v4
        if savedata:
            if embeddata:  
                dts['data'] = self.data
                dts['df'] = self.df
            else:
                dt = {}
                dt['data'] = self.data
                dt['df'] = self.df
                print(f"CALC HASH {datetime.now()}")
                hash_data = self._get_fast_hash(dt)
                print(f"CALC HASH ...done {datetime.now()}")
                self._prepare_cache_dir()
                fname2 = os.path.join(self.cache_dir, hash_data + '.clmdata')
                with open(fname2, 'wb') as handle_data:
                    pickle.dump(dt, handle_data, protocol=pickle.HIGHEST_PROTOCOL)
                dts['datafile'] = fname2  # hash_data + '.clmdata'
        if fmt == 'pickle':
            with open(fname, 'wb') as handle:
                pickle.dump(dts, handle, protocol=pickle.HIGHEST_PROTOCOL)
        elif fmt == 'json':
            with open(fname, 'w') as handle:
                json.dump(dts, handle)
        else:
            print(f"Unsupported format - {fmt}. Supported formats are pickle, json.")

    def load(self, filename, fmt='pickle'):
        iswebreq = False
        if '://' in filename:
            iswebreq = True
        if fmt == 'pickle':
            if iswebreq:
                tmp = pickle.load(urllib.request.urlopen(filename))
            else:
                with open(filename, 'rb') as handle:
                    tmp = pickle.load(handle)
        elif fmt == 'json':
            if iswebreq:
                tmp = json.load(urllib.request.urlopen(filename))
            else:
                with open(filename, 'r') as handle:
                    tmp = json.load(handle)
        else:
            print(f"Unsupported format - {fmt}. Supported formats are pickle, json.")
            return
        if not 'control' in tmp:
            print('Error: not a CleverMiner save file (1)')
            return None
        tc = tmp['control']
        if not ('program' in tc) or not ('version' in tc):
            print('Error: not a CleverMiner save file (2)')
            return None
        if not (tc['program'] == 'CleverMiner'):
            print('Error: not a CleverMiner save file (3)')
            return None
        self.result = tmp['result']
        self.hidearray = None
        self.stats = tmp['stats']
        self.options = tmp['options']
        # Output methods delegate to self.miner (get_fourfold, print_rule,
        # etc.) -- load() doesn't go through _calculate()/initialize(), so
        # self.miner has to be reconstructed here from the persisted
        # task_type, the same way it's constructed during a real mine().
        if 'taskinfo' in self.result and 'task_type' in self.result['taskinfo']:
            self.proc = self.result['taskinfo']['task_type']
            self.miner = get_miner(self.proc, self)
        if 'profiles' in tmp:  
            self.profiles = tmp['profiles']
        if 'data' in tmp:
            self.data = tmp['data']
            self._initialized = True
        if 'df' in tmp:
            self.df = tmp['df']
        if 'datafile' in tmp:
            datafile = tmp['datafile']
            # data next to the results come first: in a moved cache folder, the stored path is not in the checked folder
            beside = os.path.join(os.path.dirname(filename), os.path.basename(datafile))
            if not iswebreq and os.path.exists(beside):
                datafile = beside
            try:
                with open(datafile, 'rb') as handle2:
                    tmp2 = pickle.load(handle2)
                self.data = tmp2['data']
                self.df = tmp2['df']
                print(f"...data loaded from file {datafile}.")
            except:
                raise ValueError(
                    f"Error loading saved file. Linked data file does not exists or it is in incorrect structure or path. If you are transferring saved file to another computer, please embed also data.")
        print(f"File {filename} loaded ok.")

    def get_version_string(self):
        """
        Gets a version string for CleverMiner package.

        :return str: version number
        """
        return self.version_string

    def get_rule_cedent_list(self,rule_id):
        """
        Gets list of cedents used in the rule. Can be used in further processing.
        :param int rule_id: identification of the rule (rule number)
        :return: list of cedents for the specified rule
        :rtype: list[str]
        """
        if not(self._is_calculated()):
            print("ERROR: Task has not been calculated.")
            return
        if rule_id<=0 or rule_id>self.get_rulecount():
            if self.get_rulecount() == 0:
                print("No such rule. There are no rules in result.")
            else:
                print(f"No such rule ({rule_id}). Available rules are 1 to {self.get_rulecount()}")
            return None
        res=[]
        h = self.result["rules"][rule_id-1]
        res = list(h['trace_cedent_dataorder'].keys())

        return res

    def get_rule_variables(self,rule_id,cedent,get_names=True):
        """
        Gets list of variables in a specified cedent used in the rule. Can be used in further processing.
        :param int rule_id: identification of the rule (rule number)
        :param str cedent: identification of the cedent
        :param bool get_names: if True, return names, if False, return indices
        :return: list of variables for a specified cedent in the specified rule
        :rtype: list[str] / list[int]
        """
        if not(self._is_calculated()):
            print("ERROR: Task has not been calculated.")
            return
        if rule_id<=0 or rule_id>self.get_rulecount():
            if self.get_rulecount() == 0:
                print("No such rule. There are no rules in result.")
            else:
                print(f"No such rule ({rule_id}). Available rules are 1 to {self.get_rulecount()}")
            return None
        res=[]
        h = self.result["rules"][rule_id-1]
        dl = self.result["datalabels"]['varname']
        if not(cedent in h['trace_cedent_dataorder']):
            raise ValueError(f"ERROR: cedent {cedent} not in result.")
        for itm in h['trace_cedent_dataorder'][cedent]:
            if get_names:
                res.append(dl[itm])
            else:
                res.append(itm)

        return res

    def get_rule_categories(self,rule_id,cedent,variable,get_names=True):
        """
        Gets list of categories for a specified cedent in the rule. Can be used in further processing.
        :param int rule_id: identification of the rule (rule number)
        :param str cedent: identification of the cedent
        :param str variable: identification of the variable
        :param bool get_names: if True, return names, if False, return indices
        :return: list of categories for a specified variable in specified cedent of the specified rule
        :rtype: list[str] / list[int]
        """
        if not(self._is_calculated()):
            print("ERROR: Task has not been calculated.")
            return
        if rule_id<=0 or rule_id>self.get_rulecount():
            if self.get_rulecount() == 0:
                print("No such rule. There are no rules in result.")
            else:
                print(f"No such rule ({rule_id}). Available rules are 1 to {self.get_rulecount()}")
            return None
        res=[]
        h = self.result["rules"][rule_id-1]
        dl = self.result["datalabels"]['varname']
        if variable in dl:
            idx = dl.index(variable)
            vl = self.result['datalabels']['catnames'][idx]
            if not (cedent in h['trace_cedent_dataorder']):
                raise ValueError(f"ERROR: cedent {cedent} not in result.")
            idx_struct = h['trace_cedent_dataorder'][cedent].index(idx)
            for itm in h['traces'][cedent][idx_struct]:
                if get_names:
                    res.append(vl[itm])
                else:
                    res.append(itm)
        else:
            raise ValueError(f"ERROR: variable not found: {cedent},{variable}. Possible variables are {dl}")
        return res

    def get_dataset_variable_count(self):
        """
        Gets count of variables in the dataset. Can be used in further processing.
        :return: count of variables in the dataset
        :rtype: int
        """
        if not(self._is_calculated()):
            print("ERROR: Task has not been calculated.")
            return
        vnames = self.result["datalabels"]['varname']
        return len(vnames)

    def get_dataset_variable_list(self):
        """
        Gets list of variables in the dataset. Can be used in further processing.
        :return: list of variables in the dataset
        :rtype: list[str]
        """
        if not(self._is_calculated()):
            print("ERROR: Task has not been calculated.")
            return
        vnames = self.result["datalabels"]['varname']
        return vnames

    def get_dataset_variable_name(self,idx):
        """
        Gets name of the variable for a given index. Can be used in further processing.
        :param int idx: index of the variable
        :return: variable name for a specified index
        :rtype: str
        """
        if not(self._is_calculated()):
            print("ERROR: Task has not been calculated.")
            return
        vnames = self.get_dataset_variable_list()
        if idx>=0 and idx< len(vnames):
            return vnames[idx]
        else:
            raise ValueError(f"ERROR: dataset has only {len(vnames)} variables, required index is {idx}, but available values are 0-{len(vnames)-1}.")

    def get_dataset_variable_index(self,varname):
        """
        Gets index of the variable for a given variable name. Can be used in further processing.
        :param str varname: name of the variable
        :return: index of the variable for a specified name
        :rtype: int
        """
        if not(self._is_calculated()):
            print("ERROR: Task has not been calculated.")
            return
        vnames = self.get_dataset_variable_list()
        if varname in vnames:
            return vnames.index(varname)
        else:
            raise ValueError(f"ERROR: attribute {varname} is not in dataset. The list of attribute names is  {vnames}.")

    def get_dataset_category_list(self,variable):
        """
        Gets list of categories for the variable in the dataset. Can be used in further processing.
        :param str/int variable: name or index of the variable
        :return: list of categories for the variable in the dataset
        :rtype: list[str]
        """
        if not(self._is_calculated()):
            print("ERROR: Task has not been calculated.")
            return
        cnames = self.result["datalabels"]['catnames']
        attr_idx=None
        if isinstance(variable,int):
            attr_idx=variable
        else:
            attr_idx=self.get_dataset_variable_index(variable)

        if attr_idx>=0 and attr_idx<len(cnames):
            return cnames[attr_idx]
        else:
            raise ValueError(f"ERROR: dataset has only {len(cnames)} variables, required index is {attr_idx}, but available values are 0-{len(cnames)-1}.")

    def get_dataset_category_count(self,variable):
        """
        Gets count of categories for the variable in the dataset. Can be used in further processing.
        :param str/int variable: name or index of the variable
        :return: count of categories for the given variable in the dataset
        :rtype: int
        """
        if not(self._is_calculated()):
            print("ERROR: Task has not been calculated.")
            return
        attr_idx=None
        if isinstance(variable,int):
            attr_idx=variable
        else:
            attr_idx=self.get_dataset_variable_index(variable)
        lst = self.get_dataset_category_list(attr_idx)
        return len(lst)

    def get_dataset_category_name(self,variable,cat_idx):
        """
        Gets the name of the category for a given variable and cateory index in the dataset. Can be used in further processing.
        :param str/int variable: name or index of the variable
        :param str cat_idx: index of the category of the variable
        :return: category name in the dataset for the value and category index
        :rtype: str
        """
        if not(self._is_calculated()):
            print("ERROR: Task has not been calculated.")
            return
        attr_idx=None
        if isinstance(variable,int):
            attr_idx=variable
        else:
            attr_idx=self.get_dataset_variable_index(variable)

        lst = self.get_dataset_category_list(attr_idx)
        if cat_idx>=0 and cat_idx<len(lst):
            return lst[cat_idx]
        else:
            raise ValueError(f"ERROR: variable has only {len(lst)} categories, required index is {cat_idx}, but available values are 0-{len(lst)-1}.")

    def get_dataset_category_index(self,variable,cat_name):
        """
        Gets the index of the category name for a given variable in the dataset. Can be used in further processing.
        :param str/int variable: name or index of the variable.
        :param str cat_name: name of the category
        :return: index of the category in the dataset for the variable and given category name
        :rtype: int
        """
        if not(self._is_calculated()):
            print("ERROR: Task has not been calculated.")
            return
        attr_idx=None
        if isinstance(variable,int):
            attr_idx=variable
        else:
            attr_idx=self.get_dataset_variable_index(variable)
        lst = self.get_dataset_category_list(attr_idx)
        if cat_name in lst:
            return lst.index(cat_name)
        else:
            raise ValueError(f"ERROR: value {cat_name} is invalid for the variable {self.get_dataset_variable_name(attr_idx)}. Available category names are {lst}.")

