"""The web page: one HTML document with its style and script, so that there is nothing else to serve or install."""
from .logo import LOGO_SVG
from .page_css import CSS
from .page_js import JS

PAGE = """<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="color-scheme" content="dark">
<title>Goblin Speaks</title>
<style>""" + CSS + """</style></head><body>
<div id="app">
  <aside id="side">
    <div class="brand">""" + LOGO_SVG + """<div class="who"><div class="name">Goblin Speaks <span id="brandver"></span></div><div id="machine"></div></div></div>
    <nav id="nav"></nav>
    <div class="sidefoot" id="ver"></div>
  </aside>
  <div id="content">
    <div id="banner" style="display:none"></div>
    <div id="problem" style="display:none"></div>
    <div id="top">
      <button id="burger" class="ghost" aria-label="Menu">☰</button>
      <strong id="title"></strong>
      <span id="pill" class="idle"><span class="dot"></span>Idle</span>
      <span id="spacer"></span>
      <button id="stop" class="danger">■ Stop</button>
    </div>
    <main id="view"></main>
    <div id="drawer"><div id="drawbar"><span id="drawlabel">Log</span><span class="row"><button id="logtall" class="ghost small">Taller</button><button id="logmin" class="ghost small">Hide / show</button></span></div><div id="log"></div></div>
  </div>
</div>
<div id="toasts"></div><div id="modal"></div>
<script>""" + JS + """</script></body></html>
"""
