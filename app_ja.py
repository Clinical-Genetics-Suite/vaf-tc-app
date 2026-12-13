# 日本語版の入口（https://vaf-tc-app-ja.streamlit.app/）。
# アプリ本体は vaf_tc_core.py にあり、このファイルは既定の言語を決めるだけ。
# サイドバーで English に切り替えられる。?lang=en を付けて開いても英語になる。
from vaf_tc_core import run

run(default_lang="ja")
