"""Run against an isolated ComfyUI using a fixed writer response. Uses headless Chrome."""
import sys
from playwright.sync_api import sync_playwright


def exercise(page, field, name):
    run = page.evaluate
    press = page.keyboard.press
    phrase = "Ключове + keys 42"
    field.fill("abc" + phrase + "xyz")
    field.evaluate("(el,n) => el.setSelectionRange(3,3+n)", len(phrase))
    run("navigator.clipboard.writeText('sentinel')")
    press("Control+c")
    page.wait_for_timeout(200)
    copied = run("navigator.clipboard.readText()")
    print(name, "copy:", repr(copied[:80]), run("leaks"))
    assert copied == phrase
    # Exercise the clipboard event independently of the keyboard shortcut.
    run("navigator.clipboard.writeText('sentinel')")
    assert run("document.execCommand('copy')")
    assert run("navigator.clipboard.readText()") == phrase
    assert run("unchanged()")
    press("Control+x")
    assert run("navigator.clipboard.readText()") == phrase
    assert field.input_value() == "abcxyz" and run("unchanged()")
    press("Control+v")
    assert field.input_value() == "abc" + phrase + "xyz" and run("unchanged()")
    press("Control+a")
    assert field.evaluate("el=>el.selectionStart===0 && el.selectionEnd===el.value.length")
    assert run("unchanged()")
    for key in ["Delete", "Backspace"]:
        press(key)
        assert field.input_value() == "" and run("unchanged()")
        press("Control+z")
        assert field.input_value() == "abc" + phrase + "xyz" and run("unchanged()")
        press("Control+a")
    run("""async () => {
      const canvas = document.createElement('canvas');
      const png = await new Promise(resolve=>canvas.toBlob(resolve));
      await navigator.clipboard.write([new ClipboardItem({'image/png':png})]);
    }""")
    press("Control+v")
    page.wait_for_timeout(350)
    assert run("unchanged()")
    assert run("leaks") == [], run("leaks")
    print(name, "cut, paste, select all, Delete, Backspace, undo and PNG paste OK")


with sync_playwright() as pw:
    browser = pw.chromium.launch(channel="chrome", headless=True)
    page = browser.new_page(permissions=["clipboard-read", "clipboard-write"])
    page.set_default_timeout(45000)
    page.goto(sys.argv[1])
    page.wait_for_function("window.app?.graph && !!window.LiteGraph?.registered_node_types?.BravikronH3Director")
    page.evaluate("""() => {
      const graph = app.rootGraph || app.graph;
      const text = LiteGraph.createNode('PrimitiveStringMultiline');
      const dir = LiteGraph.createNode('BravikronH3Director');
      graph.add(text); graph.add(dir);
      text.widgets[0].value = 'Text';
      text.connect(0,dir,dir.findInputSlot('prompt'));
      app.canvas.selectNode(text);
      dir.widgets.find(w=>w.type==='button').callback();
      window.ui = [...document.querySelectorAll('dialog>div')].find(e=>e.shadowRoot).shadowRoot;
      window.leaks = [];
      for (const type of ['copy','cut','paste','keydown','keyup','keypress'])
        document.addEventListener(type,e=>leaks.push(type+':'+(e.key || '')));
      const snapshot = () => JSON.stringify(graph.serialize());
      const initial = snapshot();
      window.unchanged = () => snapshot()===initial &&
        Object.keys(app.canvas.selected_nodes).length===1 && !!app.canvas.selected_nodes[text.id];
    }""")
    page.wait_for_function("!ui.querySelector('.textTools button').disabled")
    assert page.evaluate("unchanged()")
    page.locator("header .minimize").click()
    assert page.evaluate("!document.querySelector(':modal') && unchanged()")
    assert page.evaluate("""() => {
      const canvas = app.canvas.canvas;
      const r = canvas.getBoundingClientRect();
      return document.elementsFromPoint(r.left+r.width/2,r.top+r.height/2).includes(canvas)
        && !canvas.closest('[inert]');
    }""")
    dock = page.locator("body > button").filter(has_text="Director")
    for width,height in [(900,680),(1920,1080),(1280,720)]:
        page.set_viewport_size({"width":width,"height":height})
        page.wait_for_timeout(350)
        assert dock.evaluate("""button => {
          const a = button.getBoundingClientRect();
          const controls = [...document.querySelectorAll('button,.minimap-main-container')]
            .filter(e=>e!==button).map(e=>e.getBoundingClientRect()).filter(b=>b.width && b.height);
          return controls.some(b=>b.right>innerWidth-100 && b.bottom>innerHeight-100)
            && controls.every(b=>a.right<=b.left || b.right<=a.left || a.bottom<=b.top || b.bottom<=a.top);
        }""")
    print("Minimized button clear of ComfyUI controls at three viewport sizes")
    dock.click()
    exercise(page, page.locator("main section textarea").first, "Action")
    # Only supply the writer result. Clipboard, graph, selection and UI are real.
    page.route("**/api/bravikron/h3-director/writer", lambda route: route.fulfill(json=[
        {"provider":"ComfyUI","name":"qwen3vl_4b_fp8_scaled.safetensors","vision":True}]))
    page.route("**/api/queue", lambda route: route.fulfill(json={"queue_running":[],"queue_pending":[]}))
    page.route("**/api/prompt", lambda route: route.fulfill(json={
        "prompt_id": route.request.post_data_json["prompt_id"]}) if route.request.method=="POST" else route.continue_())
    page.route("**/api/history/*", lambda route: route.fulfill(json={
        route.request.url.split("/")[-1]: {"outputs":{"writer":{"director_action":["A woman hands a man keys."]}}}}))
    page.get_by_role("button", name="Write with AI", exact=True).click()
    page.locator(".writer textarea").first.fill("A woman hands a man a set of keys.")
    page.get_by_role("button", name="Write", exact=True).click()
    page.wait_for_function("ui.querySelector('.writer > label:last-of-type textarea').value", timeout=12000)
    exercise(page, page.locator(".writer textarea").last, "Description")
    browser.close()
