"""Optional offline Chromium readback and vector print of static SVG."""
from contextlib import contextmanager
import os
from pathlib import Path
import shutil

from lxml import etree


@contextmanager
def opened(tree):
    if os.environ.get("FIGCTL_BROWSER", "").lower() == "none":
        raise FileNotFoundError("Browser disabled")
    from playwright.sync_api import sync_playwright
    from playwright.sync_api import Error as BrowserError
    for el in tree.getroot().iter():
        if isinstance(el.tag,str) and (etree.QName(el).localname in ("script","foreignObject","iframe")
                                      or any(k.lower().startswith("on") for k in el.attrib)):
            raise ValueError("Interactive SVG requires manual review before browser rendering")
    xml = etree.tostring(tree.getroot(), encoding="unicode")
    with sync_playwright() as p:
        binaries = [p.chromium.executable_path, shutil.which("chromium"), shutil.which("google-chrome"),
                    shutil.which("chromium-browser"), shutil.which("microsoft-edge")]
        for key in ("PROGRAMFILES", "PROGRAMFILES(X86)", "LOCALAPPDATA"):
            if os.environ.get(key):
                binaries.extend(str(Path(os.environ[key])/q) for q in
                                ("Google/Chrome/Application/chrome.exe","Microsoft/Edge/Application/msedge.exe"))
        executable = next((b for b in binaries if b and Path(b).is_file()),None)
        if not executable:
            raise FileNotFoundError("Chromium not installed")
        try:
            browser = p.chromium.launch(executable_path=executable,timeout=12000)
        except BrowserError as error:
            raise OSError("Chromium could not start") from error
        try:
            page = browser.new_page(java_script_enabled=False)
            page.route("**/*", lambda route: route.abort())
            page.set_content("<style>html,body{margin:0;padding:0}svg{display:block}@page{margin:0}</style>")
            page.evaluate("""xml => {
                const doc = new DOMParser().parseFromString(xml,'image/svg+xml');
                if (doc.documentElement.localName !== 'svg') throw Error('SVG parse failed');
                document.body.appendChild(document.importNode(doc.documentElement,true));
            }""", xml)
            page.evaluate("() => document.fonts.ready")
            yield page
        except BrowserError as error:
            raise ValueError("Browser could not resolve the SVG: " + str(error).splitlines()[0]) from error
        finally:
            browser.close()


MEASURE = """route => {
    const by = id => document.getElementById(id);
    const root = document.querySelector('svg');
    const rootInv = root.getScreenCTM().inverse();
    const matrix = el => rootInv.multiply(el.getScreenCTM());
    const port = r => {
        const el = by(r.id), box = el.getBBox();
        const xy = r.at || [box.x+box.width/2,box.y+box.height/2];
        const pt = new DOMPoint(...xy).matrixTransform(matrix(el));
        return [pt.x,pt.y];
    };
    const line = by(route.id), m = matrix(line), css = getComputedStyle(line);
    const marker = key => {
        const v = css.getPropertyValue('marker-'+key);
        return v==='none' ? null : v.match(/#([^)"']+)/)?.[1] || v;
    };
    const points = [0,line.getTotalLength()].map(n => {
        const p = line.getPointAtLength(n).matrixTransform(m);
        return [p.x,p.y];
    });
    return {ports:[port(route.from),port(route.to)], matrix:[[m.a,m.c,m.e],[m.b,m.d,m.f],[0,0,1]],
            markers:['start','mid','end'].map(marker), points};
}"""


def measure(tree, route):
    with opened(tree) as page:
        return page.evaluate(MEASURE,route)


def paint_matches(tree, color):
    """Read the CSS cascade before applying a scoped recolor; index in XML element order."""
    with opened(tree) as page:
        return page.evaluate("""old => {
            const root = document.querySelector('svg');
            const els = [root, ...root.querySelectorAll('*')];
            if (!CSS.supports('color',old)) throw Error('Invalid source colour');
            const probe = document.createElement('span');
            probe.style.color=old; document.body.appendChild(probe);
            const rgb = getComputedStyle(probe).color; probe.remove();
            return els.map(el => ['fill','stroke'].filter(key => getComputedStyle(el)[key] === rgb));
        }""", color)


def print_pdf(tree, path, width_mm=None):
    with opened(tree) as page:
        dims = page.evaluate("""width => {
            const root = document.querySelector('svg'), vb = root.viewBox.baseVal;
            let r = root.getBoundingClientRect(), w=r.width, h=r.height;
            if ((!root.hasAttribute('width') || !root.hasAttribute('height')) && vb.width && vb.height) {
                w=vb.width; h=vb.height;
            }
            if(width) {h=h*width*96/25.4/w; w=width*96/25.4}
            if(!(w>0 && h>0) || Math.max(w,h)>16000) throw Error('Unsupported SVG page bounds');
            root.style.width=w+'px';root.style.height=h+'px';
            document.documentElement.style.webkitPrintColorAdjust='exact';
            return [w,h];
        }""",width_mm)
        page.pdf(path=str(path),width=str(dims[0])+"px",height=str(dims[1])+"px",
                 print_background=True, page_ranges="1",display_header_footer=False)
