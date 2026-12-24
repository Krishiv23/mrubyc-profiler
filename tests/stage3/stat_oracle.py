"""Independent synthetic arithmetic. Final two fields are expected differences and median."""
import json
from fractions import Fraction as F
from pathlib import Path
from statistics import median, mean, variance

cases = json.loads(Path(__file__).with_name('stat_cases.json').read_text())
def reference():
    for name, data in cases.items():
        *pairs, expected, center = data
        assert [b-a if b is not None else None for a,b in pairs] == expected
        d = [F(x) for x in expected if x is not None]
        assert median(d) == F(center)
        print(name, 'synthetic', 'AB AB' if name=='J' else 'AB BA'[:len(pairs)*3-1],
              'included', [i+1 for i,x in enumerate(expected) if x is not None],
              'missing', [i+1 for i,x in enumerate(expected) if x is None],
              'delta',expected,'median',center,'mean',mean(d),'variance',variance(d) if len(d)>1 else 'SMALL_SAMPLE',
              'percent',[str(F(100*(b-a),a)) if a and b is not None else
                         'UNAVAILABLE' if b is None else 'ZERO_BASELINE' for a,b in pairs])
if __name__ == '__main__':
    reference()
