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
ROOT_REPO = D.parents[1]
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
  .dhead .sortby{margin-left:auto;display:flex;gap:7px}
  .list{background:var(--card);border:1px solid var(--line);border-radius:15px;
        overflow:hidden;box-shadow:var(--shadow)}
  .r{display:flex;align-items:center;gap:16px;padding:13px 22px;border-top:1px solid var(--line2)}
  .r:first-child{border-top:none}
  .r .nm{width:230px;font-weight:620;font-size:16px}
  .r .tk{flex:1;height:14px;background:var(--line2);border-radius:7px;overflow:hidden}
  .r .tk i{display:block;height:14px;border-radius:7px;background:#c9d2d9}
  .r .rt{width:88px;text-align:right;font-size:14.5px;color:var(--mute)}
  .r .st{width:136px;text-align:right;font-size:14.5px;color:var(--mute)}
  .r .rk{width:96px;text-align:right;font-size:13px;color:var(--mute)}
  .r.yes{background:#f4fbf9}
  .r.yes .tk i{background:var(--teal)}
  .r.yes .st{color:var(--tealdeep);font-weight:650}
  .dl-btn{display:inline-block;margin-top:26px;background:var(--teal);color:#fff;text-decoration:none;
      font-size:16.5px;font-weight:650;padding:15px 28px;border-radius:12px;box-shadow:var(--shadow)}
  .dl-btn:hover{background:var(--tealdeep)}
  .r.hd{background:var(--paper);font-size:13.5px;font-weight:700;letter-spacing:.05em;
      text-transform:uppercase;color:var(--mute)}
  .r .ev{flex:1;font-size:16px}
  .r.gap{color:var(--mute);font-style:italic}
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
  <p class="sub">1,755 drugs and 22,733 drug–effect pairs. Pick one to see its flagged effects,
    strongest signal first. Green means the FDA did later write it into the
    label.<button class="i" onclick="pop('p4')">i</button></p>
  <div class="pop" id="p4"><b>Which effects are shown?</b> Some drugs are flagged for hundreds. The list shows
    each drug's fifteen strongest signals — where a reviewer would start — <b>plus every effect that did
    reach the label</b>, however weak its signal was. Those carry their true rank on the right, and they
    are often a long way down. Hiding them would have flattered the signal statistic.</div>

  <div class="explorer">
    <aside class="side">
      <div class="search"><span class="mg">&#9906;</span>
        <input id="q" placeholder="Search 1,755 drugs…" oninput="renderList()"></div>
      <div class="filters">
        <button class="ft on" id="f_all" onclick="setF('all')">All drugs</button>
        <button class="ft" id="f_conf" onclick="setF('conf')">Only with a label change</button>
      </div>
      <div class="druglist" id="druglist"></div>
      <div class="count" id="count"></div>
    </aside>

    <div>
      <div class="dhead"><h3 id="dname">—</h3><span class="m" id="dmeta"></span>
        <span class="sortby">
          <button class="ft on" id="s_conf" onclick="setSort('conf')">Label changes first</button>
          <button class="ft" id="s_sig" onclick="setSort('sig')">Signal strength</button>
        </span></div>
      <div class="list" id="list"></div>
    </div>
  </div>

  <div class="legend">
    <span><span class="key" style="background:var(--teal)"></span>label later changed</span>
    <span><span class="key" style="background:#c9d2d9"></span>no label change in three years</span>
    <span style="margin-left:auto;color:var(--mute)">bar length = strength of the signal</span>
  </div>

  <div class="banner" style="background:var(--tealsoft);border-color:#cde6e0;color:#1d4d46">
    <b>Look at the last column.</b> With the label changes pulled to the top, their place in the
    signal ordering is the thing worth seeing — often a long way down. If signal strength alone told
    you what mattered, there would be no project here.</div>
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
    <b>The honest headline.</b> The first real signal sits at number 112, so a reviewer who stopped at a
    hundred would have found nothing. That is not the verdict it looks like: with 52 confirmations among
    27,690 pairs, a model ranking exactly this well returns an empty first hundred about four times in ten.
    The window is too thin to judge a shortlist of that size. What it can show: by 250 the list holds 4
    confirmations, eight times what picking at random gives, and by 1,000 it holds 13 — a quarter of every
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
    The scores are not calibrated, so a “61% chance” beside a real drug name would be invented.
    What the model makes is an order; the file carries the order and nothing more. The first rows of
    the file say so, and say that the top 100 contained none of the 52 — and that at this base rate an
    empty hundred is roughly what chance alone would hand you.</div>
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
      <div class="pop" id="l4">Two numbers, and only one of them is solid. When the matcher does fire it is
        usually right: all 52 confirmations in the held-out window were checked by hand, one at a time, and
        48 hold up — about 92%. What it MISSES is the weak number, roughly one in three, and that rests on a
        small sample first judged by an AI pass. Twenty of those rows have since been re-read by hand, blind,
        and the two that drive the figure both held. That is reassuring, not conclusive: seventy rows are
        still AI-only and the whole estimate turns on two confirmed misses. It is labelled that way
        everywhere it appears.</div></div>

    <div class="li"><h3>Some “new” effects were already on the label<button class="i" onclick="pop('l6')">i</button></h3>
      <p>The check for what a label already said reads one product per ingredient — and on 19 of the 52 that
        was a different product, sometimes a different route entirely.</p>
      <div class="pop" id="l6">An eye drop was checked against an oral tablet's label, an IV sedative against
        a sublingual film's. So a pair whose effect was already documented can still enter the list and be
        counted as newly confirmed. Of the 52, 10 turned out to be already labelled before the flag — and
        that is a floor, not a count, because nothing in the data marks the rest.</div></div>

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
const CURVE = __CURVE__, DATA = __DRUGS__, TOTPOS = __POS__, N = __N__;
const DRUGS = DATA.drugs, META = DATA.meta;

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

let filt = 'all', sort = 'conf', sel = null;

function setSort(v){
  sort = v;
  document.getElementById('s_conf').classList.toggle('on', v === 'conf');
  document.getElementById('s_sig').classList.toggle('on', v === 'sig');
  if (sel) draw(sel);
}
const NAMES = Object.keys(DRUGS);

function setF(f){
  filt = f;
  document.getElementById('f_all').classList.toggle('on', f === 'all');
  document.getElementById('f_conf').classList.toggle('on', f === 'conf');
  renderList();
}

function renderList(){
  const q = document.getElementById('q').value.trim().toLowerCase();
  const hits = NAMES.filter(n =>
    (filt === 'all' || META[n][1] > 0) && (!q || n.toLowerCase().includes(q)));
  document.getElementById('count').textContent =
    hits.length.toLocaleString() + ' of ' + NAMES.length.toLocaleString() + ' drugs';
  document.getElementById('druglist').innerHTML = hits.slice(0, 400).map(n => {
    const [tot, conf] = META[n];
    return `<div class="dl ${n === sel ? 'on' : ''}" onclick="draw(${JSON.stringify(n)})">
      <div class="dn">${n}</div>
      <div class="dc">${tot} flagged</div>
      ${conf ? `<span class="badge">${conf}</span>` : ''}</div>`;
  }).join('') || '<div class="count">nothing matches</div>';
}

function draw(name){
  sel = name;
  let rows = DRUGS[name].slice();
  if (sort === 'conf') rows.sort((a, b) => (b[4] - a[4]) || (a[5] - b[5]));
  const max = Math.max(...rows.map(r => Math.log10(r[2]+1)));
  const [tot, conf] = META[name];
  document.getElementById('dname').textContent = name;
  document.getElementById('dmeta').textContent =
    `${tot} effects flagged · ${conf} later reached the label` +
    (tot > rows.length ? ` · showing ${rows.length}: the 15 strongest plus every label change`
                       : '');
  document.getElementById('list').innerHTML = rows.map(r => {
    const w = Math.max(4, 100*Math.log10(r[2]+1)/max);
    return `<div class="r ${r[4] ? 'yes' : ''}">
      <div class="nm">${r[0]}</div>
      <div class="tk"><i style="width:${w}%"></i></div>
      <div class="rt">${r[1]} reports</div>
      <div class="st">${r[4] ? 'label changed' : '—'}</div>
      <div class="rk">#${r[5]} by signal</div></div>`;
  }).join('');
  renderList();
}

setF('all');
// Open on a drug small enough to see whole: every flagged effect fits on one screen,
// and the ones that reached the label are plainly not the strongest.
draw(NAMES.find(n => META[n][0] <= 14 && META[n][1] >= 4) || NAMES[0]);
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

pairs_shown = sum(len(v) for v in drugs["drugs"].values())

# default slider position = the stop nearest 100
kdef = min(range(len(curve["curve"])), key=lambda i: abs(curve["curve"][i][0] - 100))

out = (HTML.replace("__CHART__", chart)
           .replace("__CURVE__", json.dumps(curve["curve"]))
           .replace("__DRUGS__", json.dumps(drugs))
           .replace("__POS__", str(curve["pos"])).replace("__N__", str(curve["n"]))
           .replace("__KMAX__", str(len(curve["curve"]) - 1)).replace("__KDEF__", str(kdef)))
(D / "signal_checker.html").write_text(out)
print(f"wrote app/design/signal_checker.html  ({len(out):,} bytes, "
      f"{len(drugs['drugs']):,} drugs / {pairs_shown:,} pairs, "
      f"{len(curve['curve'])} slider stops)")

# A second copy with the JavaScript-driven parts already filled in. The Figma importer
# serializes the document, so anything a script writes at runtime would arrive empty.
first = next((n for n, m in drugs["meta"].items() if m[0] <= 14 and m[1] >= 4),
             list(drugs["drugs"])[0])
rows = sorted(drugs["drugs"][first], key=lambda r: (-r[4], r[5]))
tot, conf = drugs["meta"][first]
mxl = max(math.log10(r[2] + 1) for r in rows)
listhtml = "".join(
    f'<div class="r {"yes" if r[4] else ""}"><div class="nm">{r[0]}</div>'
    f'<div class="tk"><i style="width:{max(4, 100*math.log10(r[2]+1)/mxl):.0f}%"></i></div>'
    f'<div class="rt">{r[1]} reports</div>'
    f'<div class="st">{"label changed" if r[4] else "—"}</div>'
    f'<div class="rk">#{r[5]} by signal</div></div>'
    for r in rows)
sidehtml = "".join(
    f'<div class="dl {"on" if n == first else ""}"><div class="dn">{n}</div>'
    f'<div class="dc">{drugs["meta"][n][0]} flagged</div>'
    + (f'<span class="badge">{drugs["meta"][n][1]}</span>' if drugs["meta"][n][1] else "")
    + "</div>" for n in list(drugs["drugs"])[:12])
static = (out.replace('<div class="list" id="list"></div>',
                      f'<div class="list" id="list">{listhtml}</div>')
             .replace('<div class="druglist" id="druglist"></div>',
                      f'<div class="druglist" id="druglist">{sidehtml}</div>')
             .replace('<div class="count" id="count"></div>',
                      f'<div class="count" id="count">{len(drugs["drugs"]):,} drugs</div>')
             .replace('<h3 id="dname">—</h3>', f'<h3 id="dname">{first}</h3>')
             .replace('<span class="m" id="dmeta"></span>',
                      f'<span class="m" id="dmeta">{tot} effects flagged · {conf} later reached '
                      f'the label</span>'))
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
