"""Bounded replay of measured encoder-FK error; explicitly not an identified ink law."""
import json
from pathlib import Path
import numpy as np


def residual(scaling,axis,phase):
    if not .2<=scaling<=1 or axis not in (0,1) or not 0<=phase<=1:
        raise ValueError('Replay supports measured 20–100% settings and straight H/V strokes only')
    data=json.loads((Path(__file__).resolve().parents[1]/'config/empirical-traces.json').read_text())
    curves=sorted([t for t in data['traces'] if t['axis']==axis],key=lambda t:t['scaling'])
    values=[]
    for curve in curves:
        error=np.asarray(curve['error_m'])
        values.append([np.interp(phase,curve['phase'],error[:,i]) for i in range(3)])
    return np.array([np.interp(scaling,[c['scaling'] for c in curves],np.asarray(values)[:,i])
                     for i in range(3)])
