"""Offline UI regression test. Run with Python, Playwright and local Chrome."""
import base64
import io
import json
from pathlib import Path
from urllib.parse import urlsplit
import wave

from playwright.sync_api import sync_playwright

WEB = Path(__file__).resolve().parents[1] / "web"
labels = json.loads((WEB / "en.json").read_text(encoding="utf-8"))
API = """
window.uploads = [];
export const api = {
  apiURL: s => s, addEventListener(name,fn) { if (name==='progress') window.reportStep=fn; },
  async fetchApi(path, opts) {
    if (path.endsWith("/writer")) return Response.json(window.writerModels || []);
    if (path === "/queue") return Response.json({
      queue_running:[[1,"active",{"18":{class_type:"BravikronH3Director"}},
        {extra_pnginfo:{h3_director:{id:"active"}}}]],queue_pending:[]
    });
    if (path === "/upload/image") {
      const file = opts.body.get("image");
      const n = uploads.push(file.type);
      if (window.hold) await new Promise(resolve => window.resume = resolve);
      return Response.json({name:n + "." + file.name.split(".").pop()});
    }
    if (path.endsWith("/clips")) return Response.json({items:[],seed:{}});
    if (path.endsWith("/downloads")) return Response.json({items:[],extension:false});
    return Response.json([]);
  }
};
"""


def route(req):
    name = urlsplit(req.request.url).path
    if name == "/":
        return req.fulfill(content_type="text/html", body="<body></body>")
    if name == "/scripts/api.js":
        return req.fulfill(content_type="text/javascript", body=API)
    if name == "/scripts/app.js":
        return req.fulfill(content_type="text/javascript",
                           body="export const app={registerExtension(e){window.ext=e}}")
    if name.startswith("/extensions/director/"):
        return req.fulfill(path=WEB / Path(name).name)
    if name == "/view":
        if "continued.png" in req.request.url:
            return req.fulfill(path=WEB / "director.png", content_type="image/png")
        return req.fulfill(body=wav.getvalue(), content_type="audio/wav")
    req.abort()


wav = io.BytesIO()
with wave.open(wav, "wb") as stream:
    stream.setparams((1, 2, 16000, 0, "NONE", "NONE"))
    stream.writeframes(bytes(16000))

def check_typing(browser, start, audio):
    page = browser.new_page()
    page.route("**/*", route)
    page.goto("http://localhost/")
    run = page.evaluate
    run("async () => { await import('/extensions/director/director.js'); }")
    # Register after module load, before the first dialog opens.
    run("""() => {
      window.hits = [];
      window.block = where => {
        window.blocker?.abort();
        window.blocker = new AbortController();
        for (const type of ['keydown','keypress'])
          window[where].addEventListener(type, e => {
            hits.push([type,e.key]);
            if ('sgSGщсг'.includes(e.key)) e.preventDefault();
          }, {capture:true,signal:blocker.signal});
      };
      block('window');
    }""")
    run(start, audio)
    page.wait_for_function("!ui.querySelector('main .photo').disabled")
    field = page.locator("main section textarea").first
    cdp = page.context.new_cdp_session(page)
    for where in ("window", "document"):
        if where == "document":
            run("block('document'); showDirector()")
        field.fill("")
        run("hits.length=0")
        field.press_sequentially("asgx")
        # Playwright's ordinary Unicode typing bypasses keydown.
        for key in "щсг":
            for kind in ("keyDown", "keyUp"):
                cdp.send("Input.dispatchKeyEvent", {"type":kind, "key":key,
                         "text":key if kind == "keyDown" else ""})
        field.press("Shift+S")
        assert field.input_value() == "asgxщсгS", field.input_value()
        assert not run("hits.some(([,key])=>'asgxSGщсг'.includes(key))"), run("hits")
        field.press("Enter")
        assert field.input_value().endswith("\n")
        assert run("""() => {
          const field = ui.activeElement;
          const reachesCapture = (key, options={}) => {
            hits.length = 0;
            field.dispatchEvent(new KeyboardEvent('keydown',{key,composed:true,...options}));
            return hits.length === 1;
          };
          return ['Tab','ArrowLeft','ArrowRight','ArrowUp','ArrowDown'].every(k=>reachesCapture(k))
            && ['ctrlKey','altKey','metaKey','modifierAltGraph','isComposing'].every(k=>reachesCapture('s',{[k]:true}));
        }""")
        assert run("""() => {
          for (const kind of ['text','search','number','editable','checkbox']) {
            const el = document.createElement(kind === 'editable' ? 'div' : 'input');
            if (kind === 'editable') el.contentEditable = 'true';
            else el.type = kind;
            ui.append(el);
            el.focus();
            hits.length = 0;
            for (const type of ['keydown','keypress'])
              el.dispatchEvent(new KeyboardEvent(type,{key:'5',composed:true}));
            el.remove();
            if (hits.length !== (kind === 'checkbox' ? 2 : 0)) return false;
          }
          return true;
        }""")
        field.press("Escape")
        page.wait_for_function("!ui.host.parentElement.open")
        run("hits.length=0")
        page.keyboard.press("s")
        assert run("hits.some(([type,key])=>type==='keydown' && key==='s')")
    page.close()
    print("Director capture, Latin, Cyrillic, Shift, modifiers, IME, Enter, Escape and outside keys OK")


def check_dock_status(page, start, audio):
    run, wait = page.evaluate, page.wait_for_function
    for outcomes,expected in [(["ok"],"Director · Ready"), (["failed"],"Director · Error"),
                              (["stopped"],"Director"), (["ok","ok"],"Director · Ready"),
                              (["failed","ok"],"Director · Error"), (["ok","stopped"],"Director")]:
        page.reload()
        run("""async outcomes => {
          const {api} = await import('/scripts/api.js');
          const original = api.fetchApi;
          const batch = outcomes.map((_,i)=>({id:'job'+i,steps:6,count:outcomes.length,index:i+1}));
          const key = "BravikronH3Director.v1./.";
          for (const [k,v] of Object.entries({job:'job0',submitted:batch[0],batch,progress:null}))
            localStorage.setItem(key+k, JSON.stringify(v));
          window.pendingResults = [];
          api.fetchApi = async (path,opts) => {
            if (path.startsWith('/history/')) {
              const id = path.slice(9);
              const outcome = outcomes[Number(id.slice(3))];
              await new Promise(resolve=>pendingResults.push(resolve));
              const result = outcome==='ok' ? {outputs:{18:{director_file:[id+'.mp4']}}} :
                {status:{messages:[outcome==='failed' ? ['execution_error',{exception_message:'test'}] :
                  ['execution_interrupted',{}]]}};
              return Response.json({[id]:result});
            }
            return original(path,opts);
          };
        }""",outcomes)
        run(start,audio)
        page.locator("header .minimize").click()
        dock = page.locator("body > button")
        for i in range(len(outcomes)):
            wait(f"pendingResults.length==={i+1}")
            assert dock.inner_text() == "Director · 0%"
            run(f"pendingResults[{i}]()")
        wait("!JSON.parse(localStorage.getItem('BravikronH3Director.v1./.job'))")
        assert dock.inner_text() == expected
        dock.click()
        assert dock.text_content() == "Director"
        page.locator("header .minimize").click()
        assert dock.inner_text() == "Director"
    print("Minimized Ready, Error, interruption, variations and reset on reopen OK")


def check_clip_import(page, start, audio):
    page.reload()
    run, wait = page.evaluate, page.wait_for_function
    run(start, audio)
    wait("!ui.querySelector('.libraryTitle button').disabled")
    saved = dict(id="feed1234-1234-4321-8123-123456789abc", seed=77, width=1216, height=672,
                 length=124, mode="pika", action="Old shot", photo="H3Director/missing.png")
    def record(data):
        prompt = {"18":{"class_type":"BravikronH3Director","inputs":{"video":["17",0]}}}
        return json.dumps(dict(version=1, file="old.mp4", settings=data, prompt=prompt)).encode()

    def select(file):
        with page.expect_file_chooser() as picker:
            page.get_by_role("button", name=labels["loadClip"], exact=True).click()
        picker.value.set_files(file)

    def drop(data, name, target="header"):
        run("""([b64,name,target])=>{
          files.clip=new File([Uint8Array.from(atob(b64),c=>c.charCodeAt(0))],name);
          drag(target,['clip']);
        }""", [base64.b64encode(data).decode(),name,target])

    def ready():
        wait("!ui.querySelector('.libraryTitle button').disabled")

    # An anonymized ComfyUI export saved by Director 70f8d7b.
    legacy = Path(__file__).with_name("legacy_clip.json")
    raw = legacy.read_bytes()
    speech = json.loads(raw)["settings"]["speech"]
    select(legacy)
    ready()
    assert run("draft().speech") == speech
    select({"name":"old.json","mimeType":"application/json","buffer":record(saved)})
    ready()
    wait("ui.querySelector('.photoNote').textContent.includes('missing.png')")
    assert run("draft().action==='Old shot' && draft().expert.width===1216 && draft().seed===77")
    drop(raw, legacy.name)
    ready()
    assert run("draft().speech") == speech
    drop(raw.replace(b"NaN", b"Infinity, -Infinity"), legacy.name)
    ready()
    assert run("draft().speech") == speech.replace("NaN", "Infinity, -Infinity")

    def recording(path):
        track = json.dumps(dict(file=path, name="audio.wav", duration=1)).encode()
        return raw.replace(b'"recording": null', b'"recording": ' + track)

    for path in ["audio/voice.wav", "audio/session/audio.wav", "audio/voice.mp3",
                 "audio/session/audio.m4a", "audio/voice.FLAC"]:
        drop(recording(path), legacy.name)
        ready()
        assert run("draft().recording.file") == path
        assert run("""async () => {
          const {graph,settings} = await import('/extensions/director/profiles.js');
          return graph(settings(draft()),'BravikronH3Director').recording.inputs.audio;
        }""") == path
    original = run("draft()")
    for path in ["audio/../voice.wav", "audio/./voice.wav", "audio/a..b.wav", "audio/C:/voice.wav",
                 "audio/a:b.wav", r"audio/a\b.wav", "other/voice.wav", "/audio/voice.wav",
                 "audio/a/b/voice.wav", "audio//voice.wav", "audio/voice.ogg"]:
        drop(recording(path), legacy.name)
        ready()
        assert run("draft()") == original and page.locator("pre").text_content() == labels["invalidClip"]

    drop(raw, legacy.name)
    ready()
    original = run("draft()")
    for data, name in [(raw[:-1], "truncated.json"),
                       (record(saved).replace(b"BravikronH3Director",b"OtherNode"), "foreign.json"),
                       (record(dict(saved,photo="../not-local.png")), "bad.json"),
                       (b"not an mp4", "other.mp4"), (b'{"settings":{}}', "other.json")]:
        drop(data,name)
        ready()
        assert run("draft()") == original and page.locator("pre").text_content() == labels["invalidClip"]

    # ComfyUI stores h3_director as a numbered mdta key. Skip unrelated boxes and media.
    u32 = lambda n: n.to_bytes(4,"big")
    def box(key,data):
        return u32(len(data)+8)+key+data
    def movie(data):
        keys = box(b"keys",u32(0)+u32(2)+box(b"mdta",b"prompt")+box(b"mdta",b"h3_director"))
        value = box(b"data",u32(1)+u32(0)+json.dumps(data).encode())
        meta = box(b"meta",u32(0)+keys+box(b"ilst",box(u32(2),value)))
        return box(b"ftyp",b"isom")+box(b"mdat",bytes(128))+box(b"moov",box(b"udta",meta))

    drop(movie(dict(saved,action="Embedded",photo="")), "renamed.mp4","main .photo")
    ready()
    assert run("draft().action==='Embedded' && !draft().photo && uploads.length===0")
    drop(record(dict(saved,action="Dropped JSON")), "renamed.json")
    ready()
    assert run("draft().action==='Dropped JSON'")
    # With metadata disabled, the library can find an older clip outside its first 30.
    raw = box(b"ftyp",b"isom")+box(b"moov",box(b"free",b"test"))
    run("""async ([settings,bytes])=>{
      const {api}=await import('/scripts/api.js');
      const original=api.fetchApi;
      api.fetchApi=async (path,opts)=>{
        if(path.endsWith('/clips?preferred=old.mp4'))
          return Response.json({items:[{file:'old.mp4',settings}]});
        if(path.startsWith('/view?')) return new Response(new Uint8Array(bytes),
          {headers:{'Content-Length':String(bytes.length)}});
        return original(path,opts);
      };
    }""",[dict(saved,action="Outside recent clips"),list(raw)])
    drop(raw[:-1]+b"x","old.mp4")
    ready()
    assert run("draft().action==='Dropped JSON'")
    drop(raw,"old.mp4")
    ready()
    assert run("draft().action==='Outside recent clips' && !leaks")
    guided = dict(saved, continuedFrom=dict(file="parent.mp4", revision="123"),
                  contextFrames=22, continuation=dict(photo=saved["photo"], digest="a"*64,
                  quiet=False, words="Two words", hasWords=True))
    for content, name in [(record(guided), "new.json"), (movie(guided), "new.mp4")]:
        drop(content, name)
        ready()
        assert page.get_by_label(labels["carry"]).input_value() == "Two words"
        assert run("draft().continuedFrom.file==='parent.mp4' && !draft().contextFrames")
        page.get_by_label(labels["carry"]).fill("")
        assert run("draft().continuation.words===''")
    print("Load clip picker, drops, embedded MP4, guided clips, verified sidecar, missing photo and rejection OK")


with sync_playwright() as pw:
    browser = pw.chromium.launch(channel="chrome", headless=True, args=["--disable-gpu"])
    page = browser.new_page()
    page.set_default_timeout(4000)
    page.on("pageerror", lambda e: print(e))
    page.route("**/*", route)
    page.add_init_script("""
      const originalFetch = window.fetch;
      window.fetch = (url, opts) => {
        if (String(url).endsWith('/en.json')) window.labelsCache = new Request(url,opts).cache;
        return originalFetch(url,opts);
      };
    """)
    page.goto("http://localhost/")
    start = """async wav => {
      await import('/extensions/director/director.js');
      class Node {}
      const name = "BravikronH3Director";
      await ext.beforeRegisterNodeDef(Node,{name});
      const node = window.launcher = new Node();
      node.addWidget = (_,label,value,show) => { window.showDirector = show; show(); };
      const key = name+".v1./.draft";
      localStorage.setItem(key.replace(".draft",".presets"),JSON.stringify([["Legacy",
        {seconds:14,gpu:24,expert:{width:640,height:960}}],
        ["Trigger",{loras:[{trigger:"key_style",file:"style.safetensors",enabled:true,strength:1}]}]]));
      localStorage.setItem(key,JSON.stringify({seconds:14,gpu:24,loras:["a","b"].map(trigger =>
        ({trigger,file:"",enabled:true,strength:1}))}));
      node.onNodeCreated();
      window.draft = () => JSON.parse(localStorage.getItem(key));
      window.ui = document.querySelector("dialog>div").shadowRoot;
      const canvas = document.createElement("canvas");
      const bytes = x => Uint8Array.from(atob(x), c => c.charCodeAt(0));
      const image = bytes(canvas.toDataURL().split(",")[1]);
      window.files = {p:new File([image],"p.png",{type:"image/png"}),
        a:new File([bytes(wav)],"sound.wav",{type:"audio/wav"}),
        bad:new File(["broken"],"x.wav",{type:"audio/wav"}),
        x:new File(["{}"],"x.json",{type:"application/json"})};
      window.leaks = 0;
      document.addEventListener("drop",e => {if(e.dataTransfer.types.includes("Files")) leaks++},true);
      window.drag = (selector,names,event="drop") => {
        const dataTransfer = new DataTransfer();
        for (const n of names) dataTransfer.items.add(files[n]);
        return !ui.querySelector(selector).dispatchEvent(new DragEvent(event,
          {dataTransfer,bubbles:true,composed:true,cancelable:true}));
      };
    }"""
    audio = base64.b64encode(wav.getvalue()).decode()
    page.evaluate(start, audio)
    manual = browser.new_page()
    manual.route("**/*", route)
    guide_links, images = set(), set()
    for attempt in range(2):
        if attempt:
            page.reload()
            page.evaluate(start, audio)
        assert page.evaluate("window.labelsCache") == "no-store"
        assert page.locator("header .version").text_content() == labels["version"]
        link = page.locator(".guide a").get_attribute("href")
        assert urlsplit(link).path.endswith("/guide.html") and urlsplit(link).query
        guide_links.add(link)
        manual.goto(link)
        preview = manual.locator("#director-preview")
        assert preview.evaluate("img => img.complete && img.naturalWidth > 0")
        images.add(preview.evaluate("img => img.src"))
    assert len(guide_links) == len(images) == 2
    readme = (WEB.parent / "README.md").read_text(encoding="utf-8")
    heading = "Times from other people"
    table = manual.get_by_role("table").filter(has_text="tinbesiberkarat")
    assert manual.get_by_role("heading",name=heading).count() == 1 and heading in readme
    assert table.locator("tr").count() == 3
    for cell in table.locator("td").all_text_contents():
        assert cell in readme.split(heading)[1].split("###")[0]
    video = "https://youtu.be/pzSDDa9tiBQ"
    assert video in readme and manual.locator(f'a[href="{video}"]').count() == 1
    for phrase in ("Minimize", "Load clip", "1216 × 672 keeps 16:9 highlighted"):
        assert phrase in manual.locator("main").inner_text() and phrase in readme
    manual.close()
    print("Fresh labels, guide and guide image after reload OK")
    wait = page.wait_for_function
    run = page.evaluate
    wait("!ui.querySelector('main .photo').disabled")
    duration = page.locator(".duration output")
    assert duration.text_content() == "14.375 s · 345 frames"
    run("ui.querySelector('.duration button').click()")
    assert duration.text_content() == "3.042 s · 73 frames"
    run("""() => {
      ui.querySelector('.presets input').value='Legacy';
      ui.querySelectorAll('.presets button')[1].click();
    }""")
    assert duration.text_content() == "14.375 s · 345 frames"
    sizes = page.locator(".sizes > button")
    assert sizes.count() == 4
    custom = sizes.nth(3)
    assert "640×960" in custom.text_content() and custom.get_attribute("aria-pressed") == "true"
    run("ui.querySelectorAll('.profile .row button')[1].click()")
    assert run("draft().gpu===12 && draft().expert.length===345")
    page.locator(".sizes > button").nth(1).click()
    assert page.locator(".sizes > button").nth(1).get_attribute("aria-label") == "Medium · 576×1024 · 0.59 MP"
    assert custom.text_content() == "Custom" and page.locator(".customSize").is_hidden()
    fields = page.locator(".customSize input")
    width, height = fields.all()
    size_note = page.locator(".customSize .hint")

    def values():
        return [width.input_value(), height.input_value()]

    for preset, original in [(1,["576","1024"]), (2,["768","1344"])]:
        for first in (0,1):
            sizes.nth(preset).click()
            custom.click()
            assert values() == original
            target = ["1216","672"]
            field = fields.nth(first)
            field.fill(target[first])
            field.press("Shift+Tab" if first else "Tab")
            assert fields.nth(1-first).evaluate("el=>el.matches(':focus')")
            assert values()[first] == target[first] and values()[1-first] == original[1-first]
            assert size_note.text_content() == "Enter both numbers. Director checks the size when you are done."
            page.keyboard.press("Control+a")
            page.keyboard.type(target[1-first])
            assert values() == target
            assert run("[draft().expert.width,draft().expert.height]") == list(map(int,original))
            page.keyboard.press("Shift+Tab" if first else "Tab")
            assert values() == target and size_note.text_content() == ""
            assert not page.locator('.compact .row:first-child button[aria-pressed="true"]').count()
            assert run("draft().expert.width===1216 && draft().expert.height===672")
            assert "1216×672" in custom.text_content() and custom.get_attribute("aria-pressed") == "true"
    assert sizes.nth(1).get_attribute("aria-pressed") == "false"
    sizes.nth(1).click()
    assert sizes.nth(1).get_attribute("aria-pressed") == "true"
    assert custom.get_attribute("aria-pressed") == "false" and page.locator(".customSize").is_hidden()
    assert run("draft().size==='medium' && !('width' in draft().expert) && !('height' in draft().expert)")
    assert page.locator('.compact .row:first-child button[aria-pressed="true"]').count() == 1
    custom.click()
    width.fill("1216")
    width.press("Enter")
    assert values() == ["1088","928"]
    pixels = "The clip can be at most 1.03 MP."
    multiple = "Sizes must be multiples of 32."
    ratio = "The long side can be at most about 2.3 times the short side."
    bounds = "Each side must be between 320 and 1344."
    assert size_note.text_content() == f"Adjusted Width 1216 → 1088 · Height 1024 → 928. {pixels}"
    width.press("ArrowUp")
    width.press("ArrowUp")
    width.press("ArrowDown")
    assert values() == ["1089","928"]
    width.press("Tab")
    height.press("Tab")
    assert values() == ["1088","928"]
    assert size_note.text_content() == f"Adjusted Width 1089 → 1088. {multiple}"
    width.fill("")
    height.fill("")
    height.press("e")
    height.press("Enter")
    assert values() == ["1088","928"]
    width.fill("9999")
    height.fill("9999")
    assert values() == ["9999","9999"]
    height.press("Enter")
    assert values() == ["1024","992"]
    assert size_note.text_content() == f"Adjusted Width 9999 → 1024 · Height 9999 → 992. {pixels} {bounds}"
    for w,h,message in [
        ("288","640",f"Width 288 → 320. {bounds}"),
        ("1376","672",f"Width 1376 → 1344. {bounds}"),
        ("352","1216",f"Height 1216 → 800. {ratio}"),
        ("1216","354",f"Width 1216 → 800 · Height 354 → 352. {multiple} {ratio}"),
    ]:
        width.fill(w)
        height.fill(h)
        height.press("Enter")
        assert size_note.text_content() == "Adjusted " + message
    sizes.nth(1).click()
    print("Custom size in both orders, Tab, Enter, arrows, invalid and oversized inputs OK")
    run("""() => {
      const expert=ui.querySelector('.profile details');
      expert.closest('.profile').closest('details').open=true;
      expert.open=true;
    }""")
    frames = page.locator(".profile details").get_by_label("Frames", exact=True)
    adjustment = page.locator(".profile details > .hint")
    for requested,actual,reason in [("361","345","The maximum is 345 frames on every GPU. This limit is fixed."),
                                    ("261","260","Rounded to the nearest supported frame count.")]:
        frames.fill(requested)
        frames.press("Enter")
        assert frames.input_value() == actual
        assert adjustment.text_content() == (
            f"Adjusted Frames {requested} → {actual}. {reason} Set the count in More → Expert → Frames.")
    frames.fill("175")
    frames.press("Enter")
    assert frames.input_value() == "175" and not adjustment.text_content()
    assert page.locator(".duration .hint").is_visible()
    print("Fixed frame limit, nearest count and More > Expert > Frames guidance OK")
    page.locator(".duration button").last.click()
    assert duration.text_content() == "10.125 s · 243 frames"
    assert page.locator(".duration .hint").is_visible()
    assert page.locator("header .primary").is_enabled()
    field = page.locator(".duration input")
    field.fill("7")
    field.press("Enter")
    assert duration.text_content() == "7.292 s · 175 frames"
    assert not page.locator(".duration .hint").is_visible()
    run("""async () => {
      const {profileControls,settings} = await import('/extensions/director/profiles.js');
      const more = document.createElement('details');
      more.append(document.createElement('summary'));
      const profile = profileControls({more,t:{},read:()=>0,custom:more,
        el:(parent,tag)=>parent.appendChild(document.createElement(tag))});
      const heavy = settings({...draft(),expert:{width:1024,height:992},gpu:16,seconds:7});
      const original = window.confirm;
      window.confirm = () => false;
      try {
        if (profile.confirmLoad(heavy)) throw Error('Skipped heavy clip confirmation');
        if (!profile.confirmLoad({...heavy,expert:{length:175}})) throw Error('Duplicate warning');
      } finally { window.confirm = original; }
    }""")
    for seconds, actual in [("8","8.000 s · 192 frames"),("12","12.250 s · 294 frames"),
                            ("15","14.375 s · 345 frames"),("4","3.750 s · 90 frames")]:
        field.fill(seconds)
        field.press("Enter")
        assert duration.text_content() == actual
    assert not page.locator(".duration .hint").is_visible()
    page.locator(".duration button").nth(1).click()
    page.locator(".sizes > button").nth(1).click()
    print("Legacy preset and draft, 12 GB duration and custom size OK")
    assert run("ui.querySelector('.textTools').hidden")
    run("""async () => {
      const {app} = await import('/scripts/app.js');
      const {api} = await import('/scripts/api.js');
      const original = api.fetchApi;
      window.restoreApi = () => { api.fetchApi = original; };
      launcher.id = 40;
      launcher.inputs = [{name:'prompt',link:0}];
      app.rootGraph = launcher.graph = {};
      app.graphToPrompt = async () => mode==='preparing' ? new Promise(()=>{}) : ({output:{
        40:{class_type:'BravikronH3Director',inputs:{prompt:['2',0],video:['3',0]}},
        1:{class_type:'Text',inputs:{value:'hello'}},
        2:{class_type:'LLM',inputs:{text:['1',0],seed:123}},
        3:{class_type:'Video',inputs:{}},
        4:{class_type:'Save',inputs:{video:['3',0]}}
      }});
      window.posts = [];
      window.questions = [];
      window.confirm = q => { questions.push(q); return window.accept; };
      window.answer = 'First';
      window.mode = 'ok';
      api.fetchApi = async (path,opts) => {
        const id = posts.at(-1)?.prompt_id;
        if (path === '/queue' && mode==='offline') throw new Error('Connection lost');
        if (window.failures?.[0] === path) {
          failures.shift();
          window.elapsed += mode==='timeouts' ? 15000 : 70000;
          throw new DOMException('Request timed out','TimeoutError');
        }
        if (mode==='stalled' && path==='/history/'+id) {
          window.pendingRead = opts.signal;
          return new Promise((_,reject) => opts.signal.addEventListener('abort',
            () => reject(opts.signal.reason),{once:true}));
        }
        if (path === '/queue') return Response.json({
          queue_running:window.running ? [[0,id]] : [],
          queue_pending:mode==='busy' ? [[1,'other']] : []
        });
        if (path === '/prompt') {
          const body = JSON.parse(opts.body);
          posts.push(body);
          const history = '/history/'+body.prompt_id;
          if (mode==='timeouts') window.failures = ['/queue','/queue'];
          if (mode==='recover') window.failures = ['/queue',history];
          if (mode==='outage') window.failures = [history,history];
          window.running = mode==='wait';
          return Response.json({prompt_id:body.prompt_id});
        }
        if (path === '/api/jobs/'+id+'/cancel') {
          window.cancelled = id;
          window.running = false;
          return Response.json({cancelled:true});
        }
        if (path === '/history/'+id) {
          if (mode==='restart') return Response.json({});
          if (mode==='error') return Response.json({[id]:{status:{messages:[
            ['execution_error',{exception_message:'Missing model'}]]}}});
          const output = {director_action:[answer],director_text_request:[id]};
          launcher.onExecuted(output);
          return Response.json({[id]:{outputs:{40:output}}});
        }
        return original(path,opts);
      };
      showDirector();
      window.getButton = ui.querySelector('.textTools button');
      window.note = ui.querySelector('.textTools small');
    }""")
    wait("!getButton.disabled && !getButton.parentElement.hidden")
    run("getButton.click()")
    wait("draft().action==='First'")
    body = run("posts[0]")
    assert body["partial_execution_targets"] == ["40"]
    assert set(body["prompt"]) == {"1", "2", "40"}
    assert body["prompt"]["40"]["inputs"] == {"prompt":["2",0]}
    assert body["prompt"]["2"]["inputs"]["seed"] == 123
    assert body["extra_data"]["extra_pnginfo"]["director_text_request"] == body["prompt_id"]
    assert run("questions.length===0 && document.querySelector('dialog').open")
    run("window.accept=false; answer='Second'; getButton.click()")
    wait("!getButton.disabled")
    assert run("questions") == [labels["replaceAction"]]
    assert run("draft().action") == "First"
    run("accept=true; getButton.click()")
    wait("draft().action==='Second'")
    run("getButton.click()")
    wait("!getButton.disabled")
    assert run("questions.length===2 && posts.length===4")
    for mode, message in [("busy", labels["textBusy"]), ("offline", "Connection lost"),
                          ("error", "Missing model"),
                          ("restart", labels["textLost"]), ("ok", labels["textEmpty"])]:
        run(f"mode='{mode}'; answer=''; getButton.click()")
        wait("!getButton.disabled")
        assert run("note.textContent") == message
        assert run("draft().action") == "Second"
    run("mode='preparing'; getButton.click(); getButton.nextElementSibling.click()")
    wait("!getButton.disabled")
    assert run("posts.length===7")
    run("mode='wait'; getButton.click(); getButton.click()")
    wait("window.running")
    assert run("getButton.disabled && posts.length===8")
    assert run("getButton.textContent") == labels["gettingText"]
    run("getButton.nextElementSibling.click()")
    wait("window.cancelled===posts.at(-1).prompt_id && !getButton.disabled")
    run("launcher.onExecuted({director_action:['late'],director_text_request:[cancelled]})")
    assert run("draft().action") == "Second"
    # Two consecutive request timeouts must not resubmit the prompt.
    run("""() => {
      window.elapsed = 0;
      const now = performance.now.bind(performance);
      performance.now = () => now() + elapsed;
      mode='timeouts'; answer='After timeouts'; getButton.click();
    }""")
    wait("!getButton.disabled")
    assert run("failures.length===0 && posts.length===9 && !note.textContent")
    assert run("draft().action") == "After timeouts"
    # Simulate two 70s outages separated by a successful queue read.
    run("mode='recover'; answer='Recovered'; getButton.click()")
    wait("!getButton.disabled")
    assert run("failures.length===0 && posts.length===10 && !note.textContent")
    assert run("draft().action") == "Recovered"
    run("mode='outage'; getButton.click()")
    wait("!getButton.disabled")
    assert run("failures.length===0 && posts.length===11")
    assert run("note.textContent") == labels["textLost"]
    run("delete performance.now; mode='stalled'; getButton.click()")
    wait("!!window.pendingRead")
    run("getButton.nextElementSibling.click()")
    wait("pendingRead.aborted && !getButton.disabled && cancelled===posts.at(-1).prompt_id")
    assert run("draft().action==='Recovered' && !note.textContent")
    run("restoreApi(); launcher.inputs=[]; launcher.onExecuted({director_action:['Run']})")
    wait("draft().action==='Run' && getButton.parentElement.hidden")
    print("Get text scope, replacement, cache, queue, errors, cancel and external Run OK")
    assert run("!ui.querySelector('.moments').open")
    assert run("drag('.moments summary',['p'],'dragover') && ui.querySelector('.moments.fileHover') !== null")
    assert run("drag('.moments summary',['p','p'])")
    wait("draft().timedPhotos.length===2 && !ui.querySelector('.moments').inert")
    assert run("!ui.querySelector('.fileHover')")
    time = run("draft().timedPhotos[0].time")
    run("drag('.moment img',['p'])")
    wait("draft().timedPhotos[0].file.endsWith('3.png')")
    assert run("draft().timedPhotos[0].time") == time
    run("drag('.moments',['p','p'])")
    wait("draft().timedPhotos.length===3")
    assert page.locator(".moments .dropError").text_content() == labels["momentLimit"]
    run("files.badPicture=new File(['broken'],'broken.jpg'); drag('.moment img',['badPicture'])")
    assert page.locator(".moments .dropError").text_content() == labels["badImage"]
    original_draft = run("draft()")
    assert run("drag('header',['x']) && leaks===0 && uploads.length===4")
    wait("ui.querySelector('pre').textContent===" + json.dumps(labels["invalidClip"]))
    assert run("draft()") == original_draft
    run("drag('.recording button',['p'])")
    assert page.locator(".recording small").text_content() == labels["recordingTypes"]
    run("drag('.recording button',['a'])")
    wait("draft().recording?.file.endsWith('5.wav')")
    run("drag('.recording audio',['bad'])")
    wait("ui.querySelector('.recording small').textContent.length > 0")
    run("ui.querySelector('.recording audio').dispatchEvent(new Event('loadedmetadata'))")
    assert page.locator(".recording small").text_content() == labels["recordingTypes"]
    assert run("draft().recording.file.endsWith('5.wav')")
    run("drag('.track span',['a'])")
    wait("draft().recording.file.endsWith('6.wav')")
    run("window.hold=true; drag('main .photo',['p'])")
    wait("!!window.resume")
    run("drag('.moment img',['p']); drag('.recording audio',['a']); resume()")
    wait("draft().photo.endsWith('7.png')")
    assert run("uploads.length===7 && !leaks")
    run("""() => {
      const dt = new DataTransfer();
      const send = (target,type) => target.dispatchEvent(new DragEvent(type,
        {dataTransfer:dt,bubbles:true,composed:true,cancelable:true}));
      send(ui.querySelector('.handle'),'dragstart');
      send(ui.querySelectorAll('.adapter')[1],'drop');
    }""")
    assert run("draft().loras[0].trigger") == "b"
    run("window.hold=false; ui.querySelector('.ending').open=true; drag('.last',['p'])")
    wait("draft().lastPhoto.endsWith('8.png')")
    run("ui.querySelector('.moment button:not(.photo)').click()")
    assert run("draft().timedPhotos.length===2")
    for selector in ("main .photo", ".last", ".moment .photo", ".moments > button", ".recording button"):
        if selector.startswith(".recording"):
            run("ui.querySelector('.track button').click()")
        with page.expect_file_chooser() as picker:
            page.locator(selector).first.evaluate("button => button.click()")
        if selector.startswith(".recording"):
            picker.value.set_files({"name":"voice.wav","mimeType":"audio/wav","buffer":wav.getvalue()})
            wait("draft().recording?.file.endsWith('9.wav')")
        else:
            picker.value.set_files([])
    # Reopen with a running ComfyUI job and prepare the next shot.
    run("""() => {
      ui.querySelector('.track button').click();
      document.querySelector('dialog').close();
      localStorage.setItem("BravikronH3Director.v1./.job", JSON.stringify("active"));
      showDirector();
    }""")
    wait("ui.querySelector('footer').textContent === " + json.dumps(labels["running"]))
    snapshot = run("draft()")
    run("""async () => {
      const {app} = await import('/scripts/app.js');
      launcher.graph = app.rootGraph = {getNodeById:()=>launcher};
      launcher.inputs = [{name:'prompt',link:1}];
      const box = ui.host.parentElement;
      box.scrollTop = 90;
      window.savedTop = box.scrollTop;
      ui.querySelector('header .minimize').click();
      app.rootGraph = {getNodeById:()=>null};
      window.outside = document.body.appendChild(document.createElement('input'));
      outside.onpaste = e => { window.pasted = true; e.preventDefault(); };
      outside.ondrop = e => { window.dropped = true; e.preventDefault(); };
    }""")
    assert run("savedTop>0 && !document.querySelector(':modal')")
    page.locator("body > input").click()
    page.keyboard.type("sg")
    page.keyboard.press("Control+v")
    run("""() => {
      const dt = new DataTransfer(); dt.items.add(files.p);
      outside.dispatchEvent(new DragEvent('drop',{dataTransfer:dt,bubbles:true,cancelable:true}));
      reportStep({detail:{node:13,prompt_id:'active',value:3,max:6}});
    }""")
    assert run("outside.value==='sg' && pasted && dropped")
    page.get_by_role("button", name="Director · 50%", exact=True).click()
    assert run("ui.host.parentElement.scrollTop===savedTop && ui.querySelector('.textTools').hidden")
    assert run("draft()") == snapshot
    run("outside.remove(); window.leaks=0")
    print("Minimized progress, workflow change, outside keys/paste/drop, scroll and draft OK")
    run("ui.querySelector('.newClip').click()")
    assert run("!ui.querySelector('.meter').hidden && !ui.querySelector('.empty').hidden")
    run("ui.querySelector('.clearNotice button').click()")
    run("drag('main .photo',['p'])")
    wait("draft().photo.endsWith('10.png')")
    run("drag('.last',['p'])")
    wait("draft().lastPhoto.endsWith('11.png')")
    run("drag('.moments summary',['p'])")
    wait("draft().timedPhotos.some(p=>p.file.endsWith('12.png'))")
    run("drag('.recording button',['a'])")
    wait("draft().recording?.file.endsWith('13.wav')")
    run("window.resume=null; window.hold=true; drag('.last',['p'])")
    wait("!!window.resume")
    before = run("draft()")
    for selector, kind in [("main .photo","p"), (".last","p"), (".moment img","p"), (".recording audio","a")]:
        assert run(f"drag('{selector}',['{kind}'],'dragover') && !ui.querySelector('.fileHover')")
        assert run(f"drag('{selector}',['{kind}'])")
    run("resume()")
    wait("draft().lastPhoto.endsWith('14.png')")
    assert run("draft()") == {**before, "lastPhoto":"H3Director/14.png"}
    assert run("uploads.length===14 && !leaks")
    # Restore a long clip and exercise Continue, then make an offline submission.
    run("""async () => {
      const {api} = await import('/scripts/api.js');
      window.hold=false;
      const saved = {...draft(),seconds:12,length:294,fps:24,expert:{},width:576,height:1024,
                     gpu:12,locked:false,id:'parent',loras:[],photo:'old.png',action:'Walk',speech:'Wait for me.'};
      api.fetchApi = async (path,opts) => {
        if (path.endsWith('/clips')) return Response.json({seed:{},items:[
          {file:'long.mp4',settings:saved,revision:'1',time:1}]});
        if (path.endsWith('/downloads')) return Response.json({items:[],extension:false});
        if (path.endsWith('/continuation')) return Response.json({digest:'abc',quiet:false,suggestWords:!!window.voiceAtEnd});
        if (path.endsWith('/last-frame')) return new Response(files.p);
        if (path==='/upload/image') return Response.json({name:'continued.png'});
        if (path.startsWith('/models/')) return Response.json(['model.safetensors']);
        if (path==='/queue') return Response.json({queue_running:[],queue_pending:[]});
        if (path==='/prompt') {
          window.renderJob=JSON.parse(opts.body);
          return Response.json({prompt_id:renderJob.prompt_id});
        }
        if (path.startsWith('/history/')) return Response.json({[path.slice(9)]:{
          status:{messages:[['execution_error',{exception_type:'torch.OutOfMemoryError',
            exception_message:'CUDA out of memory'}]]}}});
        return Response.json([]);
      };
      showDirector();
    }""")
    wait("!ui.querySelector('header .primary').disabled && !!ui.querySelector('.rail button')")
    page.get_by_role("button", name=labels["continue"], exact=True).click()
    wait("draft().continuedFrom?.id==='parent' && !ui.querySelector('header .primary').disabled && !ui.querySelector('main .photo img').hidden")
    carry = page.get_by_label(labels["carry"])
    assert carry.is_visible() and carry.input_value() == ""
    carry.fill("manual")
    assert run("draft().continuation.words==='manual'")
    run("window.voiceAtEnd=true")
    page.get_by_role("button", name=labels["continue"], exact=True).click()
    wait("draft().continuation?.words==='for me.' && !ui.querySelector('header .primary').disabled")
    assert carry.input_value() == "for me."
    carry.fill("me.")
    assert duration.text_content() == "12.250 s · 294 frames"
    assert run("draft().photo.endsWith('continued.png') && !draft().recording && !draft().timedPhotos.length")
    custom.click()
    width.fill("1217")
    height.fill("673")
    assert values() == ["1217","673"]
    run("""() => {
      const action=ui.querySelector('textarea');
      action.value='Walk.'; action.oninput();
      for (const select of ui.querySelectorAll('select')) {
        if (select.options[1]?.value==='model.safetensors') select.selectedIndex=1;
      }
      window.accept=false;
      ui.querySelector('header .primary').click();
    }""")
    wait("window.renderJob && ui.querySelector('pre').textContent.includes('CUDA')")
    assert run("renderJob.prompt[10].inputs.length") == 328
    assert run("renderJob.prompt.trim.inputs.length===294 && renderJob.prompt[10].inputs.prompt.includes('me.')")
    assert run("renderJob.prompt[10].inputs.width===1216 && renderJob.prompt[10].inputs.height===672")
    assert values() == ["1216","672"]
    assert page.locator("pre").text_content().startswith(labels["memoryError"])
    run("""async () => {
      const {api} = await import('/scripts/api.js');
      const old = api.fetchApi;
      const saved = renderJob.extra_data.extra_pnginfo.h3_director;
      window.retrySource = structuredClone(saved);
      window.changed = false;
      api.fetchApi = async (path,opts) => {
        if (path.endsWith('/clips')) return Response.json({seed:{},items:[
          {file:'child.mp4',settings:saved,revision:'2',time:2}]});
        if (changed && path.endsWith('/continuation')) return Response.json(null);
        return old(path,opts);
      };
      window.renderJob=null;
      showDirector();
    }""")
    wait("!ui.querySelector('header .primary').disabled && ui.querySelector('.rail button')?.dataset.file==='child.mp4'")
    redo = page.get_by_role("button", name=labels["redo"], exact=True)
    redo.click()
    wait("window.renderJob && ui.querySelector('pre').textContent.includes('CUDA')")
    assert run("renderJob.prompt.source.inputs.file==='H3/Director/long.mp4 [output]' && renderJob.prompt.trim.inputs.length===294")
    assert run("renderJob.prompt_id!==retrySource.id && renderJob.prompt[7].inputs.noise_seed!==retrySource.seed")
    run("window.changed=true; window.renderJob=null")
    redo.click()
    wait("window.renderJob && ui.querySelector('pre').textContent.includes('CUDA')")
    assert run("!renderJob.prompt.guide && renderJob.prompt[5].inputs.image===retrySource.photo && renderJob.prompt[10].inputs.length===294")
    assert page.get_by_text(labels["changedSource"], exact=True).is_visible()
    print("Long Continue, Redo from original parent, missing source fallback and memory guidance OK")
    run("""async () => {
      const {api} = await import('/scripts/api.js');
      const old = api.fetchApi;
      window.submissions = [];
      api.fetchApi = async (path,opts) => {
        if (path.endsWith('/writer')) return Response.json([
          {provider:'ComfyUI',name:'qwen_3_4b.safetensors',vision:false},
          {provider:'ComfyUI',name:'qwen3vl_4b_fp8_scaled.safetensors',vision:true}]);
        if (path==='/prompt') submissions.push(JSON.parse(opts.body).prompt);
        if (path.startsWith('/history/')) return Response.json({[path.slice(9)]:{
          outputs:{writer:{director_action:['Generated '+submissions.length]}}}});
        return old(path,opts);
      };
      window.clickButton = name => [...ui.querySelectorAll('button')].find(
        b=>b.textContent===name && b.getClientRects().length).click();
      window.w = ui.querySelector('.writer');
      clickButton('Write with AI');
    }""")
    wait("w.querySelector('select').selectedIndex===1")
    run("""() => {
      const area=w.querySelector('textarea');
      area.value='A woman passes a book.'; area.oninput();
      clickButton('Write');
      w.querySelector('.minimize').click();
    }""")
    assert run("!document.querySelector(':modal')")
    wait("w.querySelector(':scope > label:last-of-type > textarea').value==='Generated 1'")
    page.locator("body > button").click()
    assert run("w.open && w.querySelector('textarea').value==='A woman passes a book.'")
    assert run("submissions[0].first.inputs.image.endsWith('continued.png')")
    extra = page.locator('.writer textarea[aria-label="Your own instructions"]')
    assert extra.is_hidden() and extra.input_value() == ""
    assert run("!submissions[0].writer.inputs.prompt.includes('Extra instructions from the user:')")
    page.locator(".writer summary").first.click()
    extra.fill("Use a wide shot.")
    run("clickButton('Try again')")
    wait("w.querySelector(':scope > label:last-of-type > textarea').value==='Generated 2'")
    assert run("submissions[1].writer.inputs.prompt.includes('Extra instructions from the user:\\nUse a wide shot.')")
    assert run("submissions[0].writer.inputs.seed!==submissions[1].writer.inputs.seed")
    run("w.querySelector(':scope > label:last-of-type > textarea').value='Edited';clickButton('Use')")
    assert run("draft().action==='Edited'")
    run("clickButton('Undo')")
    assert run("draft().action==='Walk.'")
    run("clickButton('Write with AI')")
    wait("w.querySelector('select').selectedIndex===1")
    assert extra.input_value() == "Use a wide shot."
    run("const model=w.querySelector('select');model.selectedIndex=0;model.onchange()")
    assert run("w.querySelector('.hint').textContent.includes('Text only')")
    run("w.querySelector('.tools button:last-child').click()")
    assert run("draft().action==='Walk.' && !w.open")
    run("ui.querySelector('.newClip').click()")
    assert run("""ui.querySelector('aside video').hidden && ui.querySelector('.controls').hidden &&
      ui.querySelector('.meter').hidden && !ui.querySelector('.previous').textContent &&
      ui.querySelector('.rail button') && !ui.querySelector('.empty').hidden""")
    run("ui.querySelector('.clearNotice button').click()")
    assert run("!ui.querySelector('aside video').hidden && draft().action==='Walk.'")
    run("""() => {
      const area=ui.querySelector('textarea');
      area.value='integrated_multimodal_description: Waves. overall_soundscape: Sea. non_diegetic_music: N/A';
      area.oninput();
      const speech=ui.querySelectorAll('main section textarea')[1];
      speech.value='Test.';speech.oninput();
      const unet=ui.querySelector('select:has(option[value="model.safetensors"])');
      unet.add(new Option('Turbo','H3-TURBO.safetensors'));
      unet.value='H3-TURBO.safetensors'; unet.onchange();
    }""")
    assert run("ui.querySelector('textarea').parentElement.nextElementSibling.innerText.includes('will be ignored')")
    page.get_by_role("button", name=labels["quality"], exact=True).first.click()
    page.get_by_role("button", name="Use 8 steps", exact=True).click()
    assert run("draft().expert.steps===8")
    run("""() => {
      ui.querySelector('.presets input').value='Trigger';
      ui.querySelectorAll('.presets button')[1].click();
      const area=ui.querySelector('textarea');
      window.note=area.parentElement.nextElementSibling;
      window.original=area.value.replace('Waves.', '[Shot 1] Waves.');
      area.value=original;area.oninput();
    }""")
    assert run("draft().action===original && note.textContent.includes('Missing LoRA trigger: key_style')")
    run("ui.querySelector('.adapter input[type=checkbox]').click()")
    assert run("!note.querySelector('button') && draft().action===original")
    run("ui.querySelector('.adapter input[type=checkbox]').click()")
    run("note.querySelector('button').click()")
    assert run("draft().action===original.replace('[Shot 1]', '[Shot 1] key_style,') && !note.querySelector('button')")
    assert run("note.textContent.includes('will be ignored')")
    print("Writer, retry, edit, Undo, cancel, New clip, progress, ready prompt, LoRA Add and turbo OK")
    # Keep localStorage across real reloads, with changing provider inventories.
    model_key = "BravikronH3Director.v1./.writerModel"
    qwen = {"provider":"ComfyUI","name":"qwen3vl_4b_fp8_scaled.safetensors"}
    chosen = {"provider":"LM Studio","name":"local/team/model-v2"}
    other = {"provider":"Ollama","name":chosen["name"]}
    similar = {"provider":"LM Studio","name":"other/model-v2"}
    model = page.locator(".writer select")
    download = page.locator(".writer > button")

    def open_writer(models):
        run("models=>window.writerModels=models", models)
        page.get_by_role("button", name="Write with AI", exact=True).click()
        wait("ui.querySelector('.writer select').options.length===writerModels.length")

    def close_writer():
        page.locator(".writer .tools button").last.click()

    template = page.locator(".writer details textarea").last
    template_key = "BravikronH3Director.v1./.writerInstructions"
    builtin = run("async () => (await import('/extensions/director/writer_prompt.js')).instructions")
    previous = run("async () => [...(await import('/extensions/director/writer_defaults.js')).savedDefaults]")
    assert len(previous) >= 4 and "walks slowly toward the boy" in previous[0]

    def stored_template():
        return run("key=>localStorage.getItem(key)", template_key)

    for old in previous:
        run("([key,text])=>localStorage.setItem(key,JSON.stringify(text))", [template_key,old])
        page.reload()
        run(start, audio)
        assert template.input_value() == builtin and stored_template() is None
        assert extra.input_value() == "Use a wide shot."

    edited = previous[0] + " "
    run("([key,text])=>localStorage.setItem(key,JSON.stringify(text))", [template_key,edited])
    original_record = stored_template()
    page.reload()
    run(start, audio)
    run("key=>localStorage.removeItem(key)", model_key)
    open_writer([other,qwen,chosen])
    assert template.input_value() == edited and stored_template() == original_record
    page.locator(".writer summary").last.click()
    page.get_by_role("button", name="Restore instructions", exact=True).click()
    assert template.input_value() == builtin and stored_template() is None
    assert extra.input_value() == "Use a wide shot."
    template.fill("My custom instructions")
    assert json.loads(stored_template()) == "My custom instructions"
    page.locator(".writer summary").first.click()
    page.locator(".writer").get_by_role("button", name="Reset", exact=True).click()
    assert extra.input_value() == ""
    assert template.input_value() == builtin and stored_template() is None
    assert model.evaluate("el=>el.selectedIndex") == 1
    assert run("key=>localStorage.getItem(key)", model_key) is None
    model.select_option(index=2)
    assert run("key=>JSON.parse(localStorage.getItem(key))", model_key) == chosen
    close_writer()
    open_writer([similar,chosen,other])
    assert model.evaluate("el=>el.selectedIndex") == 1 and download.is_hidden()
    close_writer()
    # Simulate an update without changing the saved browser profile.
    prompt_url = "**/writer_prompt.js"
    updated = (WEB / "writer_prompt.js").read_text(encoding="utf-8").replace(
        "Turn the idea", "New default: Turn the idea", 1)
    page.route(prompt_url, lambda req: req.fulfill(content_type="text/javascript", body=updated))
    page.reload()
    run(start, audio)
    assert template.input_value() == "New default: " + builtin and stored_template() is None
    page.unroute(prompt_url)
    print("Writer old defaults, exact custom edits, Restore and Reset across updates OK")
    open_writer([other,qwen,similar,chosen])
    assert extra.input_value() == ""
    assert model.evaluate("el=>el.selectedIndex") == 3
    close_writer()
    open_writer([other,similar,qwen])
    assert model.evaluate("el=>el.selectedIndex") == 2
    close_writer()
    open_writer([other,similar])
    assert download.is_visible()
    close_writer()
    assert run("key=>JSON.parse(localStorage.getItem(key))", model_key) == chosen
    open_writer([other,chosen])
    assert model.evaluate("el=>el.selectedIndex") == 1 and download.is_hidden()
    print("Writer model selection, reopen, reload, fallback and recovery OK")
    close_writer()
    page.set_viewport_size({"width":769,"height":920})
    long_name = "long-option-" * 12
    run("""name=>{
      const list=ui.querySelector('.presets select');
      list.closest('details').open=true;
      list.add(new Option(name,name,true,true));
    }""", long_name)
    def check_dropdown(control):
        assert control.evaluate("""el=>{
          const css=getComputedStyle(el);
          return el.offsetWidth>50 && el.offsetHeight<=45 && css.whiteSpace==='nowrap'
            && css.textOverflow==='ellipsis' && css.backgroundRepeat==='no-repeat'
            && el.selectedOptions[0].textContent.length>100;
        }""")
    check_dropdown(page.locator(".presets select"))
    assert run("""[...ui.querySelectorAll('.community a')].every(a=>
      a.target==='_blank' && a.rel==='noopener noreferrer') && ui.querySelectorAll('.community a').length===2""")
    open_writer([{"provider":"ComfyUI","name":long_name}])
    check_dropdown(model)
    print("More links and narrow dropdowns OK")
    check_clip_import(page, start, audio)
    check_dock_status(page, start, audio)
    check_typing(browser, start, audio)
    browser.close()
    print("Director file drops, validation, busy guard, row order and pickers OK")
