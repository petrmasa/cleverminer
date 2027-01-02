import sys
import time
import copy
import re
import json
import pickle
import hashlib
import tempfile
import os
import stat
import multiprocessing
import progressbar
import pandas as pd
import numpy as np
from pandas.api.types import CategoricalDtype
from datetime import datetime

from ..miners import get_miner, MINER_REGISTRY


class _setup_mixin:
    version_string = "2.0.3"

    _known_options = {'no_optimizations', 'disable_progressbar', 'max_rules', 'max_categories',
                      'no_automatic_data_conversions', 'keep_df', 'n_workers', 'allow_repeated_attributes',
                      'use_cache', 'cache_also_data', 'cache_dir', 'cache_private', 'verbose', 'missing_values_handling'}

    def __init__(self,**kwargs):
        """
        Starts CleverMiner procedure. Either only prepares data to binary form or both prepare data and execute enhanced association rule mining task.

        CleverMiner encapsulates several procedures - 4ft-Miner, CF-Miner, SD4ft-Miner and UIC-Miner.

        See https://cleverminer.org for details

        :param kwargs: list of keyword arguments.

        Keyword arguments inlude:
            * **df** - pandas dataframe (mandatory)
            * **proc** - procedure name (mandatory if task to be performed); one of the strings '4ftMiner','CFMiner','SD4ftMiner','UICMiner'
            * **target** - target variable for histogram mining procedures (CF-Miner, UIC-Miner) - for them parameter is mandatory
            * **opts** - options
            * **cedents** - definition of cedents.

            Each cedent has attributes and their types, minimal and maximal length. Attribute can be subset, sequence (seq), left or right cut (lcut, rcut) or one category (one) and for each, minimal and maximal number of categories are specified.

            ========== ========== ============ ============ ========== =============
            Procedure  Antecedent Succedent    Condition    First set  Second set
                       *ante*     *succ*       *cond*       *frst*     *scnd*
            ========== ========== ============ ============ ========== =============
            4ftMiner   Mandatory  Mandatory    Optional
            SD4ftMiner Mandatory  Mandatory    Optional     Mandatory  Mandatory
            CFMiner                            Mandatory
            UICMiner   Mandatory               Optional
            ========== ========== ============ ============ ========== =============

        """
        self._print_disclaimer()
        self.use_cache=False
        self.cache_also_data=True
        self._set_cache_dir(kwargs.get('opts') or {})
        self.miner = None  # set by _calculate() during mine(), or by load()
        self.stats = {
            'total_cnt': 0,
            'total_ver' : 0,
            'total_valid': 0,
            'control_number': 0,
            'start_prep_time': time.time(),
            'end_prep_time': time.time(),
            'start_proc_time': time.time(),
            'end_proc_time': time.time()}
        self.options = {
            'max_categories' : 100,
            'max_rules' : None,
            'optimizations' : True,
            'automatic_data_conversions' : True,
            'progressbar' : True,
            'keep_df' : False,
            'n_workers' : os.cpu_count(),
            'allow_repeated_attributes' : False,
            'missing_values_handling' : 'none'
        }
        self.df=None
        self.kwargs = None
        if len(kwargs) > 0:
            self.kwargs = kwargs
        self.profiles = {}
        self._can_optimize = False
        self._trail_minus1 = 0
        self._split_constraints = {}   # cedent_type -> {'prefix': (attr_idx,...), 'min': int}
        self._split_decided = set()    # {(cedent_type, depth)} already decided whether to split
        self.verbosity = {}
        self.verbosity['debug'] = False
        self.verbosity['print_rules'] = False
        self.verbosity['print_hashes'] = True
        self.verbosity['last_hash_time'] = 0
        self.verbosity['hint'] = False
        if "opts" in kwargs:
            self._set_opts(kwargs.get("opts"))
        if "opts" in kwargs:
            opts = kwargs['opts']
            if 'use_cache' in opts:
                self.use_cache = opts['use_cache']
            if 'cache_also_data' in opts:
                self.cache_also_data = opts['cache_also_data']
            if "verbose" in kwargs.get('opts'):
                verbose = kwargs.get('opts').get('verbose')
                if verbose.upper() == 'FULL':
                    self.verbosity['debug'] = True
                    self.verbosity['print_rules'] = True
                    self.verbosity['print_hashes'] = False
                    self.verbosity['hint'] = True
                    self.options['progressbar'] = False
                elif verbose.upper() == 'RULES':
                    self.verbosity['debug'] = False
                    self.verbosity['print_rules'] = True
                    self.verbosity['print_hashes'] = True
                    self.verbosity['hint'] = True
                    self.options['progressbar'] = False
                elif verbose.upper() == 'HINT':
                    self.verbosity['debug'] = False
                    self.verbosity['print_rules'] = False
                    self.verbosity['print_hashes'] = True
                    self.verbosity['last_hash_time'] = 0
                    self.verbosity['hint'] = True
                    self.options['progressbar'] = False
                elif verbose.upper() == 'DEBUG':
                    self.verbosity['debug'] = True
                    self.verbosity['print_rules'] = True
                    self.verbosity['print_hashes'] = True
                    self.verbosity['last_hash_time'] = 0
                    self.verbosity['hint'] = True
                    self.options['progressbar'] = False


        if "load" in kwargs:
            #prevent use cache
            if self.use_cache:
                self.use_cache = False
        kwargs2 = copy.deepcopy(kwargs)
        if 'df' in kwargs2:
            kwargs2['df'] = kwargs2['df'].to_json()
        for name in ('cache_dir', 'cache_private'):
            (kwargs2.get('opts') or {}).pop(name, None)
        hash = self._get_hash(kwargs2)
        self.guid = hash
        if self.use_cache:
            self._prepare_cache_dir()
            self.cache_fname = os.path.join(self.cache_dir, hash + '.clm')
            if os.path.isfile(self.cache_fname):
                print(f"Will use cached file {self.cache_fname}")
                fmt = 'pickle'
                if "fmt" in kwargs:
                    fmt = kwargs.get('fmt')
                self.load(self.cache_fname, fmt=fmt)
                return
            print(f"Task {hash} not in cache, will calculate it.")

        self._is_py310 = sys.version_info[0]>=4 or (sys.version_info[0]>=3 and sys.version_info[1]>=10)
        if not(self._is_py310):
            print("Warning: Python 3.10+ NOT detected. You should upgrade to Python 3.10 or greater to get better performance")
        else:
            if (self.verbosity['debug']):
                print("Python 3.10+ detected.")
        self._initialized = False
        if "load" in kwargs:
            fmt = 'pickle'
            if "fmt" in kwargs:
                fmt=kwargs.get('fmt')
            self._init_data()
            self.result = {}
            self.load(filename=kwargs.get('load'),fmt=fmt)
            return
        self._init_data()
        self._init_task()
        if len(kwargs)>0:
            if "df" in kwargs:
                self._prep_data(kwargs.get("df"))
            else:
                print("Missing dataframe. Cannot initialize.")
                self._initialized=False
                return
            proc=kwargs.get("proc",None)
            if not(proc==None):
                self._calculate(**kwargs)
            else:
                if self.verbosity['debug']:
                    print ("INFO: just initialized")
                res={}
                datalabels = {}
                datalabels["varname"]=self.data["varname"]
                datalabels["catnames"]=self.data["catnames"]
                res["datalabels"]=datalabels
                self.result = res

        self._initialized = True
        if self.use_cache:
            self.save(self.cache_fname,savedata=self.cache_also_data,embeddata=False)
            print(f"CACHE: results cache saved into {self.cache_fname}")

    def _set_cache_dir(self, opts):
        """Cache folder and whether it has to be private: options, then environment variables, then a folder in TEMP."""
        # On Windows, Temp folder is in user folder
        posix = hasattr(os, 'getuid')
        path = opts.get('cache_dir') or os.environ.get('CLEVERMINER_CACHE_DIR')
        default = os.path.join(tempfile.gettempdir(), f'clm_cache_{os.getuid()}' if posix else 'clm_cache')
        self.cache_dir = os.path.abspath(os.path.expanduser(path or default))
        if 'cache_private' in opts:
            self.cache_private = opts['cache_private']
            if self.cache_private and not posix:
                print("Note: option cache_private has no effect on Windows, access depends on the location of the cache folder only.")
        elif opts.get('cache_dir'):
            # a setting for a shared folder does not switch off the check of a folder chosen in the task
            self.cache_private = True
        else:
            value = os.environ.get('CLEVERMINER_CACHE_PRIVATE') or '1'
            if value not in ('0', '1'):
                raise ValueError(f"Environment variable CLEVERMINER_CACHE_PRIVATE has invalid value '{value}'. Allowed values are 0 and 1.")
            self.cache_private = value == '1'
        if not self.cache_private and not path:
            raise ValueError("The default cache folder is always private. To use a folder that is not private (cache_private is False or CLEVERMINER_CACHE_PRIVATE is 0), set it in option cache_dir or environment variable CLEVERMINER_CACHE_DIR.")

    def _prepare_cache_dir(self):
        """Creates the cache folder and checks that other users cannot read or replace files in it."""
        path = self.cache_dir
        if not self.cache_private:
            if not os.path.isdir(path):
                raise ValueError(f"Cache folder {path} does not exist. A folder that is not private (cache_private is False) must be created before it is used.")
            return
        try:
            os.mkdir(path, 0o700)
        except FileExistsError:
            pass
        if not hasattr(os, 'getuid'):
            return
        # checked also when it was just created: another user could have been faster
        info = os.lstat(path)
        if not stat.S_ISDIR(info.st_mode) or info.st_uid != os.getuid():
            raise ValueError(f"Cache folder {path} is not a folder that belongs to you. Set option cache_dir or environment variable TMPDIR to a private folder, or ask the administrator.")
        if info.st_mode & 0o077:
            raise ValueError(f"Cache folder {path} is accessible to other users (permissions {stat.S_IMODE(info.st_mode):04o}, expected 0700). Delete the folder and run the task again; others may have replaced files in it. To share the folder with other users, set option cache_private to False.")

    def _get_hash(self,x):

        class NpEncoder(json.JSONEncoder):
            def default(self, obj):
                if isinstance(obj, np.integer):
                    return int(obj)
                if isinstance(obj, np.floating):
                    return float(obj)
                if isinstance(obj, np.ndarray):
                    return obj.tolist()
                if callable(obj):
                    #non-unique, non-chacheable; return always a different number
                    return time.time()
                
                return super(NpEncoder, self).default(obj)

        hash = hashlib.sha256(json.dumps(x, sort_keys=True,cls=NpEncoder).encode('utf-8')).hexdigest()
        return hash

    def _get_fast_hash(self, x):
        jd = pickle.dumps(x)
        print(f"...CALC THE HASH {datetime.now()}")
        hash = hashlib.md5(jd).hexdigest()
        return hash

    def _set_opts(self,opts):
        if "no_optimizations" in opts:
            self.options['optimizations'] = not(opts['no_optimizations'])
            print("No optimization will be made.")
        if "disable_progressbar" in opts:
            self.options['progressbar'] = False
            print("Progressbar will not be shown.")
        if "max_rules" in opts:
            self.options['max_rules'] = opts['max_rules']
        if "max_categories" in opts:
            self.options['max_categories'] = opts['max_categories']
            if self.verbosity['debug'] == True:
                print(f"Maximum number of categories set to {self.options['max_categories']}")
        if "no_automatic_data_conversions" in opts:
            self.options['automatic_data_conversions'] = not(opts['no_automatic_data_conversions'])
            print("No automatic data conversions will be made.")
        if "keep_df" in opts:
            self.options['keep_df'] = opts['keep_df']
        if "n_workers" in opts:
            self.options['n_workers'] = opts['n_workers']
        if "allow_repeated_attributes" in opts:
            self.options['allow_repeated_attributes'] = opts['allow_repeated_attributes']
        if "missing_values_handling" in opts:
            mode = opts['missing_values_handling']
            if isinstance(mode, str):
                mode = mode.lower()
            if mode not in ('none', 'delete', 'secured', 'optimistic'):
                raise ValueError(f"Option missing_values_handling has invalid value '{opts['missing_values_handling']}'. Allowed values are 'none', 'delete', 'secured' and 'optimistic'.")
            self.options['missing_values_handling'] = mode

    def _init_data(self):
        #preprocessed data & initialized task
        self.data = {}
        self.data["varname"] = []
        self.data["catnames"] = []
        self.data["vtypes"]=[] #vtype; 0 for any expept category, 1=category
        self.data["dm"] = []
        self.data["rows_count"] = int(0)
        self.data["data_prepared"] = 0

    def _init_task(self):
        #computational information
        self.miner = None
        if self.kwargs is not None and "opts" in self.kwargs:
            self._set_opts(self.kwargs.get("opts"))
        self.cedent = {
            'cedent_type': 'none',
            'defi': {},
            'num_cedent': 0,
            'trace_cedent': [],
            'trace_cedent_asindata': [],
            'traces': [],
            'generated_string': '',
            'rule':{},
            'filter_value': int(0)}
        self.task_actinfo = {
            'proc': '',
            'cedents_to_do': [],
            'cedents': []} #list of cedents
        self.rulelist = []
        self.stats['total_cnt'] = 0
        self.stats['total_valid'] = 0
        self.stats['control_number'] = 0
        self.result = {}
        self.hidearray = None
        self._opt_base = None
        self._opt_relbase = None
        self._opt_base1 = None
        self._opt_relbase1 = None
        self._opt_base2 = None
        self._opt_relbase2 = None
        qq=None
        if not(self.kwargs == None):
            qq= self.kwargs.get("quantifiers",None)
            if not(qq==None):
                for q in qq.keys():
                    if q.upper() == 'BASE':
                        self._opt_base = qq.get(q)
                    if q.upper() == 'RELBASE':
                        self._opt_relbase = qq.get(q)
                    if (q.upper() == 'FRSTBASE') | (q.upper() == 'BASE1'):
                        self._opt_base1 = qq.get(q)
                    if (q.upper() == 'SCNDBASE') | (q.upper() == 'BASE2'):
                        self._opt_base2 = qq.get(q)
                    if (q.upper() == 'FRSTRELBASE') | (q.upper() == 'RELBASE1'):
                        self._opt_relbase1 = qq.get(q)
                    if (q.upper() == 'SCNDRELBASE') | (q.upper() == 'RELBASE2'):
                        self._opt_relbase2 = qq.get(q)
            else:
                print("Warning: no quantifiers found. Optimization will not take place (1)")
        else:
            print("Warning: no quantifiers found. Optimization will not take place (2)")

    def mine(self,**kwargs):
        """
        Runs a mining task on a prepared data set.
        :param kwargs: list of keyword arguments. List is the same as for mining task with default constructor.
        :return: a dictionary with task summary, task processing statistics, ruleset and variable information.
        """
        if not(self._initialized):
            print("Class NOT INITIALIZED. Please call constructor with dataframe first")
            return
        self.kwargs = None
        if len(kwargs) > 0:
            self.kwargs = kwargs
        self._init_task()
        if len(kwargs)>0:
            proc=kwargs.get("proc",None)
            if not(proc==None):
                self._calc_all(**kwargs)
            else:
                print ("Rule mining procedure missing")

    def _get_ver(self):
        return self.version_string

    def _print_disclaimer(self):
        print(f"Cleverminer version {self._get_ver()}.")

    def _automatic_data_conversions(self,df):
        for i in range(len(df.columns)):
            if self.verbosity['debug']:
                print(f"#{i}: {df.columns[i]} : {df.dtypes[i]}.")
            try:
                df[df.columns[i]] = df[df.columns[i]].astype(str).astype(float)
                if self.verbosity['debug']:
                    print(f"CONVERTED TO FLOATS #{i}: {df.columns[i]} : {df.dtypes[i]}.")
                lst2 = pd.unique(df[df.columns[i]])
                is_int = True
                for val in lst2:
                    if val % 1 != 0:
                        is_int = False
                if is_int:
                    df[df.columns[i]] = df[df.columns[i]].astype(int)
                    if self.verbosity['debug']:
                        print(f"CONVERTED TO INT #{i}: {df.columns[i]} : {df.dtypes[i]}.")
                lst3 = pd.unique(df[df.columns[i]])
                cat_type = CategoricalDtype(categories=lst3.sort(), ordered=True)
                df[df.columns[i]] = df[df.columns[i]].astype(cat_type)
                if self.verbosity['debug']:
                    print(f"CONVERTED TO CATEGORY #{i}: {df.columns[i]} : {df.dtypes[i]}.")

            except:
                if self.verbosity['debug']:
                    print("...cannot be converted to int")
                try:
                    values = df[df.columns[i]].unique()
                    if self.verbosity['debug']:
                        print(f"Values: {values}")
                    is_ok = True
                    extracted = []
                    for val in values:
                        res = re.findall(r"-?\d+", val)
                        if len(res) > 0:
                            extracted.append(int(res[0]))
                        else:
                            is_ok = False
                    if self.verbosity['debug']:
                        print(f"Is ok: {is_ok}, extracted {extracted}")
                    if is_ok:
                        extracted_sorted = copy.deepcopy(extracted)
                        extracted_sorted.sort()
                        sorted_list = []
                        for nb in extracted_sorted:
                            idx = extracted.index(nb)
                            sorted_list.append(values[idx])
                        if self.verbosity['debug']:
                            print(f"Sorted list: {sorted_list}")
                        cat_type = CategoricalDtype(categories=sorted_list, ordered=True)
                        df[df.columns[i]] = df[df.columns[i]].astype(cat_type)
                except:
                    if self.verbosity['debug']:
                        print("...cannot extract numbers from all categories")

    def _known_values(self, df, col, is_missing):
        # Categorical version of a column with missing values: categories and their order come from
        # the known values only, missing cells belong to no category.
        part = df.loc[~is_missing, [col]].copy()
        if self.options['automatic_data_conversions']:
            self._automatic_data_conversions(part)
        if part[col].dtype.name != 'category':
            part[col] = part[col].apply(str)
        known = part[col].astype('category')
        codes = np.full(len(df), -1)
        codes[~is_missing] = known.cat.codes
        return pd.Categorical.from_codes(codes, dtype=known.dtype)

    def _prep_data(self,df):
        print("Starting data preparation ...")
        self._init_data()
        self.stats['start_prep_time'] = time.time()
        missing = {col: df[col].isna().to_numpy() for col in df.columns if df[col].isna().any()}
        self.data["missing_as_unknown"] = self.options['missing_values_handling'] != 'none'
        known_values = {}
        if self.data["missing_as_unknown"]:
            for col in list(missing):
                if missing[col].all():
                    print(f"WARNING: attribute {col} has no known value, will be ignored.")
                    del df[col], missing[col]
                else:
                    known_values[col] = self._known_values(df, col, missing[col])
        elif missing:
            print(f"Warning: there are missing values in {', '.join(map(str, missing))}. In columns with text they are mined as a category of their own, in numeric and categorical columns they belong to no category. See option 'missing_values_handling'.")
        if self.options['automatic_data_conversions']:
            print("Automatically reordering numeric categories ...")
            self._automatic_data_conversions(df)
            print("Automatically reordering numeric categories ...done")
        for col in known_values:
            df[col] = known_values[col]
        self.data["rows_count"]=df.shape[0]
        # Missing values handling: one bit per row cannot say that it is unknown whether a literal holds, so
        # every mask has two bits per row. Example for the literal A(x):
        #
        #   row  A        certain_bits  possible_bits
        #   1    x        1             1              holds
        #   2    y        0             0              does not hold
        #   3    missing  0             1              unknown
        #
        # Both are in one integer: certain_bits are the lower rows_count bits, possible_bits the upper ones.
        # AND and OR work on both at once, negation is in _negate. Data without missing values (or with
        # missing values not handled) have certain_bits only.
        self.data["has_possible_bits"] = len(known_values) > 0
        self._trail_minus1 = (1 << df.shape[0] * (2 if self.data["has_possible_bits"] else 1)) - 1
        for col in df.select_dtypes(exclude=['category']).columns:
            df[col] = df[col].apply(str)
        try:
            unique_counts = pd.DataFrame.from_records([(col, df[col].nunique()) for col in df.columns],
                                                  columns=['Column_Name', 'Num_Unique']).sort_values(by=['Num_Unique'])
        except:
            print("Error in input data, probably unsupported data type. Will try to scan for column with unsupported type.")
            colname = ""
            try:
                for col in df.columns:
                    colname = col
                    print(f"...column {col} has {int(df[col].nunique())} values")
            except:
                raise ValueError(f"... detected : column {colname} has unsupported type: {type(df[col])}.")
            raise ValueError(f"Error in data profiling - attribute with unsupported type not detected. Please profile attributes manually, only simple attributes are supported.")


        if self.verbosity['hint']:
            print("Quick profile of input data: unique value counts are:")
            print(unique_counts)
            for col in df.columns:
                if df[col].nunique() < self.options['max_categories']:
                    df[col] = df[col].astype('category')
                else:
                    print(f"WARNING: attribute {col} has more than {self.options['max_categories']} values, will be ignored.\r\n If you haven't set maximum number of categories and you really need more categories and you know what you are doing, please use max_categories option to increase allowed number of categories.")
                    del df[col]
        #check if there is too many categories
        for col in df.columns:
            if df[col].nunique() > self.options['max_categories']:
                print(f"WARNING: attribute {col} has more than {self.options['max_categories']} values, will be ignored.\r\n If you haven't set maximum number of categories and you really need more categories and you know what you are doing, please use max_categories option to increase allowed number of categories.")
                del df[col]
        if self.options['keep_df']:
            if self.verbosity['debug']:
                print("Keeping df.")
            self.df=df
        print("Encoding columns into bit-form...")
        i = 0
        tot = 0
        for column in df:
            if self.verbosity['debug']:
                print('Column: ' +column + ' @ ' + str(time.time()))
            if self.verbosity['debug']:
                print('Column: ' +column)
            self.data["varname"].append(column)
            dfc = pd.get_dummies(df[column])
            vtype = 0
            if(df.dtypes[column].name=='category'):
                vtype = 1
            self.data["vtypes"].append(vtype)
            if self.verbosity['debug']:
                print(dfc)
                print(df[column])
            j = 0
            catname = []
            dmc = []
            if self.data["has_possible_bits"]:
                unknown = 0
                if column in missing:
                    unknown = int.from_bytes(np.packbits(missing[column], bitorder='little'), byteorder='little')
            if self.verbosity['debug']:
                print('...starting categories ' + str(time.time()))
            for col2 in dfc:
                if self.verbosity['debug']:
                    print('....category : ' + str(col2) + ' @ ' + str(time.time()))
                catname.append(col2)
                binval=int(0)
                colmat = dfc[col2].values
                if self.verbosity['debug']:
                    print(colmat.ndim)
                lst = np.packbits(colmat,bitorder='little')
                binval=int.from_bytes(lst,byteorder='little')
                if self.data["has_possible_bits"]:
                    binval |= (binval | unknown) << self.data["rows_count"]
                dmc.append(binval)

                if self.verbosity['debug']:

                    for i2 in range(self.data["rows_count"]):
                        if colmat[i2] > 0:
                            binval += 1 << i2
                            dmc.append(binval)


                    print('....category ATTEMPT 2: ' + str(col2)+ " @ " + str(time.time()))
                    binval2=int(0)
                    tmp=int(1)
                    for i2 in range(self.data["rows_count"]):
                        if colmat[i2] > 0:
                            binval2 += tmp
                            tmp *= 2
                            tmp = tmp << 1
                            print(str(binval==binval2) + " @ " + str(time.time()))
                j+=1
                tot+=1
                if self.verbosity['debug']:
                    print(catname)
            self.data["catnames"].append(catname)
            self.data["dm"].append(dmc)

        print("Encoding columns into bit-form...done")
        if self.verbosity['hint']:
            print(f"List of attributes for analysis is: {self.data['varname']}")
            print(f"List of category names for individual attributes is : {self.data['catnames']}")
        if self.verbosity['debug']:
            print (f"List of vtypes is (all should be 1) : {self.data['vtypes']}")
        self.data["data_prepared"] = 1
        print("Data preparation finished.")
        if self.verbosity['debug']:
            print('Number of variables : ' + str(len(self.data["dm"])))
            print('Total number of categories in all variables : ' + str(tot))
        self.stats['end_prep_time'] = time.time()
        if self.verbosity['debug']:
            print('Time needed for data preparation : ', str(self.stats['end_prep_time'] - self.stats['start_prep_time']))

    def _calc_all(self,**kwargs):
        if "df" in kwargs:
            self._prep_data(self.kwargs.get("df"))
        if not(self._initialized):
            print("ERROR: dataframe is missing and not initialized with dataframe")
        else:
            self._calculate(**kwargs)

    def _check_cedents(self,lst,**kwargs):
        res = True
        if (kwargs.get('quantifiers', None) == None):
            print(f"Error: missing quantifiers.")
            res = False
            return res
        if (type(kwargs.get('quantifiers')) != dict):
            print(f"Error: quantifiers are not dictionary type.")
            res = False
            return res

        for item in lst:
            if (kwargs.get(item,None)==None):
                print(f"Error: cedent {item} is missing in parameters.")
                res = False
                return res
            cedent_def = kwargs.get(item)
            if (cedent_def.get('minlen'),None) ==None:
                print(f"Error: cedent {item} has no minimal length specified.")
                res=False
                return res
            if not(type(cedent_def.get('minlen')) is int):
                print(f"Error: cedent {item} has invalid type of minimal length ({type(cedent_def.get('minlen'))}).")
                res = False
                return res
            if (cedent_def.get('maxlen'), None) == None:
                print(f"Error: cedent {item} has no maximal length specified.")
                res = False
                return res
            if not(type(cedent_def.get('maxlen')) is int):
                print(f"Error: cedent {item} has invalid type of maximal length.")
                res = False
                return res
            if (cedent_def.get('type'), None) == None:
                print(f"Error: cedent {item} has no type specified.")
                res = False
                return res
            if not((cedent_def.get('type')) in (['con','dis'])):
                print(f"Error: cedent {item} has invalid type. Allowed values are 'con' and 'dis'.")
                res = False
                return res
            if (cedent_def.get('attributes'), None) == None:
                print(f"Error: cedent {item} has no attributes specified.")
                res = False
                return res
            if not self._check_attributes(item, cedent_def.get('attributes'), []):
                res = False
                return res
        return res

    def _check_attributes(self, item, attributes, names):
        # Validates one list of a cedent (the cedent itself or a group),
        # recursing into groups; names collects the attributes seen so far
        # in this cedent to detect repeated attributes.
        res = True
        for attr in attributes:
            if attr.get('name') is None and 'attributes' in attr:
                if not((attr.get('type')) in (['con','dis'])):
                    print(f"Error: cedent {item} has a group with invalid type. Allowed values are 'con' and 'dis'.")
                    return False
                if not(type(attr.get('minlen')) is int) or not(type(attr.get('maxlen')) is int):
                    print(f"Error: cedent {item} has a group without integer minimal and maximal length.")
                    return False
                if not(type(attr.get('attributes')) is list) or len(attr.get('attributes')) == 0:
                    print(f"Error: cedent {item} has a group with no attributes.")
                    return False
                if not self._check_attributes(item, attr.get('attributes'), names):
                    return False
                continue
            if (attr.get('name'), None) == None:
                print(f"Error: cedent {item} / attribute {attr} has no 'name' attribute specified.")
                res = False
                return res
            if not((attr.get('name')) in self.data["varname"]):
                print(f"Error: cedent {item} / attribute {attr.get('name')} not in variable list. Please check spelling.")
                res = False
                return res
            if (attr.get('type'), None) == None:
                print(f"Error: cedent {item} / attribute {attr.get('name')} has no 'type' attribute specified.")
                res = False
                return res
            if not((attr.get('type')) in (['rcut','lcut','seq','subset','one','list'])):
                print(f"Error: cedent {item} / attribute {attr.get('name')} has unsupported type {attr.get('type')}. Supported types are 'subset','seq','lcut','rcut','one','list'.")
                res = False
                return res
            if (attr.get('minlen'), None) == None:
                print(f"Error: cedent {item} / attribute {attr.get('name')} has no minimal length specified.")
                res = False
                return res
            if not (type(attr.get('minlen')) is int):
                if not(attr.get('type')=='one' or attr.get('type')=='list'):
                    print(f"Error: cedent {item} / attribute {attr.get('name')} has invalid type of minimal length.")
                    res = False
                    return res
            if (attr.get('maxlen'), None) == None:
                print(f"Error: cedent {item} / attribute {attr.get('name')} has no maximal length specified.")
                res = False
                return res
            if not (type(attr.get('maxlen')) is int):
                if not(attr.get('type')=='one' or attr.get('type')=='list'):
                    print(f"Error: cedent {item} / attribute {attr.get('name')} has invalid type of maximal length.")
                    res = False
                    return res
            if attr.get('type') in ('one', 'list'):
                categories = self.data["catnames"][self.data["varname"].index(attr.get('name'))]
                values = [attr.get('value')] if attr.get('type') == 'one' else attr.get('value')
                if not isinstance(values, (list, tuple)):
                    print(f"Error: cedent {item} / attribute {attr.get('name')} of type 'list' needs a list in 'value'.")
                    return False
                for value in values:
                    if value not in categories:
                        print(f"Error: cedent {item} / attribute {attr.get('name')} has not value '{value}'. Available values are {categories}.")
                        return False
            if attr.get('name') in names and not self.options['allow_repeated_attributes']:
                print(f"Error: cedent {item} / attribute {attr.get('name')} is used more than once. Set option 'allow_repeated_attributes' to allow it.")
                return False
            names.append(attr.get('name'))
        return res

    def _warn_unknown_names(self, kwargs):
        for name in kwargs.get('opts') or {}:
            if name not in self._known_options:
                print(f"Warning: unknown option '{name}' is ignored. Known options: {', '.join(sorted(self._known_options))}.")
        proc = kwargs.get('proc')
        if proc in MINER_REGISTRY:
            known = MINER_REGISTRY[proc].quantifier_names
            for name in kwargs.get('quantifiers') or {}:
                if name.upper() not in known and name not in known:
                    print(f"Warning: quantifier '{name}' is not used by {proc} and is ignored.")

    def _check_missing_values_handling(self):
        mode = self.options['missing_values_handling']
        if (mode != 'none') != self.data.get("missing_as_unknown", False):
            print("Error: data were prepared for a different missing_values_handling. Set the option when the dataframe is passed; later only 'delete', 'secured' and 'optimistic' can be interchanged.")
            return False
        if mode != 'none' and not self.miner.handles_missing_values:
            print(f"Error: missing_values_handling '{mode}' is not supported by {self.proc}.")
            return False
        return True

    def _calculate(self, **kwargs):
        self._warn_unknown_names(kwargs)
        if self.data["data_prepared"] == 0:
            print("Error: data not prepared")
            return
        self.kwargs = kwargs
        self.proc = kwargs.get('proc')
        self.quantifiers = kwargs.get('quantifiers')
        #prepare task
        self._init_task()
        self.stats['start_proc_time'] = time.time()
        self.task_actinfo['cedents_to_do'] = []
        self.task_actinfo['cedents']=[]

        self.miner = get_miner(self.proc, self)
        if self.miner is None:
            return
        if not self._check_missing_values_handling():
            return
        if not self.miner.initialize(kwargs):
            return
        print("Will go for ",kwargs.get("proc"))


        self.task_actinfo['optim'] = {}
        can_optim= True
        for cd in self.task_actinfo['cedents_to_do']:
            try:
                defi = self.kwargs.get(cd)
                if self.verbosity['debug']:
                    print(defi)
                    print(f"...cedent {cd} is type {defi.get('type')}")
                    print(f"Will check cedent type {cd} : {defi.get('type')}")
                if defi.get('type')  !='con':
                    can_optim = False
                    if self.verbosity['debug']:
                        print(f"Cannot optim due to cedent type {cd} : {defi.get('type')}")
            except:
                abc = 1<2

        if self.options['optimizations'] == False:
            can_optim=False
        optim = {}
        optim['only_con'] = can_optim
        self.task_actinfo['optim'] = optim
        self._can_optimize = can_optim and self.options['optimizations']


        #prepare data - data should be already prepared
        if self.verbosity['debug']:
            print("Starting to prepare data.")
            self._prep_data(self.data.df)
            self.stats['mid1_time'] = time.time()
            self.quantifiers = kwargs.get('self.quantifiers')
        print("Starting to mine rules.")
        sys.stdout.flush()
        time.sleep(0.01)
        self.progress_lower=0
        self.progress_upper=100
        _n_workers = self.options.get('n_workers', 1)
        if _n_workers > 1 and 'fork' not in multiprocessing.get_all_start_methods():
            # workers get the prepared data by inheriting this process (fork); a platform without fork mines serially
            print("Parallel mining needs the 'fork' start method, which this platform does not have; mining with 1 worker.")
            print("For long tasks, run CleverMiner under WSL2 (Windows Subsystem for Linux), where parallel mining works.")
            _n_workers = 1
        if _n_workers > 1:
            print(f"Mining with {_n_workers} parallel workers.")
            sys.stdout.flush()
            self._run_parallel(_n_workers)
        else:
            if self.options['progressbar']:
                widgets = [progressbar.Percentage(), progressbar.Bar(), progressbar.Timer()]
                self.bar = progressbar.ProgressBar(widgets=widgets,max_value=100,fd=sys.stdout).start()
                self.bar.update(0)
            self._start_cedent(self.task_actinfo,self.progress_lower,self.progress_upper)
            if self.options['progressbar']:
                self.bar.update(100)
                self.bar.finish()
        self.stats['end_proc_time'] = time.time()
        print("Done. Total verifications : " + str(self.stats['total_cnt']) + ", rules "+str(self.stats['total_valid'])
              + ", times: prep " + "{:.2f}".format(self.stats['end_prep_time'] - self.stats['start_prep_time']) + "sec, processing " + "{:.2f}".format(
            self.stats['end_proc_time'] - self.stats['start_proc_time'])+ "sec")
        res = {}
        taskinfo={}
        taskinfo["guid"]=self.guid
        taskinfo["task_type"]=kwargs.get('proc')
        taskinfo["target"]=kwargs.get('target')
        taskinfo["self.quantifiers"]=self.quantifiers
        if kwargs.get('cond')!=None:
            taskinfo['cond']=kwargs.get('cond')
        if kwargs.get('ante')!=None:
            taskinfo['ante']=kwargs.get('ante')
        if kwargs.get('succ')!=None:
            taskinfo['succ']=kwargs.get('succ')
        if kwargs.get('opts')!=None:
            taskinfo['opts']=kwargs.get('opts')
        if self.df is None:
            taskinfo['rowcount']=self.data["rows_count"]
        else:
            taskinfo['rowcount'] = len(self.df.index)
        res["taskinfo"]=taskinfo
        summ={}
        summ["total_verifications"]=self.stats['total_cnt']
        summ["valid_rules"]=self.stats['total_valid']
        summ["total_verifications_with_opt"]=self.stats['total_ver']
        summ["time_prep"] = self.stats['end_prep_time'] - self.stats['start_prep_time']
        summ["time_processing"] = self.stats['end_proc_time'] - self.stats['start_proc_time']
        summ["time_total"] = self.stats['end_prep_time'] - self.stats['start_prep_time'] + self.stats['end_proc_time'] - self.stats['start_proc_time']
        res["summary_statistics"]=summ
        res["rules"] = self.rulelist
        datalabels = {}
        datalabels["varname"]=self.data["varname"]
        datalabels["catnames"]=self.data["catnames"]
        res["datalabels"]=datalabels
        self.result = res

