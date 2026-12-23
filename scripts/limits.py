"""Compare two closed intervals in a common unit and measurement state."""
from decimal import Decimal
import sys,json
def limits(n,lo,hi):
    n,lo,hi=map(Decimal,(n,lo,hi))
    if not all(x.is_finite() for x in (n,lo,hi)) or lo>hi:raise ValueError('invalid interval')
    return n+lo,n+hi
def compare(*values):
    a,b=limits(*values[:3])
    c,d=limits(*values[3:])
    status='equal' if (a,b)==(c,d) else 'disjoint' if b<c or d<a else 'inside' if a<=c and d<=b else 'exceeds'
    return dict(customer=[a,b],internal=[c,d],status=status,below=max(0,a-c),above=max(0,d-b))
if __name__=='__main__':
    if len(sys.argv)!=7:raise SystemExit('customer_nom lower_dev upper_dev internal_nom lower_dev upper_dev')
    print(json.dumps(compare(*sys.argv[1:]),default=str))
