import os, shutil, tempfile
from pathlib import Path

# Dossier de données isolé: les tests ne touchent jamais à tes vraies données.
_tmp = tempfile.mkdtemp(prefix="netscope-test-")
shutil.copyfile(Path(__file__).resolve().parent.parent / "data" / "oui.json", Path(_tmp) / "oui.json")
os.environ["NETSCOPE_DATA"] = _tmp
os.environ["NETSCOPE_NO_BROWSER"] = "1"
