def clm_vars(a, minlen=1, maxlen=3, type='con'):
    """
    Defines a partial statement for a list of variables to be used by CleverMiner - easy input of the list of variables for CleverMiner processing.
    :param array a list of names of variables
    :param int minlen: minimum length (minimum number of categories)
    :param int maxlen: maximum length (maximum number of categories)
    :return: a partial statement for a cleverminer procedure corresponding to a list of variables a
    :rtype: str
    """
    out = []
    for itm in a:
        if isinstance(itm, dict):
            d = itm
        else:
            d = {}
            d['name'] = itm
            d['type'] = 'subset'
            d['minlen'] = 1
            d['maxlen'] = 1
        out.append(d)
    tot = {}
    tot['attributes'] = out
    tot['minlen'] = minlen
    tot['maxlen'] = maxlen
    tot['type'] = type
    return tot

def clm_subset(v, minlen=1, maxlen=1):
    """
    Defines a subset (how many categories will be merged) for variable v - easy input of the variable for CleverMiner processing.
    :param str/int v name or index of the variable.
    :param int minlen: minimum length (minimum number of categories)
    :param int maxlen: maximum length (maximum number of categories)
    :return: a partial statement for a cleverminer procedure corresponding to a variable v
    :rtype: str
    """
    d = {}
    d['name'] = v
    d['type'] = 'subset'
    d['minlen'] = minlen
    d['maxlen'] = maxlen
    return d

def clm_seq(v, minlen=1, maxlen=2):
    """
    Defines a sequence (how many adjacent categories will be merged) for an ordinal variable v - easy input of the variable for CleverMiner processing.
    :param str/int v name or index of the variable.
    :param int minlen: minimum length (minimum number of categories)
    :param int maxlen: maximum length (maximum number of categories)
    :return: a partial statement for a cleverminer procedure corresponding to a variable v
    :rtype: str
    """
    d = {}
    d['name'] = v
    d['type'] = 'seq'
    d['minlen'] = minlen
    d['maxlen'] = maxlen
    return d

def clm_lcut(v, minlen=1, maxlen=2):
    """
    Defines a left cut (how many adjacent categories starting with the lowest one will be merged) for an ordinal variable v - easy input of the variable for CleverMiner processing.
    :param str/int v name or index of the variable.
    :param int minlen: minimum length (minimum number of categories)
    :param int maxlen: maximum length (maximum number of categories)
    :return: a partial statement for a cleverminer procedure corresponding to a variable v
    :rtype: str
    """
    d = {}
    d['name'] = v
    d['type'] = 'lcut'
    d['minlen'] = minlen
    d['maxlen'] = maxlen
    return d

def clm_rcut(v, minlen=1, maxlen=2):
    """
    Defines a right cut (how many adjacent categories ending with the highest one will be merged) for an ordinal variable v - easy input of the variable for CleverMiner processing.
    :param str/int v name or index of the variable.
    :param int minlen: minimum length (minimum number of categories)
    :param int maxlen: maximum length (maximum number of categories)
    :return: a partial statement for a cleverminer procedure corresponding to a variable v
    :rtype: str
    """
    d = {}
    d['name'] = v
    d['type'] = 'rcut'
    d['minlen'] = minlen
    d['maxlen'] = maxlen
    return d

