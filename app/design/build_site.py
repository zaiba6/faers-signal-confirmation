"""Build the Signal Checker prototype into one self-contained HTML page.

Run: /usr/local/bin/python3 app/design/build_site.py
Out: app/design/signal_checker.html

Embeds the real numbers so the controls work: the recall curve from the scored
lock-box, and three drugs with their flagged effects. Nothing on the page is a
placeholder. Self-contained, so it also feeds the Figma importer.
"""
import json, math
from pathlib import Path

D = Path(__file__).parent
curve = json.loads((D / "lockbox_curve.json").read_text())
drugs = json.loads((D / "drugs.json").read_text())

HTML = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Signal Checker</title>
<style>
  :root{
    --paper:#fbf7f1; --card:#ffffff; --ink:#20262f; --body:#555f6d; --mute:#8a929e;
    --line:#ece4d9; --line2:#f4eee6;
    --teal:#0f7a6c; --tealsoft:#e3f2ee; --tealdeep:#0a5b50;
    --coral:#d2603c; --coralsoft:#fcefe8;
    --sun:#c08a21;  --sunsoft:#fbf2dd;
    --shadow:0 1px 2px rgba(32,38,47,.05), 0 8px 24px -12px rgba(32,38,47,.14);
  }
  *{box-sizing:border-box;margin:0;padding:0}
  html{scroll-behavior:smooth;scroll-padding-top:86px}
  body{background:var(--paper);color:var(--ink);
       font-family:-apple-system,BlinkMacSystemFont,"Segoe UI",Inter,Roboto,Helvetica,Arial,sans-serif;
       font-size:17px;line-height:1.6;-webkit-font-smoothing:antialiased}

  /* ── header ─────────────────────────────────────────── */
  header{position:sticky;top:0;z-index:50;background:rgba(251,247,241,.92);
         border-bottom:1px solid var(--line);backdrop-filter:blur(8px)}
  .bar{max-width:1120px;margin:0 auto;padding:16px 28px;display:flex;align-items:center;gap:28px}
  .brand{display:flex;align-items:center;gap:11px;font-weight:700;font-size:18px;letter-spacing:-.01em}
  .mark{width:28px;height:28px;border-radius:9px;background:var(--teal);display:flex;
        align-items:center;justify-content:center;color:#fff;font-size:15px;font-weight:700}
  nav{margin-left:auto;display:flex;gap:4px}
  nav a{color:var(--body);text-decoration:none;font-size:15.5px;font-weight:550;
        padding:8px 14px;border-radius:9px}
  nav a:hover{background:var(--line2);color:var(--ink)}
  nav a.on{background:var(--ink);color:#fff}

  main{max-width:1120px;margin:0 auto;padding:0 28px 110px}
  section{padding:68px 0;border-top:1px solid var(--line);scroll-margin-top:72px}
  section:first-of-type{border-top:none;padding-top:54px}
  .eyebrow{font-size:13.5px;font-weight:700;letter-spacing:.09em;text-transform:uppercase;color:var(--teal)}
  h1{font-size:50px;line-height:1.08;letter-spacing:-.03em;font-weight:730;margin-top:16px}
  h2{font-size:33px;line-height:1.2;letter-spacing:-.022em;font-weight:700;margin-top:12px}
  h3{font-size:19px;font-weight:650;letter-spacing:-.01em}
  .lede{font-size:20px;line-height:1.55;color:var(--body);margin-top:18px;max-width:640px}
  .sub{font-size:17px;color:var(--body);margin-top:14px;max-width:660px}

  /* ── info buttons ───────────────────────────────────── */
  .i{display:inline-flex;align-items:center;justify-content:center;width:19px;height:19px;
     border-radius:50%;border:1.5px solid var(--mute);color:var(--mute);font-size:12px;
     font-weight:700;font-style:italic;cursor:pointer;vertical-align:1px;margin-left:7px;
     background:none;font-family:Georgia,serif;line-height:1;flex:none}
  .i:hover{border-color:var(--teal);color:var(--teal);background:var(--tealsoft)}
  .pop{display:none;background:var(--tealsoft);border:1px solid #c9e4dd;border-radius:12px;
       padding:15px 18px;margin-top:14px;font-size:15.5px;line-height:1.58;color:#1d4d46}
  .pop.open{display:block}
  .pop b{color:var(--tealdeep)}

  /* ── cards ──────────────────────────────────────────── */
  .grid{display:grid;gap:18px;margin-top:34px}
  .g3{grid-template-columns:repeat(3,1fr)} .g2{grid-template-columns:repeat(2,1fr)}
  .card{background:var(--card);border:1px solid var(--line);border-radius:15px;padding:26px 28px;
        box-shadow:var(--shadow)}
  .card .num{font-size:42px;font-weight:720;letter-spacing:-.03em;line-height:1.05}
  .card .cap{font-size:16px;color:var(--body);margin-top:10px}
  .card.tealish{background:var(--tealsoft);border-color:#cde6e0}
  .card.tealish .num{color:var(--tealdeep)}
  .card.coralish{background:var(--coralsoft);border-color:#f2d6c9}
  .card.coralish .num{color:var(--coral)}

  .banner{background:var(--sunsoft);border:1px solid #efdfbb;border-radius:15px;
          padding:22px 26px;margin-top:30px;font-size:17px;line-height:1.6;color:#6b5317}
  .banner b{color:#50400f}

  /* ── bar chart ──────────────────────────────────────── */
  .chart{display:flex;align-items:flex-end;gap:16px;height:210px;margin-top:30px}
  .cb{flex:1;display:flex;flex-direction:column;justify-content:flex-end;align-items:center;height:100%}
  .cb span{font-size:14px;font-weight:700;color:var(--teal);margin-bottom:8px}
  .cb i{display:block;width:100%;background:#dfe9e7;border-radius:7px 7px 0 0}
  .cb i.hi{background:var(--teal)}
  .cb b{font-size:14.5px;color:var(--mute);margin-top:11px;font-weight:600}

  /* ── explorer ───────────────────────────────────────── */
  .picker{display:flex;gap:10px;flex-wrap:wrap;margin-top:26px}
  .chip{border:1px solid var(--line);background:var(--card);border-radius:999px;padding:10px 18px;
        font-size:15.5px;font-weight:600;color:var(--body);cursor:pointer}
  .chip:hover{border-color:var(--teal);color:var(--teal)}
  .chip.on{background:var(--ink);border-color:var(--ink);color:#fff}
  .list{margin-top:26px;background:var(--card);border:1px solid var(--line);border-radius:15px;
        overflow:hidden;box-shadow:var(--shadow)}
  .r{display:flex;align-items:center;gap:18px;padding:15px 26px;border-top:1px solid var(--line2)}
  .r:first-child{border-top:none}
  .r .nm{width:250px;font-weight:620;font-size:16.5px}
  .r .tk{flex:1;height:14px;background:var(--line2);border-radius:7px;overflow:hidden}
  .r .tk i{display:block;height:14px;border-radius:7px;background:#c9d2d9}
  .r .rt{width:96px;text-align:right;font-size:15px;color:var(--mute)}
  .r .st{width:150px;text-align:right;font-size:15px;color:var(--mute)}
  .r.yes{background:#f4fbf9}
  .r.yes .tk i{background:var(--teal)}
  .r.yes .st{color:var(--tealdeep);font-weight:650}
  .legend{display:flex;gap:22px;margin-top:18px;font-size:15px;color:var(--body)}
  .key{display:inline-block;width:13px;height:13px;border-radius:4px;vertical-align:-2px;margin-right:8px}

  /* ── slider ─────────────────────────────────────────── */
  .sliderwrap{background:var(--card);border:1px solid var(--line);border-radius:15px;
              padding:30px 32px;margin-top:30px;box-shadow:var(--shadow)}
  .srow{display:flex;justify-content:space-between;align-items:baseline}
  .srow .lab{font-size:16px;font-weight:650;color:var(--body)}
  .srow .val{font-size:28px;font-weight:720;letter-spacing:-.02em}
  input[type=range]{-webkit-appearance:none;appearance:none;width:100%;height:8px;border-radius:5px;
       background:linear-gradient(90deg,var(--teal) 0%,var(--teal) 14%,var(--line) 14%,var(--line) 100%);
       margin-top:20px;outline:none}
  input[type=range]::-webkit-slider-thumb{-webkit-appearance:none;width:26px;height:26px;border-radius:50%;
       background:#fff;border:3px solid var(--teal);cursor:pointer;box-shadow:0 2px 6px rgba(0,0,0,.14)}
  .marks{display:flex;justify-content:space-between;font-size:14.5px;color:var(--mute);margin-top:14px}
  .out{display:grid;grid-template-columns:repeat(3,1fr);gap:18px;margin-top:26px}
  .out .b{border:1px solid var(--line);border-radius:13px;padding:20px 22px;background:var(--paper)}
  .out .b .n{font-size:34px;font-weight:720;letter-spacing:-.025em}
  .out .b .c{font-size:15px;color:var(--body);margin-top:7px}
  .out .b.alarm{background:var(--coralsoft);border-color:#f0d3c6} .out .b.alarm .n{color:var(--coral)}
  .out .b.good{background:var(--tealsoft);border-color:#cde6e0} .out .b.good .n{color:var(--tealdeep)}

  /* ── limits ─────────────────────────────────────────── */
  .lim{background:var(--card);border:1px solid var(--line);border-radius:15px;margin-top:20px;
       box-shadow:var(--shadow);overflow:hidden}
  .li{padding:22px 26px;border-top:1px solid var(--line2)}
  .li:first-child{border-top:none}
  .li h3{display:flex;align-items:center}
  .li p{font-size:16px;color:var(--body);margin-top:8px}

  footer{border-top:1px solid var(--line);padding:30px 0 0;margin-top:20px;font-size:15px;color:var(--mute)}
  @media (max-width:900px){
    .g3,.g2,.out{grid-template-columns:1fr} h1{font-size:36px} nav{display:none}
    .r .nm{width:auto} .r .rt,.r .st{width:auto}
  }
</style>
</head>
<body>

<header>
  <div class="bar">
    <div class="brand"><span class="mark">S</span> Signal Checker</div>
    <nav>
      <a href="#top" class="on">Overview</a>
      <a href="#data">The data</a>
      <a href="#explore">Explore</a>
      <a href="#works">Does it work?</a>
      <a href="#limits">Limits</a>
    </nav>
  </div>
</header>

<main>

<!-- ───────────────── overview ───────────────── -->
<section id="top">
  <div class="eyebrow">FDA adverse event reports, 2016–2023</div>
  <h1>When a side effect starts<br>showing up, does the label<br>ever catch up?</h1>
  <p class="lede">Some drug and side-effect pairs get flagged because they appear together far more
    often than chance would explain. Only a few ever lead the FDA to change the drug's label.
    This tool tries to tell which.</p>

  <div class="grid g3">
    <div class="card"><div class="num">241,427</div>
      <div class="cap">pairs flagged over seven and a half years</div></div>
    <div class="card tealish"><div class="num">964</div>
      <div class="cap">went on to a label change within three years</div></div>
    <div class="card"><div class="num">1 in 250</div>
      <div class="cap">so nearly everything flagged comes to nothing
        <button class="i" onclick="pop('p1')">i</button></div>
      <div class="pop" id="p1"><b>Why so few?</b> A flag only means the pair appears unusually often in
        voluntary reports. Most of those have an ordinary explanation — the illness itself, another drug,
        a wave of reports after a news story. The label only changes when the evidence holds up.</div>
    </div>
  </div>

  <div class="banner"><b>That rarity is the whole problem.</b> Someone reading flagged signals in order
    is hunting for about four real ones in every thousand.</div>
</section>

<!-- ───────────────── data ───────────────── -->
<section id="data">
  <div class="eyebrow">The data</div>
  <h2>Steady flagging, falling confirmation</h2>
  <p class="sub">A pair counts as flagged when it has at least three reports and appears more often than
    expected. Bars are how many were flagged that year; the figure above each is the share that later
    reached a label change.<button class="i" onclick="pop('p2')">i</button></p>
  <div class="pop" id="p2"><b>Is this just missing recent records?</b> No — it was checked. The drop shows
    up at twelve months after flagging, a point that closed years ago and can't still be waiting on
    paperwork. It's a real change over time.</div>

  <div class="chart">
    __CHART__
  </div>

  <div class="banner"><b>What it means for the tool.</b> Anything learned from 2016 is being applied to a
    world where confirmations have become four times rarer.</div>
</section>

<!-- ───────────────── explore ───────────────── -->
<section id="explore">
  <div class="eyebrow">Explore</div>
  <h2>Look up a drug</h2>
  <p class="sub">Every side effect flagged for it, strongest signal first. Green means the FDA did later
    write it into the label.</p>

  <div class="picker" id="picker">__CHIPS__</div>

  <div class="list" id="list"></div>

  <div class="legend">
    <span><span class="key" style="background:var(--teal)"></span>label later changed</span>
    <span><span class="key" style="background:#c9d2d9"></span>no label change in three years</span>
    <span style="margin-left:auto;color:var(--mute)">bar length = strength of the signal</span>
  </div>

  <div class="banner" style="background:var(--tealsoft);border-color:#cde6e0;color:#1d4d46">
    <b>Look at the order.</b> The ones that reached the label are not the ones with the strongest
    signal. If signal strength alone told you what mattered, there would be no project here.</div>
</section>

<!-- ───────────────── works ───────────────── -->
<section id="works">
  <div class="eyebrow">Does it work?</div>
  <h2>Tested once, on years it had never seen</h2>
  <p class="sub">The model learned from 2016–2019 and was tested on late 2022 and early 2023 — 27,690
    flagged pairs holding 52 real ones. No second attempt.<button class="i" onclick="pop('p3')">i</button></p>
  <div class="pop" id="p3"><b>Why that matters.</b> Testing on a later stretch of time, kept sealed until
    the end, is the closest you can get to asking how it would do tomorrow. Testing on a random slice of
    the same years would let it learn from the future.</div>

  <div class="grid g2">
    <div class="card"><div class="num">1 in 530</div>
      <div class="cap">hit rate if you read flagged signals in any old order</div></div>
    <div class="card tealish"><div class="num">5× better</div>
      <div class="cap">real ones pushed much higher once the model sorts them</div></div>
  </div>

  <div class="sliderwrap">
    <div class="srow">
      <span class="lab">Signals you have time to read each quarter</span>
      <span class="val" id="kval">100</span>
    </div>
    <input type="range" id="k" min="0" max="__KMAX__" value="__KDEF__" oninput="upd()">
    <div class="marks"><span>10</span><span>100</span><span>500</span><span>2,000</span><span>all 27,690</span></div>

    <div class="out">
      <div class="b alarm" id="b1"><div class="n" id="found">0</div><div class="c">of the 52 real signals found</div></div>
      <div class="b" ><div class="n" id="prec">0.0%</div><div class="c">of what you read is a real one</div></div>
      <div class="b" ><div class="n" id="rest">52</div><div class="c">real signals still buried below the cut</div></div>
    </div>
  </div>

  <div class="banner" style="background:var(--coralsoft);border-color:#f0d3c6;color:#7a3b22">
    <b>The honest headline.</b> The model sorts the list well and still hands you nothing in the first
    hundred — the first real signal sits at number 112, twelve places past where a reviewer would stop.
    Sorting a long list well is not the same as having a useful shortlist.</div>
</section>

<!-- ───────────────── limits ───────────────── -->
<section id="limits">
  <div class="eyebrow">Before you use any of this</div>
  <h2>What it can't tell you</h2>

  <div class="lim">
    <div class="li"><h3>It isn't medical or regulatory advice<button class="i" onclick="pop('l1')">i</button></h3>
      <p>It describes a pattern in past FDA paperwork. Nothing here says a drug is dangerous or safe.</p>
      <div class="pop" id="l1">Built as a student project to study how well label changes can be
        anticipated from report data. It has not been validated for any clinical or regulatory use.</div></div>

    <div class="li"><h3>“No label change” doesn't mean safe<button class="i" onclick="pop('l2')">i</button></h3>
      <p>It means the FDA didn't update that label within three years. Plenty of real effects never do.</p>
      <div class="pop" id="l2">So the thing being predicted is a regulatory action, not a biological fact.
        A pair the tool ranks low may still be a genuine side effect that simply never reached a label.</div></div>

    <div class="li"><h3>Reports are voluntary and uneven<button class="i" onclick="pop('l3')">i</button></h3>
      <p>News coverage, lawsuits and reminders all move report counts, and none of that is about the drug.</p>
      <div class="pop" id="l3">Pairs whose reports arrive in one big burst are excluded for this reason —
        they aren't independent observations, and they make the signal look stronger than it is.</div></div>

    <div class="li"><h3>Finding the label changes is imperfect<button class="i" onclick="pop('l4')">i</button></h3>
      <p>A change is spotted when the label names the side effect. Worded differently, it gets missed —
        roughly one in three.</p>
      <div class="pop" id="l4">That estimate rests on a hand-check of a small sample, and the sample was
        judged by an AI pass that a person hasn't reviewed yet. It is the weakest number on this page and
        it is labelled that way everywhere it appears.</div></div>

    <div class="li"><h3>The scores are not probabilities<button class="i" onclick="pop('l5')">i</button></h3>
      <p>They put signals in order, nothing more. A score of 0.8 does not mean an 80% chance of anything.</p>
      <div class="pop" id="l5">Which is why this tool only ever asks “how many can you read?” and never
        shows a percentage chance next to a drug.</div></div>
  </div>
</section>

<footer>Student project · built from public FDA adverse event reports and label change records ·
  not for clinical or regulatory use</footer>
</main>

<script>
const CURVE = __CURVE__, DRUGS = __DRUGS__, TOTPOS = __POS__, N = __N__;

function pop(id){ document.getElementById(id).classList.toggle('open'); }

function foundAt(k){
  let last = 0;
  for (const [kk, c] of CURVE){ if (kk <= k) last = c; else break; }
  return last;
}
function upd(){
  const el = document.getElementById('k');
  const k = CURVE[+el.value][0], f = foundAt(k);
  document.getElementById('kval').textContent = k.toLocaleString();
  document.getElementById('found').textContent = f;
  document.getElementById('prec').textContent = (100*f/k).toFixed(f/k < .01 ? 2 : 1) + '%';
  document.getElementById('rest').textContent = TOTPOS - f;
  document.getElementById('b1').className = 'b ' + (f === 0 ? 'alarm' : 'good');
  const pct = 100*(+el.value)/(CURVE.length-1);
  el.style.background = `linear-gradient(90deg,var(--teal) 0%,var(--teal) ${pct}%,var(--line) ${pct}%,var(--line) 100%)`;
}

function draw(name){
  const rows = DRUGS[name], max = Math.max(...rows.map(r => Math.log10(r[2]+1)));
  document.getElementById('list').innerHTML = rows.map(r => {
    const w = Math.max(4, 100*Math.log10(r[2]+1)/max);
    return `<div class="r ${r[4] ? 'yes' : ''}">
      <div class="nm">${r[0]}</div>
      <div class="tk"><i style="width:${w}%"></i></div>
      <div class="rt">${r[1]} reports</div>
      <div class="st">${r[4] ? 'label changed' : '—'}</div></div>`;
  }).join('');
  document.querySelectorAll('#picker .chip').forEach(c =>
    c.classList.toggle('on', c.dataset.d === name));
}

document.querySelectorAll('#picker .chip').forEach(c =>
  c.onclick = () => draw(c.dataset.d));
draw(Object.keys(DRUGS)[0]);
upd();

const secs = [...document.querySelectorAll('section')];
addEventListener('scroll', () => {
  const y = scrollY + 140;
  let cur = secs[0].id;
  for (const s of secs) if (s.offsetTop <= y) cur = s.id;
  document.querySelectorAll('nav a').forEach(a =>
    a.classList.toggle('on', a.getAttribute('href') === '#' + cur));
});
</script>
</body>
</html>
"""

YEARS = [("2016", 33875, "0.81%"), ("2017", 31845, "0.54%"), ("2018", 35239, "0.40%"),
         ("2019", 34712, "0.37%"), ("2020", 34429, "0.27%"), ("2021", 29712, "0.21%"),
         ("2022", 27779, "0.24%"), ("2023", 13836, "0.21%")]
mx = max(n for _, n, _ in YEARS)
chart = "\n    ".join(
    f'<div class="cb"><span>{r}</span><i class="{"hi" if y in ("2022","2023") else ""}" '
    f'style="height:{100*n/mx:.0f}%"></i><b>{y}</b></div>' for y, n, r in YEARS)

chips = "\n    ".join(
    f'<button class="chip" data-d="{k}">{k}</button>' for k in drugs)

# default slider position = the stop nearest 100
kdef = min(range(len(curve["curve"])), key=lambda i: abs(curve["curve"][i][0] - 100))

out = (HTML.replace("__CHART__", chart).replace("__CHIPS__", chips)
           .replace("__CURVE__", json.dumps(curve["curve"]))
           .replace("__DRUGS__", json.dumps(drugs))
           .replace("__POS__", str(curve["pos"])).replace("__N__", str(curve["n"]))
           .replace("__KMAX__", str(len(curve["curve"]) - 1)).replace("__KDEF__", str(kdef)))
(D / "signal_checker.html").write_text(out)
print(f"wrote app/design/signal_checker.html  ({len(out):,} bytes, "
      f"{len(drugs)} drugs, {len(curve['curve'])} slider stops)")

# A second copy with the JavaScript-driven parts already filled in. The Figma importer
# serializes the document, so anything a script writes at runtime would arrive empty.
first = list(drugs)[0]
rows = drugs[first]
mxl = max(math.log10(r[2] + 1) for r in rows)
listhtml = "".join(
    f'<div class="r {"yes" if r[4] else ""}"><div class="nm">{r[0]}</div>'
    f'<div class="tk"><i style="width:{max(4, 100*math.log10(r[2]+1)/mxl):.0f}%"></i></div>'
    f'<div class="rt">{r[1]} reports</div>'
    f'<div class="st">{"label changed" if r[4] else "—"}</div></div>' for r in rows)
static = (out.replace('<div class="list" id="list"></div>',
                      f'<div class="list" id="list">{listhtml}</div>')
             .replace(f'<button class="chip" data-d="{first}">',
                      f'<button class="chip on" data-d="{first}">'))
(D / "signal_checker_static.html").write_text(static)
print("wrote app/design/signal_checker_static.html (for the Figma importer)")
