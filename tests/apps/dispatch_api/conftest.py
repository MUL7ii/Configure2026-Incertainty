import sys

from support import ROOT

APP = str(ROOT / "apps" / "dispatch-api")
if APP not in sys.path:
    sys.path.insert(0, APP)
