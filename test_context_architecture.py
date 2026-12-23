"""The Context architecture (owner ruling 2026-12-23): global read-only
content is shared by identity (the Data layer); context information —
state compiled FROM the data — sits in its own layer (the Context layer)
and dies with the data it was compiled from.

Run from the repository root:  python3 test_context_architecture.py
"""
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

# The pure-Python core (the native extension, when installed, bypasses
# these layers): RHOELLA_ENGINE=ruby forces the reference path.
os.environ["RHOELLA_ENGINE"] = "ruby"

from rhoella import Cldr, clear_cldr_data, load_cldr_data, spellout
from rhoella.context import Context
from rhoella.data import Data

FIXTURES = ROOT / "fixtures" / "cldr"

# 1. The read-only data layer is shared by identity: the manifest, a
#    loaded artifact and a derived locale index are the same object on
#    every call.
load_cldr_data(FIXTURES)
assert spellout(3, locale="ja") == "三"
manifest = Cldr.manifest()
assert Cldr.manifest() is manifest, "manifest identity across calls"
rbnf_ja = Data.artifacts.get("rbnf/ja.json")
assert rbnf_ja is not None, "a loaded artifact is in the shared store"
assert Data.artifacts["rbnf/ja.json"] is rbnf_ja, "artifact identity"
locales = Cldr.rbnf_locales()
assert Cldr.rbnf_locales() is locales, "derived index identity across calls"
assert Data.indexes["rbnf"] is locales

# 2. The compiled state lives in the Context layer, never in Data:
#    spellout() compiled the ja group into Context.groups, and the
#    shared data layer carries no compiled state.
assert len(Context.groups) > 0, "compiled groups are in the Context layer"
assert not hasattr(Data, "groups"), "the Data layer carries no compiled state"
assert ("ja", "SpelloutRules") in Context.groups

# 3. A source change drops BOTH layers: the compiled state must not
#    survive the data it was compiled from, and nothing read from the
#    previous source may remain.
clear_cldr_data()
assert Data.reader is None
assert Data.manifest is None and len(Data.indexes) == 0
assert len(Data.artifacts) == 0, "the artifact store is cleared"
assert len(Context.groups) == 0, "compiled state is cleared with the data"

# 4. Re-attaching re-loads the data and compiles fresh state.
load_cldr_data(FIXTURES)
assert len(Context.groups) == 0, "compiled state is cleared with the data"
assert spellout(3, locale="ja") == "三"
assert len(Context.groups) > 0 and len(Data.artifacts) > 0

print("context architecture: 19 checks passed")
