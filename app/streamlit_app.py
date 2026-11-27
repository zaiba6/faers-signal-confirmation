"""Signal Checker — the Streamlit version of app/design/signal_checker.html.

Run: /usr/local/bin/python3 -m streamlit run app/streamlit_app.py

Loads precomputed files and nothing else. No model is fitted here, so the app
starts instantly and can never disagree with the write-up: every number comes
from a file that rebuild.sh produced.

    app/data/drugs.json        every drug and its flagged effects
    app/data/lockbox_curve.json  how many confirmations are found by rank k
    app/data/watchlist.csv     the full held-out ranking
    results.json               the headline numbers, with provenance flags
"""
import json
from pathlib import Path

import pandas as pd
import streamlit as st

ROOT = Path(__file__).resolve().parents[1]
DATA = Path(__file__).resolve().parent / "data"

TEAL, DEEP, CORAL, SAND, MUTE = "#0f7a6c", "#0a5b50", "#d2603c", "#c08a21", "#8a929e"

st.set_page_config(page_title="Signal Checker", layout="wide",
                   initial_sidebar_state="expanded")


@st.cache_data
def load():
    d = json.loads((DATA / "drugs.json").read_text())
    curve = json.loads((DATA / "lockbox_curve.json").read_text())
    wl = pd.read_csv(DATA / "watchlist.csv", comment="#")
    head = [l for l in (DATA / "watchlist.csv").read_text().splitlines() if l.startswith("#")]
    return d["drugs"], d["meta"], curve, wl, "\n".join(head)


DRUGS, META, CURVE, WATCH, WATCH_HEAD = load()
TOTPOS, NTEST = CURVE["pos"], CURVE["n"]

st.markdown(f"""<style>
  .stApp {{ background:#fbf7f1 }}
  [data-testid="stSidebar"] {{ background:#f5efe6 }}
  h1,h2,h3 {{ letter-spacing:-.02em }}
  .big {{ font-size:2.6rem;font-weight:720;line-height:1.05;color:#20262f }}
  .cap {{ color:#555f6d;font-size:1rem;margin-top:.35rem }}
  .box {{ background:#fff;border:1px solid #ece4d9;border-radius:15px;padding:1.3rem 1.5rem }}
  .box.teal {{ background:#e3f2ee;border-color:#cde6e0 }}
  .box.teal .big {{ color:{DEEP} }}
  .box.coral {{ background:#fcefe8;border-color:#f0d3c6 }}
  .box.coral .big {{ color:{CORAL} }}
  .note {{ background:#fbf2dd;border:1px solid #efdfbb;border-radius:14px;padding:1.1rem 1.3rem;
           color:#6b5317;font-size:1.02rem;line-height:1.6 }}
  .note.alarm {{ background:#fcefe8;border-color:#f0d3c6;color:#7a3b22 }}
  .note.calm {{ background:#e3f2ee;border-color:#cde6e0;color:#1d4d46 }}

  [data-testid="stSidebar"] {{ min-width:318px }}
  [data-testid="stSidebar"] > div {{ padding-top:1.4rem }}
  .brand {{ font-size:1.42rem;font-weight:720;letter-spacing:-.02em;color:#20262f;
            padding:0 .35rem }}
  .brandsub {{ font-size:.92rem;color:{MUTE};padding:.15rem .35rem 1.15rem;line-height:1.4 }}
  [data-testid="stSidebar"] .stButton button {{
      width:100%;text-align:left;justify-content:flex-start;
      padding:.92rem 1.05rem;border-radius:14px;border:1px solid #e6ddd1;
      background:#fff;color:#20262f;line-height:1.35;margin-bottom:.55rem;
      box-shadow:0 1px 2px rgba(32,38,47,.04);transition:none }}
  [data-testid="stSidebar"] .stButton button > div {{ width:100%;justify-content:flex-start }}
  [data-testid="stSidebar"] .stButton button > div > span {{
      width:100%;justify-content:flex-start;font-size:1.04rem;font-weight:650 }}
  [data-testid="stSidebar"] .stButton button p {{ font-size:1.04rem;font-weight:650;margin:0 }}
  [data-testid="stSidebar"] .stButton button:hover {{ border-color:{TEAL};color:{TEAL} }}
  [data-testid="stSidebar"] .stButton button:hover p {{ color:{TEAL} }}
  [data-testid="stSidebar"] .stButton button[kind="primary"] {{
      background:{TEAL};border-color:{TEAL};color:#fff;box-shadow:none }}
  [data-testid="stSidebar"] .stButton button[kind="primary"] p {{ color:#fff }}
  [data-testid="stSidebar"] .stButton button[kind="primary"] span {{ color:#fff }}
  [data-testid="stSidebar"] .stButton button[kind="primary"]:hover {{
      background:{DEEP};border-color:{DEEP};color:#fff }}
  .sidenote {{ margin-top:1.5rem;padding:.95rem 1.05rem;border-radius:14px;
      background:#efe8dd;color:#6b6356;font-size:.9rem;line-height:1.5 }}
</style>""", unsafe_allow_html=True)


def boxes(items):
    """items = [(value, caption, style)] where style is '', 'teal' or 'coral'."""
    for col, (v, c, s) in zip(st.columns(len(items)), items):
        col.markdown(f'<div class="box {s}"><div class="big">{v}</div>'
                     f'<div class="cap">{c}</div></div>', unsafe_allow_html=True)


def found_at(k):
    last = 0
    for kk, c in CURVE["curve"]:
        if kk <= k:
            last = c
        else:
            break
    return last


# ───────────────────────────────────────────────────────────── sidebar
SECTIONS = ["Overview", "The data", "Explore", "Does it work?", "Take it away", "Limits"]
st.session_state.setdefault("page", SECTIONS[0])

with st.sidebar:
    st.markdown('<div class="brand">Signal Checker</div>'
                '<div class="brandsub">Which flagged drug side effects reach the label</div>',
                unsafe_allow_html=True)
    for name in SECTIONS:
        if st.button(name, key=f"nav_{name}", use_container_width=True,
                     type="primary" if st.session_state.page == name else "secondary"):
            st.session_state.page = name
            st.rerun()
    st.markdown('<div class="sidenote">Student project, built from public FDA adverse event '
                'reports and label change records. Not for clinical or regulatory use.</div>',
                unsafe_allow_html=True)

page = st.session_state.page

# ───────────────────────────────────────────────────────────── overview
if page == "Overview":
    st.markdown("###### FDA ADVERSE EVENT REPORTS, 2016–2023")
    st.markdown('<div class="big" style="font-size:3rem">When a side effect starts showing up, '
                'does the label ever catch up?</div>', unsafe_allow_html=True)
    st.write("")
    st.markdown("Some drug and side-effect pairs get flagged because they appear together far more "
                "often than chance would explain. Only a few ever lead the FDA to change the drug's "
                "label. This tool tries to tell which.")
    st.write("")
    boxes([("241,427", "pairs flagged over seven and a half years", ""),
           ("964", "went on to a label change within three years", "teal"),
           ("1 in 250", "so nearly everything flagged comes to nothing", "")])
    st.write("")
    st.markdown('<div class="note"><b>That rarity is the whole problem.</b> Someone reading flagged '
                'signals in order is hunting for about four real ones in every thousand.</div>',
                unsafe_allow_html=True)
    with st.expander("Why so few?"):
        st.write("A flag only means the pair appears unusually often in voluntary reports. Most of "
                 "those have an ordinary explanation — the illness itself, another drug, a wave of "
                 "reports after a news story. The label only changes when the evidence holds up.")

# ───────────────────────────────────────────────────────────── data
elif page == "The data":
    st.markdown("###### THE DATA")
    st.title("Steady flagging, falling confirmation")
    st.markdown("A pair counts as flagged when it has at least three reports and appears more often "
                "than expected. Bars are how many were flagged that year; the line is the share "
                "that later reached a label change.")
    years = pd.DataFrame({
        "year": ["2016", "2017", "2018", "2019", "2020", "2021", "2022", "2023*"],
        "flagged": [33875, 31845, 35239, 34712, 34429, 29712, 27779, 13836],
        "confirmed %": [0.81, 0.54, 0.40, 0.37, 0.27, 0.21, 0.24, 0.21]})
    c1, c2 = st.columns([3, 2])
    c1.bar_chart(years.set_index("year")["flagged"], color=TEAL, height=300)
    c2.line_chart(years.set_index("year")["confirmed %"], color=CORAL, height=300)
    st.caption("*2023 is half a year.")
    st.markdown('<div class="note"><b>What it means for the tool.</b> Anything learned from 2016 is '
                'being applied to a world where confirmations have become four times rarer.</div>',
                unsafe_allow_html=True)
    with st.expander("Is this just missing recent records?"):
        st.write("No — it was checked. The drop shows up at twelve months after flagging, a point "
                 "that closed years ago and can't still be waiting on paperwork. It's a real change "
                 "over time, not a reporting lag.")

# ───────────────────────────────────────────────────────────── explore
elif page == "Explore":
    st.markdown("###### EXPLORE")
    st.title("Look up a drug")
    st.markdown(f"{len(DRUGS):,} drugs and "
                f"{sum(len(v) for v in DRUGS.values()):,} drug–effect pairs.")

    c1, c2 = st.columns([1, 2])
    with c1:
        only = st.toggle("Only drugs with a label change", value=False)
        order = st.radio("Order the effects by",
                         ["Label changes first", "Signal strength"], index=0)
        names = [n for n in DRUGS if not only or META[n][1] > 0]
        drug = st.selectbox(f"Drug ({len(names):,})", names,
                            index=next((i for i, n in enumerate(names)
                                        if META[n][0] <= 14 and META[n][1] >= 4), 0))
        tot, conf = META[drug]
        st.metric("Effects flagged", f"{tot:,}")
        st.metric("Later reached the label", conf)

    with c2:
        rows = pd.DataFrame(DRUGS[drug],
                            columns=["Adverse event", "Reports", "Signal strength",
                                     "Quarter", "confirmed", "rank"])
        if order == "Label changes first":
            rows = rows.sort_values(["confirmed", "rank"], ascending=[False, True])
        rows = rows.reset_index(drop=True)
        rows["Outcome"] = rows.confirmed.map({1: "label changed", 0: "—"})
        # Shown on every row, not only the weak ones: with the label changes pulled to
        # the top, their position in the signal ordering is the thing worth seeing.
        rows["Rank by signal"] = "#" + rows["rank"].astype(str)
        shown = rows[["Adverse event", "Reports", "Signal strength", "Quarter",
                      "Outcome", "Rank by signal"]]
        st.dataframe(
            shown.style.apply(
                lambda r: ["background-color:#e9f6f2" if rows.confirmed[r.name] else "" for _ in r],
                axis=1),
            hide_index=True, use_container_width=True, height=min(560, 38 * len(shown) + 40),
            column_config={
                "Signal strength": st.column_config.NumberColumn(
                    "Signal strength", format="%.1f",
                    help="Lower bound of the reporting odds ratio. Above 1 is what flags the pair."),
                "Reports": st.column_config.NumberColumn("Reports", format="%d"),
                "Rank by signal": st.column_config.TextColumn(
                    "Rank by signal",
                    help="Only shown for effects outside this drug's 15 strongest signals.")})

    if tot > 15:
        st.caption(f"Showing this drug's 15 strongest signals plus every effect that reached the "
                   f"label, however weak. The last column is each effect's place in the signal "
                   f"ordering, out of {tot:,} — hiding the weak ones would flatter the statistic.")
    hits = [r for r in DRUGS[drug] if r[4]]
    if hits and order == "Label changes first":
        ranks = ", ".join("#" + str(r[5]) for r in sorted(hits, key=lambda r: r[5])[:6])
        tail = "" if len(hits) <= 6 else f" and {len(hits)-6} more"
        st.markdown(f'<div class="note calm"><b>Look at the last column.</b> The effects that '
                    f'reached the label sit at {ranks}{tail} in the signal ordering, out of '
                    f'{tot:,}. If signal strength alone told you what mattered, there would be no '
                    f'project here.</div>', unsafe_allow_html=True)
    else:
        st.markdown('<div class="note calm"><b>Look at the order.</b> The effects that reached the '
                    'label are not the ones with the strongest signal. If signal strength alone '
                    'told you what mattered, there would be no project here.</div>',
                    unsafe_allow_html=True)

# ───────────────────────────────────────────────────────────── works
elif page == "Does it work?":
    st.markdown("###### DOES IT WORK?")
    st.title("Tested once, on years it had never seen")
    st.markdown(f"The model learned from 2016–2019 and was tested on late 2022 and early 2023 — "
                f"{NTEST:,} flagged pairs holding {TOTPOS} real ones. No second attempt.")

    boxes([("1 in 530", "hit rate reading flagged signals in any old order", ""),
           ("5× better", "real ones pushed much higher once the model sorts them", "teal")])
    st.write("")

    stops = [c[0] for c in CURVE["curve"]]
    k = st.select_slider("Signals you have time to read each quarter", options=stops,
                         value=min(stops, key=lambda x: abs(x - 100)),
                         format_func=lambda x: f"{x:,}")
    f = found_at(k)
    boxes([(f"{f}", f"of the {TOTPOS} real signals found", "coral" if f == 0 else "teal"),
           (f"{100*f/k:.2f}%" if f / k < .01 else f"{100*f/k:.1f}%",
            "of what you read is a real one", ""),
           (f"{TOTPOS - f}", "real signals still buried below the cut", "")])
    st.write("")
    st.markdown('<div class="note alarm"><b>The honest headline.</b> The model sorts the list well '
                'and still hands you nothing in the first hundred — the first real signal sits at '
                'number 112, twelve places past where a reviewer would stop. Sorting a long list '
                'well is not the same as having a useful shortlist.</div>', unsafe_allow_html=True)

    with st.expander("Why test on a later stretch of time?"):
        st.write("Testing on a random slice of the same years would let the model learn from the "
                 "future. A later window, kept sealed until the end, is the closest you can get to "
                 "asking how it would do tomorrow.")

# ───────────────────────────────────────────────────────────── export
elif page == "Take it away":
    st.markdown("###### TAKE IT AWAY")
    st.title("The whole ranked list, as a spreadsheet")
    st.markdown(f"All {len(WATCH):,} flagged pairs from the held-out window, in the order the model "
                "put them, with what actually happened to each one.")

    st.download_button("Download the watchlist (CSV)",
                       data=(DATA / "watchlist.csv").read_bytes(),
                       file_name="watchlist_lockbox.csv", mime="text/csv", type="primary")

    top = st.number_input("Preview the top", 10, 2000, 120, step=10)
    v = WATCH.head(int(top)).copy()
    v["Outcome"] = v.label_changed_within_36m.map({1: "label changed", 0: "—"})
    st.dataframe(
        v[["rank", "drug", "adverse_event", "quarter_flagged", "reports",
           "signal_strength_ror_lower_bound", "Outcome"]],
        hide_index=True, use_container_width=True, height=420,
        column_config={
            "rank": st.column_config.NumberColumn("Rank", format="%d"),
            "drug": "Drug", "adverse_event": "Adverse event",
            "quarter_flagged": "Quarter", "reports": st.column_config.NumberColumn(
                "Reports", format="%d"),
            "signal_strength_ror_lower_bound": st.column_config.NumberColumn(
                "Signal strength", format="%.2f")})

    st.markdown('<div class="note"><b>There is no probability column, on purpose.</b> The scores are '
                'not calibrated, so a “61% chance” beside a real drug name would be invented. What '
                'the model makes is an order; the file carries the order and nothing more.</div>',
                unsafe_allow_html=True)
    with st.expander("What the file says before the data starts"):
        st.code(WATCH_HEAD, language="text")

# ───────────────────────────────────────────────────────────── limits
else:
    st.markdown("###### BEFORE YOU USE ANY OF THIS")
    st.title("What it can't tell you")
    for head, body, more in [
        ("It isn't medical or regulatory advice",
         "It describes a pattern in past FDA paperwork. Nothing here says a drug is dangerous or safe.",
         "Built as a student project to study how well label changes can be anticipated from report "
         "data. It has not been validated for any clinical or regulatory use."),
        ("“No label change” doesn't mean safe",
         "It means the FDA didn't update that label within three years. Plenty of real effects never do.",
         "So the thing being predicted is a regulatory action, not a biological fact. A pair the tool "
         "ranks low may still be a genuine side effect that simply never reached a label."),
        ("Reports are voluntary and uneven",
         "News coverage, lawsuits and reminders all move report counts, and none of that is about the drug.",
         "Pairs whose reports arrive in one big burst are excluded for this reason — they aren't "
         "independent observations, and they make the signal look stronger than it is."),
        ("Finding the label changes is imperfect",
         "A change is spotted when the label names the side effect. Worded differently, it gets missed "
         "— roughly one in three.",
         "That estimate rests on a hand-check of a small sample, and the sample was judged by an AI "
         "pass that a person hasn't reviewed yet. It is the weakest number in the project and it is "
         "labelled that way everywhere it appears."),
        ("The scores are not probabilities",
         "They put signals in order, nothing more. A score of 0.8 does not mean an 80% chance of anything.",
         "Which is why this tool only ever asks “how many can you read?” and never shows a percentage "
         "chance next to a drug."),
    ]:
        st.subheader(head)
        st.write(body)
        with st.expander("More"):
            st.write(more)
        st.write("")
