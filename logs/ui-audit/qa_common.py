# -*- coding: utf-8 -*-
"""Shared QA setup for the Lanxu phase-2 suites.

The duty ledger lives on the server. Reset it before a suite so a previous
suite's reviews/issues cannot leak into a new run's expectations.
"""
import json
import urllib.request

BASE_URL = 'http://127.0.0.1:8077'


def reset_ops(base=BASE_URL):
    req = urllib.request.Request(base + '/api/ops/reset', data=b'', method='POST')
    with urllib.request.urlopen(req, timeout=8) as r:
        out = json.loads(r.read().decode('utf-8'))
    print('  [ops] reset ->', out)
    return out
