import copy


class _recursion_mixin:
    def _bitcount(self,n):
        res=None
        if (self._is_py310):
            res = n.bit_count()
        else:
            res = bin(n).count("1")
        return res

    def _negate(self, mask):
        # Negation of a literal or group. Without missing values handling, it is the complement of the mask.
        # With missing values handling, the mask has certain_bits and possible_bits (see the example in
        # _prep_data) and a row with a missing value must stay unknown in the negation as well:
        #   NOT A(x) certainly holds where A(x) is not possible,
        #   NOT A(x) is possible where A(x) does not certainly hold.
        # So after the complement, certain_bits and possible_bits change places.
        mask = self._trail_minus1 & ~mask
        if self.data.get("has_possible_bits"):
            n = self.data["rows_count"]
            mask = (mask >> n) | ((mask & ((1 << n) - 1)) << n)
        return mask

    def _verify_opt(self,task_actinfo,act_cedent,v_tot=None):
        self.stats['total_ver'] +=1
        if not self._can_optimize:
            return False
        if v_tot is None:
            v_tot = self._trail_minus1
            for c in self.task_actinfo['cedents']:
                ct = c['cedent_type']
                if ct != 'frst' and ct != 'scnd':
                    v_tot &= c['filter_value']
        if self.data.get("has_possible_bits"):
            v_tot = self.miner.mask_for_pruning(v_tot)
        base = self._bitcount(v_tot)
        return self.miner.can_skip(base)

    def _print(self,act_cedent,_trace_cedent,_traces):
        if (len(_trace_cedent))!=len(_traces):
            print("DIFF IN LEN for following cedent : "+ str(len(_trace_cedent))+ " vs "+str(len(_traces)))
            print("trace cedent : " + str(_trace_cedent) + ", traces " + str(_traces))
        d = {}
        trace_cedent_asindata =[]
        flat_traces = []
        attrs = act_cedent['defi'].get('attributes')
        parts = [self._print_child(attrs[_trace_cedent[i]], _traces[i], d, trace_cedent_asindata, flat_traces)
                 for i in range(len(_trace_cedent))]
        joiner = ' & ' if act_cedent['defi'].get('type') == 'con' else ' | '
        return joiner.join(parts),d,trace_cedent_asindata,flat_traces

    def _print_child(self, adef, trace, d, trace_cedent_asindata, flat_traces):
        # trace is the category list of an attribute, or [payload] of a group
        # (see _gen_group). Variables inside groups are appended to the flat
        # d / trace_cedent_asindata / flat_traces, so the per-variable rule
        # accessors work for nested cedents too.
        if 'attributes' in adef:
            parts = [self._print_child(adef['attributes'][ci], ct, d, trace_cedent_asindata, flat_traces)
                     for ci, ct in trace[0]]
            s = '(' + (' & ' if adef.get('type') == 'con' else ' | ').join(parts) + ')'
        else:
            pos_in_data = self.data["varname"].index(adef.get('name'))
            d2 = [str(self.data["catnames"][pos_in_data][i1]) for i1 in trace]
            s = self.data["varname"][pos_in_data] + '(' + ' '.join(d2) + ')'
            d[self.data["varname"][pos_in_data]] = d2
            trace_cedent_asindata.append(pos_in_data)
            flat_traces.append(list(trace))
        if adef.get('neg'):
            s = 'NOT ' + s
        return s

    def _print_hypo(self,rule):
        self.print_rule(rule)

    def _print_rule(self, rule):
        if self.verbosity['print_rules']:
            print('Rules info : ' + str(rule['params']))
            for c in self.task_actinfo['cedents']:
                print(c['cedent_type'] + ' = ' + c['generated_string'])

    def _genvar(self,task_actinfo,act_cedent,_trace_cedent,_traces,_condc,_minlenc,_maxlenc,_progress_lower,_progress_upper):
        _progress_step=0
        _mandatory_var_list = act_cedent['forced']
        if act_cedent['num_cedent']>0:
            _progress_step=(_progress_upper-_progress_lower)/act_cedent['num_cedent']
        if act_cedent['num_cedent']==0:
            if len(task_actinfo['cedents_to_do']) > len(task_actinfo['cedents']):
                s,d,tc,_ = self._print(act_cedent, _trace_cedent, _traces)
                act_cedent['generated_string'] = s
                act_cedent['rule'] = d
                act_cedent['filter_value'] = self._trail_minus1
                act_cedent['traces'] = []
                act_cedent['trace_cedent'] = []
                act_cedent['trace_cedent_asindata'] = []
                task_actinfo['cedents'].append(act_cedent)
                _trace_cedent.append(None)
                self._start_cedent(task_actinfo, _progress_lower ,_progress_upper)
                task_actinfo['cedents'].pop()


        _ced_type = act_cedent['cedent_type']
        _constraint = self._split_constraints.get(_ced_type)
        _prefix = _constraint['prefix'] if _constraint is not None else None
        _depth = len(_trace_cedent)
        _candidates = []
        for idx in range(act_cedent['num_cedent']):
            # a forced child cannot be skipped: every forced index below idx
            # must already be in the cedent
            _has_mandatories = True
            for idx2 in _mandatory_var_list:
                if idx2 < idx and idx2 not in _trace_cedent:
                    _has_mandatories = False

            if (len(_trace_cedent)==0 or idx > _trace_cedent[-1]) and _has_mandatories:# or ('force' in act_cedent['defi'].get('attributes')[idx] and act_cedent['defi'].get('attributes')[idx].get('force')):
                if _prefix is not None and _depth < len(_prefix) and idx != _prefix[_depth]:
                    continue
                _candidates.append(idx)

        if _prefix is None or _depth >= len(_prefix):
            _candidates = self._maybe_split_generic(_ced_type, _depth, _candidates)

        for idx in _candidates:
                _trace_cedent.append(idx)
                if 'attributes' in act_cedent['defi'].get('attributes')[idx]:
                    # a group is one child whose "categories" are its formulas
                    _minlen = 1
                    _maxlen = 1
                    _type = 'group'
                    attrib_count = 0
                else:
                    pos_in_data = self.data["varname"].index(act_cedent['defi'].get('attributes')[idx].get('name'))
                    _minlen = act_cedent['defi'].get('attributes')[idx].get('minlen')
                    _maxlen = act_cedent['defi'].get('attributes')[idx].get('maxlen')
                    _type = act_cedent['defi'].get('attributes')[idx].get('type')
                    attrib_count=len(self.data["dm"][pos_in_data])
                _trace=[]
                _traces.append(_trace)
                _cond=int(0)
                self._gencomb(task_actinfo,act_cedent,_trace_cedent,_traces,_trace,_condc,_cond,attrib_count,_type,_minlenc,_maxlenc,_minlen,_maxlen,_progress_lower+idx*_progress_step,_progress_lower+(idx+1)*_progress_step)
                _traces.pop()
                _trace_cedent.pop()

    def _cat_candidates(self, _adef, _type, _trace, attrib_count, _minlen, _maxlen, _val_list):
        # Categories that can extend _trace for one attribute; returns
        # (candidates, minlen, maxlen, val_list), or None when _trace cannot be extended.
        _lst = []
        if _type=="subset":
            if len(_trace)==0:
                _lst = range(attrib_count)
            else:
                _lst = range( _trace[-1]+1,attrib_count)
        elif _type=="seq":
            if len(_trace)==0:
                _lst = range(0, attrib_count - _minlen + 1)
            else:
                if _trace[-1]+1==attrib_count:
                    return None
                item = _trace[-1] +1
                _lst.append(item)
        elif _type=="lcut":
            if len(_trace)==0:
                item=0;
            else:
                if _trace[-1]+1==attrib_count:
                    return None
                item = _trace[-1] +1
            _lst.append(item)
        elif _type=="rcut":
            if len(_trace)==0:
                item=attrib_count-1;
            else:
                if _trace[-1]==0:
                    return None
                item = _trace[-1] -1
                if self.verbosity['debug']:
                    print ("Olditem: "+str(_trace[-1])+", Newitem : " + str(item))
            _lst.append(item)
        elif _type=="one":
            if len(_trace)==0:
                varindex = self.data["varname"].index(_adef.get('name'))
                try:
                    item = self.data["catnames"][varindex].index(_adef.get('value'))
                except:
                    raise ValueError(f"ERROR: attribute '{_adef.get('name')}' has not value '{_adef.get('value')}'")
                _lst.append(item)
                _minlen=1
                _maxlen=1
            else:
                print("DEBUG: one category should not have more categories")
                return None

        elif _type == "list":
            if _val_list is None:
                varindex = self.data["varname"].index(_adef.get('name'))
                trying_value = None
                _defined_val_list = []
                try:
                    itemlst = _adef.get('value')
                    for itm in itemlst:
                        trying_value = itm
                        item = self.data["catnames"][varindex].index(itm)
                        _defined_val_list.append(item)
                except:
                    raise ValueError(
                        f"ERROR: attribute '{_adef.get('name')}' has not value '{itm}'")
                _val_list = _defined_val_list
                _minlen = len(_val_list)
                _maxlen = len(_val_list)
            _lst.append(_val_list[len(_trace)])

        else:
            print("Attribute type " + _type + " not supported.")
            return None
        return _lst, _minlen, _maxlen, _val_list

    def _gen_attr(self, adef):
        # Yields (mask, categories) for every category set of one attribute
        # inside a group, in the same order _gencomb walks them.
        dm = self.data["dm"][self.data["varname"].index(adef.get('name'))]
        _trace = []
        def rec(mask, minlen, maxlen, val_list):
            cands = self._cat_candidates(adef, adef.get('type'), _trace, len(dm), minlen, maxlen, val_list)
            if cands is None:
                return
            lst, minlen, maxlen, val_list = cands
            for idx in lst:
                _trace.append(idx)
                m = mask | dm[idx]
                if len(_trace) >= minlen:
                    yield m, list(_trace)
                if len(_trace) < maxlen:
                    yield from rec(m, minlen, maxlen, val_list)
                _trace.pop()
        yield from rec(0, adef.get('minlen'), adef.get('maxlen'), None)

    def _gen_group(self, gdef):
        # Yields (mask, payload) for every formula of a group whose number of
        # direct children is within the group's minlen/maxlen. payload is a
        # list of (child index, child trace); a child trace is a category list
        # for an attribute and [payload] for a group. Children are picked in
        # increasing index order, like attributes in _genvar; a forced child
        # must be present in every formula. Each child's mask is negated if
        # the child has 'neg', then folded in with the group's operator.
        children = gdef['attributes']
        is_con = gdef.get('type') == 'con'
        forced = [i for i, c in enumerate(children) if c.get('force')]
        minlen = gdef.get('minlen')
        maxlen = gdef.get('maxlen')
        chosen = []
        def rec(start, mask):
            for idx in range(start, len(children)):
                chosen_idx = [ci for ci, _ in chosen]
                if any(f < idx and f not in chosen_idx for f in forced):
                    return
                cdef = children[idx]
                gen = self._gen_group(cdef) if 'attributes' in cdef else self._gen_attr(cdef)
                for cmask, ctrace in gen:
                    if 'attributes' in cdef:
                        ctrace = [ctrace]
                    if cdef.get('neg'):
                        cmask = self._negate(cmask)
                    m = (mask & cmask) if is_con else (mask | cmask)
                    chosen.append((idx, ctrace))
                    if len(chosen) >= minlen and all(f in chosen_idx or f == idx for f in forced):
                        yield m, list(chosen)
                    if len(chosen) < maxlen:
                        yield from rec(idx + 1, m)
                    chosen.pop()
        yield from rec(0, self._trail_minus1 if is_con else 0)

    def _gencomb(self,task_actinfo,act_cedent,_trace_cedent,_traces,_trace,_condc,_cond,attrib_count,_type,_minlenc,_maxlenc,_minlen,_maxlen,_progress_lower,_progress_upper,val_list=None):
        _adef = act_cedent['defi'].get('attributes')[_trace_cedent[-1]]
        if _type == 'group':
            _lst = self._gen_group(_adef)
            _val_list = None
            # the number of group formulas is not known upfront; the bar
            # advances only when the group's slice of the parent is done
            _progress_step = 0
            _dm_attr = None
        else:
            _cands = self._cat_candidates(_adef, _type, _trace, attrib_count, _minlen, _maxlen, val_list)
            if _cands is None:
                return
            _lst, _minlen, _maxlen, _val_list = _cands
            if len(_lst)>0:
                _progress_step = (_progress_upper-_progress_lower)/len(_lst)
            else:
                _progress_step=0
            _dm_attr = self.data["dm"][self.data["varname"].index(_adef.get('name'))]
        _neg = _adef.get('neg', False)

        _progress_step_no=0
        _v_prev = self._trail_minus1
        for c in self.task_actinfo['cedents']:
            if c['cedent_type'] != 'frst' and c['cedent_type'] != 'scnd':
                _v_prev &= c['filter_value']
        _cedent_is_set = act_cedent['cedent_type'] in ('frst', 'scnd')

        for idx in _lst:
                if _dm_attr is None:
                    _cond2, idx = idx
                else:
                    _cond2 = _cond | _dm_attr[idx]
                _trace.append(idx)
                _traces.pop()
                _traces.append(_trace)
                _to_verify = 1
                if (len(_trace_cedent)<_minlenc) or (act_cedent['forced'] and not all(f in _trace_cedent for f in act_cedent['forced'])):
                    _to_verify = -1
                    if self.verbosity['debug']:
                        print("DEBUG: will not verify, low cedent length")
                if (len(_traces[-1]) < _minlen):
                    _to_verify = 0
                    if self.verbosity['debug']:
                        print("DEBUG: will not verify, low attribute length")
                _lit = self._negate(_cond2) if _neg else _cond2
                _condc2 = 0
                if act_cedent['defi'].get('type')=='con':
                    _condc2 = _condc & _lit
                else:
                    _condc2 = _condc | _lit
                act_cedent['filter_value'] = _condc2
                task_actinfo['cedents'].append(act_cedent)
                _v_opt = _v_prev if _cedent_is_set else _v_prev & _condc2
                canskip = self._verify_opt(task_actinfo, act_cedent, _v_opt)
                if self.verbosity['debug']:
                    print(f"DEBUG: {_trace_cedent},{_minlenc}.")
                    if canskip:
                        print("DEBUG: Optimization: cutting")
                if not(canskip):
                    s,d,tc,ft = self._print(act_cedent, _trace_cedent, _traces)
                    act_cedent['generated_string'] = s
                    act_cedent['rule'] = d
                    act_cedent['traces'] = ft
                    act_cedent['trace_cedent'] = _trace_cedent[:]
                    act_cedent['trace_cedent_asindata'] = tc[:]
                    if self.verbosity['debug']:
                        print(f"TC :{act_cedent['trace_cedent_asindata']}")
                        print(f"DEBUG: {act_cedent['generated_string']}.")
                    if _to_verify==1:
                        if self.verbosity['debug']:
                            print("DEBUG: verifying")
                        if len(task_actinfo['cedents_to_do'])==len(task_actinfo['cedents']):
                            res, params = self.miner.verify(_condc2, _trace_cedent, _traces)
                            if res==True:
                                rule = {}
                                rule["rule_id"]=self.stats['total_valid']
                                rule["cedents_str"]={}
                                rule["cedents_struct"]={}
                                rule['traces']= {}
                                rule['trace_cedent_taskorder']= {}
                                rule['trace_cedent_dataorder']= {}
                                for c in task_actinfo['cedents']:
                                    if self.verbosity['debug']:
                                        print(c)
                                    rule['cedents_str'][c['cedent_type']] = c['generated_string']
                                    rule['cedents_struct'][c['cedent_type']] = c['rule']
                                    rule['traces'][c['cedent_type']] = c['traces']
                                    rule['trace_cedent_taskorder'][c['cedent_type']] = c['trace_cedent']
                                    rule['trace_cedent_dataorder'][c['cedent_type']] = c['trace_cedent_asindata']
                                rule["params"] = params
                                if self.verbosity['debug']:
                                    rule["trace_cedent"] = copy.deepcopy(_trace_cedent)
                                self._print_rule(rule)
                                self.rulelist.append(rule)
                            self.stats['total_cnt'] += 1
                            self.stats['total_ver']+=1
                    if _to_verify>=1: #only when actual cedent has enough items
                        if len(task_actinfo['cedents_to_do']) > len(task_actinfo['cedents']):
                            self._start_cedent(task_actinfo,_progress_lower+_progress_step_no*_progress_step,_progress_lower+(_progress_step_no+0.33)*_progress_step)
                    task_actinfo['cedents'].pop()
                    if (not(_to_verify==0)) and (len(_trace_cedent) < _maxlenc):
                        self._genvar(task_actinfo,act_cedent,_trace_cedent,_traces,_condc2,_minlenc,_maxlenc,_progress_lower+(_progress_step_no+0.33)*_progress_step,_progress_lower+(_progress_step_no+0.66)*_progress_step)
                else:
                    task_actinfo['cedents'].pop()
                if len(_trace) < _maxlen:
                    self._gencomb(task_actinfo,act_cedent,_trace_cedent,_traces,_trace,_condc,_cond2,attrib_count,_type,_minlenc,_maxlenc,_minlen,_maxlen,_progress_lower+_progress_step*(_progress_step_no+0.66),_progress_lower+_progress_step*(_progress_step_no+1),_val_list)
                _trace.pop()
                _progress_step_no+=1
                if self.options['progressbar']:
                    self.bar.update(min(100,_progress_lower+_progress_step*_progress_step_no))
                if self.verbosity['debug']:
                    print(f"Progress : lower: {_progress_lower}, step: {_progress_step}, step_no: {_progress_step_no} overall: {_progress_lower+_progress_step*_progress_step_no}")

    def _start_cedent(self,task_actinfo,_progress_lower,_progress_upper):
        if len(task_actinfo['cedents_to_do'])>len(task_actinfo['cedents']):
            _trace_cedent = []
            _traces = []
            act_cedent={}
            act_cedent['cedent_type'] = task_actinfo['cedents_to_do'][len(task_actinfo['cedents'])]
            ced = act_cedent['cedent_type']
            if ((ced[-1] == '-') | (ced[-1] == '+')):
                ced = ced[:-1]

            act_cedent['defi'] = self.kwargs.get(ced)
            if (act_cedent['defi'] ==None):
                print ("Error getting cedent ",act_cedent['cedent_type'])
            _condc = int(0)
            act_cedent['num_cedent'] = len(act_cedent['defi'].get('attributes'))
            act_cedent['forced'] = [i for i, a in enumerate(act_cedent['defi'].get('attributes')) if a.get('force')]
            if (act_cedent['defi'].get('type') == 'con'):
                _condc = self._trail_minus1
            _minlen_c = act_cedent['defi'].get('minlen')
            _constraint = self._split_constraints.get(act_cedent['cedent_type'])
            if _constraint is not None:
                _minlen_c = max(_minlen_c, _constraint.get('min', 1))
            self._genvar(task_actinfo,act_cedent,_trace_cedent,_traces,_condc,_minlen_c,act_cedent['defi'].get('maxlen'),_progress_lower,_progress_upper)

