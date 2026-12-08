"""Build the Signal Checker prototype into one self-contained HTML page.

Run: /usr/local/bin/python3 app/design/build_explorer_data.py   (only when the
     cohort changes - writes explorer.json, which this script inlines)
     /usr/local/bin/python3 app/design/build_site.py
Out: app/design/signal_checker.html
     app/design/signal_checker_static.html   (for the Figma importer)
     docs/index.html                         (what GitHub Pages publishes)

Embeds the real numbers so the controls work: the recall curve from the scored
lock-box, and every flagged drug-event pair in the cohort. Nothing on the page is
a placeholder and nothing in the explorer is sampled or truncated. Self-contained,
so it also feeds the Figma importer.
"""
import json, math
from pathlib import Path

D = Path(__file__).parent
ROOT_REPO = D.parents[1]
curve = json.loads((D / "lockbox_curve.json").read_text())
# built by app/design/build_explorer_data.py straight from the cohort parquet
X = json.loads((D / "explorer.json").read_text())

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
  .explorer{display:grid;grid-template-columns:340px 1fr;gap:22px;margin-top:28px;align-items:start}
  .side{background:var(--card);border:1px solid var(--line);border-radius:15px;box-shadow:var(--shadow);
        overflow:hidden}
  .search{display:flex;align-items:center;gap:10px;padding:14px 18px;border-bottom:1px solid var(--line2)}
  .search input{border:none;outline:none;font-size:16px;width:100%;background:none;color:var(--ink);
        font-family:inherit}
  .search input::placeholder{color:var(--mute)}
  .search .mg{color:var(--mute);font-size:17px}
  .filters{display:flex;gap:7px;padding:12px 16px;border-bottom:1px solid var(--line2);flex-wrap:wrap}
  .ft{border:1px solid var(--line);background:var(--paper);border-radius:999px;padding:7px 13px;
      font-size:13.5px;font-weight:620;color:var(--body);cursor:pointer}
  .ft:hover{border-color:var(--teal);color:var(--teal)}
  .ft.on{background:var(--ink);border-color:var(--ink);color:#fff}
  .druglist{max-height:620px;overflow-y:auto}
  .dl{display:flex;align-items:center;gap:10px;padding:12px 18px;border-top:1px solid var(--line2);
      cursor:pointer}
  .dl:first-child{border-top:none}
  .dl:hover{background:var(--line2)}
  .dl.on{background:var(--tealsoft)}
  .dl .dn{flex:1;font-size:15px;font-weight:600;line-height:1.3}
  .dl .dc{font-size:13px;color:var(--mute);white-space:nowrap}
  .dl .badge{background:var(--teal);color:#fff;border-radius:999px;padding:2px 8px;font-size:12.5px;
      font-weight:700}
  .count{padding:11px 18px;font-size:13.5px;color:var(--mute);background:var(--paper);
      border-top:1px solid var(--line2)}
  .dhead{display:flex;align-items:baseline;gap:14px;margin-bottom:14px;flex-wrap:wrap}
  .dhead h3{font-size:22px}
  .dhead .m{font-size:15px;color:var(--mute)}
  .dhead .sortby{margin-left:auto;font-size:14px;color:var(--mute)}
  .ptools .sortby{font-size:14px;color:var(--mute)}
  .sortby b{font-weight:620;color:var(--body)}
  .sortby button{border:none;background:none;font:inherit;color:var(--teal);
      cursor:pointer;padding:0 0 0 8px;text-decoration:underline}
  .r.hd [data-sk].on2{color:var(--body)}
  .list{background:var(--card);border:1px solid var(--line);border-radius:15px;
        overflow:hidden;box-shadow:var(--shadow)}
  .r{display:flex;align-items:center;gap:16px;padding:13px 22px;border-top:1px solid var(--line2)}
  .r:first-child{border-top:none}
  .r .nm{width:230px;font-weight:620;font-size:16px}
  .r .tk{flex:1;height:14px;background:var(--line2);border-radius:7px;overflow:hidden}
  .r .tk i{display:block;height:14px;border-radius:7px;background:#c9d2d9}
  .r .rt{width:88px;text-align:right;font-size:14.5px;color:var(--mute)}
  .r .st{width:136px;text-align:right;font-size:14.5px;color:var(--mute)}
  .r .rk{width:132px;text-align:right;font-size:13px;color:var(--mute);white-space:nowrap}
  .r.yes{background:#f4fbf9}
  .r.yes .tk i{background:var(--teal)}
  .r.yes .st{color:var(--tealdeep);font-weight:650}
  .dl-btn{display:inline-block;margin-top:26px;background:var(--teal);color:#fff;text-decoration:none;
      font-size:16.5px;font-weight:650;padding:15px 28px;border-radius:12px;box-shadow:var(--shadow)}
  .dl-btn:hover{background:var(--tealdeep)}
  .r.hd{background:var(--paper);font-size:13.5px;font-weight:700;letter-spacing:.05em;
      text-transform:uppercase;color:var(--mute)}
  .r.hd .tk{background:none;height:auto;border-radius:0}
  .r.hd .nm,.r.hd .dg{font-size:13.5px;font-weight:700}
  .r.hd [data-sk]{cursor:pointer;user-select:none;white-space:nowrap}
  .r.hd [data-sk]:hover{color:var(--teal)}
  .r.hd [data-sk].on{color:var(--ink)}
  .r.hd .ar{visibility:hidden}
  .r .ev{flex:1;font-size:16px}
  .r.gap{color:var(--mute);font-style:italic}
  .legend{display:flex;gap:22px;margin-top:18px;font-size:15px;color:var(--body)}
  .key{display:inline-block;width:13px;height:13px;border-radius:4px;vertical-align:-2px;margin-right:8px}
  .tabs{display:flex;gap:8px;margin-top:26px;align-items:center;flex-wrap:wrap}
  .tab{border:1px solid var(--line);background:var(--card);border-radius:11px;padding:10px 18px;
      font-size:15px;font-weight:650;color:var(--body);cursor:pointer;font-family:inherit}
  .tab:hover{border-color:var(--teal);color:var(--teal)}
  .tab.on{background:var(--ink);border-color:var(--ink);color:#fff}
  .tabs .sp{margin-left:auto}
  .ptools{display:flex;gap:12px;align-items:center;margin-top:28px;flex-wrap:wrap}
  .ptools .search{flex:1;min-width:280px;border:1px solid var(--line);border-radius:13px;
      background:var(--card);box-shadow:var(--shadow)}
  .r.click{cursor:pointer}
  .r.click:hover{background:var(--line2)}
  .r.yes.click:hover{background:#eaf6f3}
  .r .dg{flex:1;font-size:16px;font-weight:620}
  .r .lk{cursor:pointer}
  .r .lk:hover{color:var(--teal);text-decoration:underline}
  .r .ar{color:var(--mute);width:16px;text-align:right;font-size:15px}
  .more{padding:14px 22px;border-top:1px solid var(--line2);text-align:center;
      font-size:14.5px;color:var(--mute);background:var(--paper)}
  .more button{border:1px solid var(--line);background:var(--card);border-radius:999px;
      padding:8px 18px;font-size:14px;font-weight:650;color:var(--body);cursor:pointer;
      font-family:inherit;margin-left:10px}
  .more button:hover{border-color:var(--teal);color:var(--teal)}
  .empty{padding:34px 22px;text-align:center;color:var(--mute);font-size:15.5px}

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
    .r .nm{width:auto} .r .rt,.r .st{width:auto} .explorer{grid-template-columns:1fr}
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
      <a href="#export">Take it away</a>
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
        voluntary reports. Most have an ordinary explanation. The illness itself, another drug, a wave of reports
        after a news story. The label only changes when the evidence holds up.</div>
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
    expected. Bars are how many were flagged that year. The figure above each bar is the share that later reached a label change.<button class="i" onclick="pop('p2')">i</button></p>
  <div class="pop" id="p2"><b>Is this just missing recent records?</b> No. It was checked. The drop shows up at twelve months after flagging, a point that closed years ago and
  cannot still be waiting on paperwork. It is a real change over time.</div>

  <div class="chart">
    __CHART__
  </div>

  <div class="banner"><b>What it means for the tool.</b> Anything learned from 2016 is being applied to a
    world where confirmations have become four times rarer.</div>
</section>

<!-- ───────────────── explore ───────────────── -->
<section id="explore">
  <div class="eyebrow">Explore</div>
  <h2>Browse every flagged pair</h2>
  <p class="sub">All __NPAIRS__ flagged drug–effect pairs: __NDRUGS__ drugs, __NEVENTS__ effects,
    __NPOS__ of which the FDA later wrote into a label. Start from a drug, from an effect, or from the
    pairs themselves. Click any row to follow it the other way.<button class="i" onclick="pop('p4')">i</button></p>
  <div class="pop" id="p4"><b>What a row is.</b> One drug, one effect, and the quarter the pair first
    crossed the flagging rule. That rule is three reports or more, with the lower end of the reporting-odds
    interval above 1. <b>Green</b> means a safety labelling change named that effect for that drug within the next
    three years. In the drug and effect views, the bar is the strength of the signal at flagging. The rank beside each row is where it sits when the signal statistic alone does the ordering. Those ranks
    are the thing to look at: the confirmed ones are often a long way down.</div>

  <div class="tabs" id="xtabs">
    <button class="tab on" data-mode="drug">By drug</button>
    <button class="tab" data-mode="event">By effect</button>
    <button class="tab" data-mode="pair">All pairs</button>
    <span class="sp"></span>
    <button class="ft on" data-filt="all">Everything</button>
    <button class="ft" data-filt="conf">Only label changes</button>
  </div>

  <div class="explorer" id="pane_browse">
    <aside class="side">
      <div class="search"><span class="mg">&#9906;</span>
        <input id="q" placeholder="Search drugs&hellip;"></div>
      <div class="druglist" id="druglist"></div>
      <div class="count" id="count"></div>
    </aside>

    <div>
      <div class="dhead"><h3 id="dname">&mdash;</h3><span class="m" id="dmeta"></span>
        <span class="sortby" id="bsortby"></span></div>
      <div class="list" id="list"></div>
    </div>
  </div>

  <div id="pane_pairs" style="display:none">
    <div class="ptools">
      <div class="search"><span class="mg">&#9906;</span>
        <input id="pq" placeholder="Search any drug or effect&hellip;"></div>
      <span class="sortby" id="psortby"></span>
    </div>
    <div class="dhead" style="margin-top:20px"><h3 id="pname">All flagged pairs</h3>
      <span class="m" id="pmeta"></span></div>
    <div class="list" id="plist"></div>
  </div>

  <div class="legend">
    <span><span class="key" style="background:var(--teal)"></span>label later changed</span>
    <span><span class="key" style="background:#c9d2d9"></span>no label change in three years</span>
    <span style="margin-left:auto;color:var(--mute)">bar length = strength of the signal</span>
  </div>

  <div class="banner" style="background:var(--tealsoft);border-color:#cde6e0;color:#1d4d46">
    <b>Look at the rank column.</b> With the label changes pulled to the top, their place in the
    signal ordering is the thing worth seeing. It is often a long way down. If signal strength alone told you
    what mattered, there would be no project here.</div>
</section>

<!-- ───────────────── works ───────────────── -->
<section id="works">
  <div class="eyebrow">Does it work?</div>
  <h2>Tested once, on years it had never seen</h2>
  <p class="sub">The model learned from 2016–2019 and was tested on late 2022 and early 2023. That window holds 27,690
  flagged pairs and 52 real ones. No second attempt.<button class="i" onclick="pop('p3')">i</button></p>
  <div class="pop" id="p3"><b>Why that matters.</b> Testing on a later stretch of time, kept sealed until
    the end, is the closest you can get to asking how it would do tomorrow. Testing on a random slice of
    the same years would let it learn from the future.</div>

  <div class="grid g2">
    <div class="card"><div class="num">1 in 530</div>
      <div class="cap">hit rate if you read flagged signals in any old order</div></div>
    <div class="card tealish"><div class="num">4.8× better</div>
      <div class="cap">real ones pushed much higher once the model sorts them<br><span style="font-size:14px;color:var(--mute)">lift 4.84, 95% CI 2.62 to 8.37</span></div></div>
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
    <b>The honest headline.</b> The first real signal sits at number 112. A reviewer who stopped at a hundred
    would have found nothing. But 52 confirmations in 27,690 pairs is thin. At this model's ranking, an
    empty first hundred comes up four times in ten. A list that short cannot be judged. Read 250 and you
    find 4, eight times what random picking gives. Read 1,000 and you find 13, a quarter of every
    confirmation in the window.</div>
</section>

<!-- ───────────────── export ───────────────── -->
<section id="export">
  <div class="eyebrow">Take it away</div>
  <h2>The whole ranked list, as a spreadsheet</h2>
  <p class="sub">All 27,690 flagged pairs from the held-out window, in the order the model put them,
    with what actually happened to each one.<button class="i" onclick="pop('p5')">i</button></p>
  <div class="pop" id="p5"><b>Why the outcome column is in there.</b> So you can check the ranking
    instead of believing it. Sort by the last column and see for yourself how far down the first
    confirmed pair sits.</div>

  <a class="dl-btn" href="watchlist_lockbox.csv" download>⭳&nbsp;&nbsp;Download the watchlist (CSV, 1.8 MB)</a>

  <div class="list" style="margin-top:28px">
    <div class="r hd"><div class="nm">Drug</div><div class="ev">Adverse event</div>
      <div class="rt">Rank</div><div class="st">Outcome</div></div>
    __PREVIEW__
  </div>

  <div class="banner" style="margin-top:26px"><b>There is no probability column, on purpose.</b>
    The scores are not calibrated, so a “61% chance” beside a real drug name would be invented. The model makes
    an order. The file carries that order and nothing else. Its first rows say so, and record that the top
    100 held none of the 52.</div>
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
      <div class="pop" id="l3">Pairs whose reports arrive in one big burst are excluded for this reason. They aren't independent
      observations, and they make the signal look stronger than it is.</div></div>

    <div class="li"><h3>Finding the label changes is imperfect<button class="i" onclick="pop('l4')">i</button></h3>
      <p>A change is spotted when the label names the side effect. Worded differently, it gets missed. That is roughly one in three.</p>
      <div class="pop" id="l4">Two numbers, and only one of them is solid. When the matcher does fire it is usually right. All 52 confirmations in the held-out window were checked by
      hand, one at a time, and 48 hold up, about 92%. What it MISSES is the weak number, roughly one in
      three. That rests on a small sample first judged by an AI pass. Twenty of those rows have since been
      re-read by hand, blind, and the two that drive the figure both held. That is reassuring, not
      conclusive. Seventy rows are still AI-only, and the whole estimate turns on two confirmed misses. It is labelled that way
        everywhere it appears.</div></div>

    <div class="li"><h3>Some “new” effects were already on the label<button class="i" onclick="pop('l6')">i</button></h3>
      <p>The check for what a label already said reads one product per ingredient. On 19 of the 52 that was a
      different product, sometimes a different route.</p>
      <div class="pop" id="l6">An eye drop was checked against an oral tablet's label, an IV sedative against
        a sublingual film's. So a pair whose effect was already documented can still enter the list and be
        counted as newly confirmed. Of the 52, 10 turned out to be already labelled before the flag. That is a floor, not a count, because
        nothing in the data marks the rest.</div></div>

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
const CURVE = __CURVE__, X = __EXPLORER__, TOTPOS = __POS__, N = __N__;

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

// ── explorer ────────────────────────────────────────────────────────────────
// X.pairs is every flagged pair, already ordered by signal strength (ror_lcl)
// descending, so a pair's position inside a drug's or an effect's index IS its
// rank by signal. Nothing here is truncated.
const XD = X.drugs, XE = X.events, XQ = X.quarters, XP = X.pairs;
const XDL = XD.map(n => n.toLowerCase()), XEL = XE.map(n => n.toLowerCase());

const byDrug = XD.map(() => []), byEvent = XE.map(() => []);
const confDrug = new Int32Array(XD.length), confEvent = new Int32Array(XE.length);
const confIdx = [];
for (let i = 0; i < XP.length; i++){
  const p = XP[i];
  byDrug[p[0]].push(i); byEvent[p[1]].push(i);
  if (p[5]){ confDrug[p[0]]++; confEvent[p[1]]++; confIdx.push(i); }
}
const rankD = new Int32Array(XP.length), rankE = new Int32Array(XP.length);
byDrug.forEach(ix => ix.forEach((i, k) => rankD[i] = k + 1));
byEvent.forEach(ix => ix.forEach((i, k) => rankE[i] = k + 1));
const nConfDrug = confDrug.filter(c => c).length, nConfEvent = confEvent.filter(c => c).length;

let mode = 'drug', filt = 'all';
// One sort per pane, held as a stack: the first entry decides the order and the
// rest break its ties, so clicking a second heading keeps the first one's work.
// d = -1 puts the largest first, d = 1 the smallest.
const MAXKEYS = 3;
let bsort = [{k: 'outcome', d: -1}], psort = [{k: 'outcome', d: -1}];
let selD = 0, selE = 0, shown = 20, pshown = 150;
const PAGE = 150;
// The drug and effect tables open at 20 rows. A drug can be flagged for hundreds,
// and the point of the view is the shape of the list, not its tail.
const BPAGE = 20, STEPS = [50, 100];
const $ = id => document.getElementById(id);
const esc = t => t.replace(/&/g, '&amp;').replace(/</g, '&lt;');
const n0 = v => v.toLocaleString();

// XD and XE are themselves alphabetical, so sorting by name is an integer sort on
// the index, and never a localeCompare across a quarter of a million rows.
const KEYVAL = {
  drug:    i => XP[i][0],        // XD is alphabetical, so the index sorts by name
  event:   i => XP[i][1],        // and so is XE
  reports: i => XP[i][2],
  signal:  i => XP[i][3],
  quarter: i => XP[i][4],
  outcome: i => XP[i][5],
  rank:    i => -i,              // #1 is the strongest signal, so rank runs with -i
};
// `ix` always arrives in signal order (XP is ror_lcl descending), so a lone signal
// or rank key is a reverse at most and a lone outcome key is a two-bucket split.
// Those two shortcuts matter: renderPairs runs on every keystroke over as many as
// 241,427 rows. Anything stacked pays for one real sort, on a click, not a keypress.
function order(ix, st){
  if (!st.length) return ix;
  if (st.length === 1){
    const {k, d} = st[0];
    if (k === 'signal' || k === 'rank'){
      const asIs = k === 'rank' ? d === 1 : d === -1;
      return asIs ? ix : ix.slice().reverse();
    }
    if (k === 'outcome'){
      const a = [], b = [];
      for (const i of ix) (XP[i][5] ? a : b).push(i);
      return d === -1 ? a.concat(b) : b.concat(a);
    }
  }
  return ix.slice().sort((p, q) => {
    for (const {k, d} of st){
      const v = d * (KEYVAL[k](p) - KEYVAL[k](q));
      if (v) return v;
    }
    return p - q;                // last resort: the cohort's own signal order
  });
}

const ARROW = d => d === 1 ? '\u2191' : '\u2193';
const SUP = ['', '\u00b9', '\u00b2', '\u00b3'];
function th(st, k, label, cls){
  const at = st.findIndex(e => e.k === k);
  const mark = at < 0 ? ''
    : ` ${ARROW(st[at].d)}${st.length > 1 ? SUP[at + 1] : ''}`;
  return `<div class="${cls} ${at === 0 ? 'on' : at > 0 ? 'on2' : ''}" `
       + `data-sk="${k}">${label}${mark}</div>`;
}
// a fresh column opens the way people expect it to: names A-Z and ranks from #1,
// everything else largest first.
const ASC_FIRST = {drug: 1, event: 1, rank: 1};
// Clicking the column that is already deciding the order reverses it. Clicking any
// other heading makes it the decider and pushes the old one down to break its ties,
// which is what "let the other column stay" means.
function setSort(st, k){
  const at = st.findIndex(e => e.k === k);
  if (at === 0){ st[0].d = -st[0].d; return; }
  const e = at > 0 ? st.splice(at, 1)[0] : {k, d: ASC_FIRST[k] || -1};
  st.unshift(e);
  st.length = Math.min(st.length, MAXKEYS);
}
function sortWords(st, names){
  return st.map((e, n) => `${n ? 'then ' : ''}${names[e.k]} ${ARROW(e.d)}`).join(', ');
}

function rowHTML(i, kind, mx){
  const p = XP[i];
  const name = kind === 'event' ? XE[p[1]] : XD[p[0]];
  const w = Math.max(4, 100 * Math.log10(p[3] + 1) / mx);
  const rk = kind === 'event' ? rankD[i] : rankE[i];
  const of = kind === 'event' ? 'for this drug' : 'for this effect';
  const to = kind === 'event' ? `data-event="${p[1]}"` : `data-drug="${p[0]}"`;
  return `<div class="r click ${p[5] ? 'yes' : ''}" ${to}>
    <div class="nm">${esc(name)}</div>
    <div class="tk"><i style="width:${w}%"></i></div>
    <div class="rt">${p[2]} reports</div>
    <div class="st">${p[5] ? 'label changed' : '&mdash;'}</div>
    <div class="rk">#${rk} ${of}</div></div>`;
}

function renderSide(){
  const names = mode === 'drug' ? XD : XE;
  const low = mode === 'drug' ? XDL : XEL;
  const idx = mode === 'drug' ? byDrug : byEvent;
  const cf = mode === 'drug' ? confDrug : confEvent;
  const sel = mode === 'drug' ? selD : selE;
  const q = $('q').value.trim().toLowerCase();
  const hits = [];
  for (let i = 0; i < names.length; i++){
    if (filt === 'conf' && !cf[i]) continue;
    if (q && !low[i].includes(q)) continue;
    hits.push(i);
  }
  hits.sort((a, b) => (cf[b] - cf[a]) || (idx[b].length - idx[a].length)
                      || (names[a] < names[b] ? -1 : 1));
  const word = mode === 'drug' ? 'drugs' : 'effects';
  const conf = filt === 'conf';
  const pool = conf ? (mode === 'drug' ? nConfDrug : nConfEvent) : names.length;
  $('count').textContent = (hits.length === pool ? n0(pool) : `${n0(hits.length)} of ${n0(pool)}`)
    + ` ${word}` + (conf ? ' with a label change' : '');
  $('druglist').innerHTML = hits.slice(0, 400).map(i => {
    const n = conf ? cf[i] : idx[i].length;
    return `<div class="dl ${i === sel ? 'on' : ''}" ${mode === 'drug'
      ? `data-drug="${i}"` : `data-event="${i}"`}>
      <div class="dn">${esc(names[i])}</div>
      <div class="dc">${n0(n)} ${conf ? 'label changes' : 'flagged'}</div>
      ${cf[i] && !conf ? `<span class="badge">${cf[i]}</span>` : ''}</div>`;
  }).join('') || '<div class="empty">nothing matches</div>';
  if (hits.length > 400)
    $('druglist').innerHTML += `<div class="empty">400 shown. Keep typing to narrow it.</div>`;
}

function renderDetail(){
  const isDrug = mode === 'drug';
  const names = isDrug ? XD : XE;
  const sel = isDrug ? selD : selE;
  let ix = (isDrug ? byDrug : byEvent)[sel];
  const tot = ix.length, cf = (isDrug ? confDrug : confEvent)[sel];
  if (filt === 'conf') ix = ix.filter(i => XP[i][5]);
  ix = order(ix, bsort);
  $('dname').textContent = names[sel];
  $('dmeta').innerHTML = isDrug
    ? `${n0(tot)} effects flagged &middot; ${cf} later reached the label`
    : `flagged for ${n0(tot)} drugs &middot; ${cf} later reached a label`;
  const kind = isDrug ? 'event' : 'drug';
  const head = `<div class="r hd">`
    + th(bsort, kind, isDrug ? 'Event' : 'Drug', 'nm')
    + th(bsort, 'signal', 'Signal', 'tk')
    + th(bsort, 'reports', 'Reports', 'rt')
    + th(bsort, 'outcome', 'Outcome', 'st')
    + th(bsort, 'rank', 'Rank', 'rk') + `</div>`;
  if (!ix.length){
    $('list').innerHTML = head + '<div class="empty">no label changes here</div>'; return; }
  const page = ix.slice(0, shown);
  const mx = Math.max(...page.map(i => Math.log10(XP[i][3] + 1)));
  let html = head + page.map(i => rowHTML(i, kind, mx)).join('');
  if (ix.length > page.length) html += moreBar(page.length, ix.length);
  $('list').innerHTML = html;
}

// Steps, not a running "show more". At 20 rows the question is how much further you
// want to go, and one click answers it. Sizes already passed are left out.
function moreBar(n, tot){
  const btns = STEPS.filter(s => s > n && s < tot)
      .map(s => `<button data-show="${s}">Show ${n0(s)}</button>`).join('')
    + `<button data-show="all">Show all ${n0(tot)}</button>`;
  return `<div class="more">showing ${n0(n)} of ${n0(tot)}${btns}</div>`;
}

function pairIdx(){
  const q = $('pq').value.trim().toLowerCase();
  const src = filt === 'conf' ? confIdx : null;
  const n = src ? src.length : XP.length;
  const out = [];
  for (let k = 0; k < n; k++){
    const i = src ? src[k] : k;
    if (q){ const p = XP[i]; if (!XDL[p[0]].includes(q) && !XEL[p[1]].includes(q)) continue; }
    out.push(i);
  }
  return order(out, psort);
}

function renderPairs(){
  const ix = pairIdx();
  $('pmeta').innerHTML = `${n0(ix.length)} pairs &middot; `
    + `${n0(ix.reduce((a, i) => a + XP[i][5], 0))} reached a label`;
  const head = `<div class="r hd">`
    + th(psort, 'drug', 'Drug', 'dg') + `<div class="ar"></div>`
    + th(psort, 'event', 'Event', 'dg')
    + th(psort, 'reports', 'Reports', 'rt')
    + th(psort, 'quarter', 'Flagged', 'rt')
    + th(psort, 'rank', 'Rank', 'rk')
    + th(psort, 'outcome', 'Outcome', 'st') + `</div>`;
  if (!ix.length){
    $('plist').innerHTML = head + '<div class="empty">nothing matches</div>'; return; }
  const page = ix.slice(0, pshown);
  let html = head + page.map(i => {
    const p = XP[i];
    return `<div class="r ${p[5] ? 'yes' : ''}">
      <div class="dg lk" data-drug="${p[0]}">${esc(XD[p[0]])}</div>
      <div class="ar">&rarr;</div>
      <div class="dg lk" data-event="${p[1]}">${esc(XE[p[1]])}</div>
      <div class="rt">${p[2]} reports</div>
      <div class="rt">${XQ[p[4]]}</div>
      <div class="rk">#${n0(i + 1)} by signal</div>
      <div class="st">${p[5] ? 'label changed' : '&mdash;'}</div></div>`;
  }).join('');
  if (ix.length > page.length)
    html += `<div class="more">showing ${n0(page.length)} of ${n0(ix.length)}
      <button data-page="pairs">Show ${n0(Math.min(PAGE, ix.length - page.length))} more</button></div>`;
  $('plist').innerHTML = html;
}

function render(){
  const pair = mode === 'pair';
  $('pane_browse').style.display = pair ? 'none' : '';
  $('pane_pairs').style.display = pair ? '' : 'none';
  document.querySelectorAll('#xtabs .tab').forEach(b =>
    b.classList.toggle('on', b.dataset.mode === mode));
  document.querySelectorAll('[data-filt]').forEach(b =>
    b.classList.toggle('on', b.dataset.filt === filt));
  if (pair){
    readout('psortby', psort, PAIRNAMES);
    renderPairs(); return;
  }
  $('q').placeholder = mode === 'drug' ? 'Search drugs\u2026' : 'Search effects\u2026';
  readout('bsortby', bsort, mode === 'drug' ? DRUGNAMES : EVENTNAMES);
  renderSide();
  renderDetail();
}

const BASE = {reports: 'Reports', signal: 'Signal', outcome: 'Outcome', rank: 'Rank',
              quarter: 'Flagged'};
const DRUGNAMES = Object.assign({event: 'Event'}, BASE);
const EVENTNAMES = Object.assign({drug: 'Drug'}, BASE);
const PAIRNAMES = Object.assign({drug: 'Drug', event: 'Event'}, BASE);

function readout(id, st, names){
  $(id).innerHTML = st.length
    ? `sorted by <b>${sortWords(st, names)}</b><button data-reset="1">reset</button>`
    : 'click a column heading to sort';
}

// The name column is 'Event' in drug mode and 'Drug' in effect mode, so a sort on
// it has to follow the move across - otherwise the heading you clicked is no longer
// the one the list is sorted by.
function setMode(m){
  if (m !== mode && m !== 'pair' && mode !== 'pair'){
    const want = m === 'drug' ? 'event' : 'drug';
    for (const e of bsort) if (e.k === 'event' || e.k === 'drug') e.k = want;
  }
  mode = m; shown = BPAGE; pshown = PAGE;
}
// following a row across to the other list drops the search box's text, because that
// text was typed against the list you are leaving; picking inside the list keeps it.
function goDrug(i){ if (mode !== 'drug') $('q').value = ''; selD = i; setMode('drug'); render(); }
function goEvent(i){ if (mode !== 'event') $('q').value = ''; selE = i; setMode('event'); render(); }

document.getElementById('explore').addEventListener('click', e => {
  const t = e.target;
  const tab = t.closest('[data-mode]');
  if (tab){ setMode(tab.dataset.mode); render(); return; }
  const f = t.closest('[data-filt]');
  if (f){ filt = f.dataset.filt; shown = BPAGE; pshown = PAGE; render(); return; }
  const rs = t.closest('[data-reset]');
  if (rs){
    const st = mode === 'pair' ? psort : bsort;
    st.length = 0; st.push({k: 'outcome', d: -1});
    shown = BPAGE; pshown = PAGE; render(); return;
  }
  const so = t.closest('[data-sk]');
  if (so){
    if (mode === 'pair'){ setSort(psort, so.dataset.sk); pshown = PAGE; }
    else { setSort(bsort, so.dataset.sk); shown = BPAGE; }
    render(); return;
  }
  const sh = t.closest('[data-show]');
  if (sh){ const v = sh.dataset.show; shown = v === 'all' ? 1e9 : +v; render(); return; }
  const pg = t.closest('[data-page]');
  if (pg){ pshown += PAGE; render(); return; }
  // no element carrying one of these ever contains an element carrying the other,
  // so at most one of the two lookups can hit.
  const ev = t.closest('[data-event]');
  if (ev){ goEvent(+ev.dataset.event); return; }
  const dg = t.closest('[data-drug]');
  if (dg){ goDrug(+dg.dataset.drug); return; }
});
$('q').addEventListener('input', () => { renderSide(); });
// A one-character query still leaves ~235,000 pairs, and with three sort keys
// stacked that is a real sort on every keystroke. Coalesce the bursts.
let pqt = 0;
$('pq').addEventListener('input', () => {
  clearTimeout(pqt);
  pqt = setTimeout(() => { pshown = PAGE; renderPairs(); }, 120);
});

// Open on a drug small enough to see whole: every flagged effect fits on one screen,
// and the ones that reached the label are plainly not the strongest.
selD = XD.findIndex((n, i) => byDrug[i].length <= 14 && confDrug[i] >= 4);
if (selD < 0) selD = 0;
selE = XE.indexOf('Hypersensitivity');
if (selE < 0) selE = 0;
render();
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

n_pairs, n_drugs, n_events = len(X["pairs"]), len(X["drugs"]), len(X["events"])
n_pos = sum(p[5] for p in X["pairs"])

# default slider position = the stop nearest 100
kdef = min(range(len(curve["curve"])), key=lambda i: abs(curve["curve"][i][0] - 100))

out = (HTML.replace("__CHART__", chart)
           .replace("__CURVE__", json.dumps(curve["curve"]))
           .replace("__EXPLORER__", json.dumps(X, separators=(",", ":")))
           .replace("__POS__", str(curve["pos"])).replace("__N__", str(curve["n"]))
           .replace("__KMAX__", str(len(curve["curve"]) - 1)).replace("__KDEF__", str(kdef))
           .replace("__NPAIRS__", f"{n_pairs:,}").replace("__NDRUGS__", f"{n_drugs:,}")
           .replace("__NEVENTS__", f"{n_events:,}").replace("__NPOS__", f"{n_pos:,}"))
(D / "signal_checker.html").write_text(out)
print(f"wrote app/design/signal_checker.html  ({len(out):,} bytes, "
      f"{n_drugs:,} drugs / {n_events:,} effects / {n_pairs:,} pairs / {n_pos:,} confirmed, "
      f"{len(curve['curve'])} slider stops)")

# A second copy with the JavaScript-driven parts already filled in. The Figma importer
# serializes the document, so anything a script writes at runtime would arrive empty.
by_drug, conf_drug = {}, {}
for p in X["pairs"]:                       # payload is already signal-strength ordered
    by_drug.setdefault(p[0], []).append(p)
    conf_drug[p[0]] = conf_drug.get(p[0], 0) + p[5]
first = next(i for i in by_drug if len(by_drug[i]) <= 14 and conf_drug.get(i, 0) >= 4)
rows = [(p, k + 1) for k, p in enumerate(by_drug[first])]
rows.sort(key=lambda t: (-t[0][5], t[1]))
tot, conf = len(by_drug[first]), conf_drug[first]
mxl = max(math.log10(p[3] + 1) for p, _ in rows)
listhtml = "".join(
    f'<div class="r click {"yes" if p[5] else ""}"><div class="nm">{X["events"][p[1]]}</div>'
    f'<div class="tk"><i style="width:{max(4, 100*math.log10(p[3]+1)/mxl):.0f}%"></i></div>'
    f'<div class="rt">{p[2]} reports</div>'
    f'<div class="st">{"label changed" if p[5] else "&mdash;"}</div>'
    f'<div class="rk">#{rk} for this drug</div></div>'
    for p, rk in rows)
side = sorted(by_drug, key=lambda i: (-conf_drug.get(i, 0), -len(by_drug[i])))[:12]
sidehtml = "".join(
    f'<div class="dl {"on" if i == first else ""}"><div class="dn">{X["drugs"][i]}</div>'
    f'<div class="dc">{len(by_drug[i]):,} flagged</div>'
    + (f'<span class="badge">{conf_drug[i]}</span>' if conf_drug.get(i) else "")
    + "</div>" for i in side)
static = (out.replace('<div class="list" id="list"></div>',
                      f'<div class="list" id="list">{listhtml}</div>')
             .replace('<div class="druglist" id="druglist"></div>',
                      f'<div class="druglist" id="druglist">{sidehtml}</div>')
             .replace('<div class="count" id="count"></div>',
                      f'<div class="count" id="count">{n_drugs:,} of {n_drugs:,} drugs</div>')
             .replace('<h3 id="dname">&mdash;</h3>', f'<h3 id="dname">{X["drugs"][first]}</h3>')
             .replace('<span class="m" id="dmeta"></span>',
                      f'<span class="m" id="dmeta">{tot} effects flagged &middot; {conf} later '
                      f'reached the label</span>'))
(D / "signal_checker_static.html").write_text(static)
print("wrote app/design/signal_checker_static.html (for the Figma importer)")

# ── watchlist preview rows, read from the exported CSV so they can't drift ──
wl = ROOT_REPO / "references/tables/watchlist_lockbox.csv"
import csv as _csv
with wl.open() as fh:
    rdr = _csv.DictReader(r for r in fh if not r.startswith("#"))
    rows = [r for r in rdr]
pick = rows[:4] + [None] + [rows[111]]            # the top 4, a gap, then rank 112
prev = []
for r in pick:
    if r is None:
        prev.append('<div class="r gap"><div class="nm">…</div>'
                    '<div class="ev">107 more, none of them confirmed</div>'
                    '<div class="rt"></div><div class="st"></div></div>')
        continue
    hit = r["label_changed_within_36m"] == "1"
    prev.append(f'<div class="r {"yes" if hit else ""}"><div class="nm">'
                f'{r["drug"].replace(chr(92), " / ").title()}</div>'
                f'<div class="ev">{r["adverse_event"].title()}</div>'
                f'<div class="rt">#{r["rank"]}</div>'
                f'<div class="st">{"label changed" if hit else "—"}</div></div>')
out = out.replace("__PREVIEW__", "\n    ".join(prev))
static = static.replace("__PREVIEW__", "\n    ".join(prev))
(D / "signal_checker.html").write_text(out)
(D / "signal_checker_static.html").write_text(static)

# serve the CSV next to the page
import shutil
shutil.copy(wl, D / "watchlist_lockbox.csv")

# docs/ is what GitHub Pages publishes, so it is written from the same build rather
# than copied by hand - otherwise the live site drifts from the one in the repo.
docs = ROOT_REPO / "docs"
docs.mkdir(exist_ok=True)
(docs / "index.html").write_text(out)
shutil.copy(wl, docs / "watchlist_lockbox.csv")
(docs / ".nojekyll").write_text("")        # stop Jekyll touching the files
print(f"preview rows inlined; watchlist copied into app/design/ and docs/")
print(f"docs/index.html written for GitHub Pages")
