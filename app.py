# Entry point of the English app (https://vaf-tc-app.streamlit.app/).
# The app itself is in vaf_tc_core.py; this file only sets the default language.
# Users can switch to Japanese from the sidebar, or open it with ?lang=ja.
from vaf_tc_core import run

run(default_lang="en")
