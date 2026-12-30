#!/usr/bin/env python3
"""Inserta properties.json dentro de template.html -> index.html (versión de prueba autocontenida)."""
import json, sys
tpl, data, out = sys.argv[1:4]
d = json.load(open(data, encoding="utf-8"))
js = json.dumps(d, ensure_ascii=False).replace("</", "<\\/")
open(out, "w", encoding="utf-8").write(open(tpl, encoding="utf-8").read().replace("/*DATA*/", js, 1))
print("ok", len(d["properties"]))
