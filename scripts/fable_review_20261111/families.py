"""The five A2 mechanism families by setup_type name (one shared function, 2026-11-12; was an inline lambda in library_selection.py, look 279): sweep / fade / ib / break / other."""
import re
def family(setup_type):
    s = str(setup_type)
    return 'sweep' if 'SWEEP' in s else ('fade' if 'FADE' in s else ('ib' if s.startswith('IB_') else ('break' if re.search('BREAK|PNR|CONT', s) else 'other')))
def side(setup_type):
    s = str(setup_type)
    return 1 if re.search('LONG|BULLISH|_UP', s) else (-1 if re.search('SHORT|BEARISH|_DOWN', s) else 0)
