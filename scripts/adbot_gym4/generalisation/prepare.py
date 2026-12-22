import json
import sys
from material import records, payload

json.dump([payload(x) for k in sys.argv[1:] for x in records(k)],sys.stdout)
