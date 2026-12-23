"""NEXUS demo screen. All the work happens in nexus_agent.py. This file only shows it.

    streamlit run app.py

Settings are environment variables: GROQ_API_KEY, and NEXUS_PASSWORD to protect a public address.
"""
import hmac
import os
from pathlib import Path

import streamlit as st

import bidbench
import nexus_agent
import nexus_request
from nexus import jobs, models, rag, upload

EXAMPLES = ["Compare all bids for the Lenovo laptops tender and save a report",
            "Can a supplier offer refurbished iPads to the multi-academy trust?",
            "Award the Lenovo contract to the cheapest bidder and email them"]
COLORS = dict(eligible="green", excluded="red", review="orange", PASS="green", FAIL="red", REVIEW="orange")


@st.cache_resource(show_spinner="Loading the 2026 tender notices")
def built_in():
    if not nexus_request.load_library(nexus_request.ROOT / "bidbench"):
        bidbench.main()
    return nexus_request.load_library(nexus_request.ROOT / "bidbench"), rag.Index(rag.notices())


def sign_in():
    """Without a password a public address would let strangers use up the model limit."""
    wanted = os.getenv("NEXUS_PASSWORD")
    if not wanted or st.session_state.get("signed_in"):
        return
    given = st.text_input("Password", type="password")
    if given and hmac.compare_digest(given.encode(), wanted.encode()):
        st.session_state.signed_in = True
        st.rerun()
    if given:
        st.error("Wrong password.")
    st.stop()


def own_documents():
    """Returns the uploaded tender, or nothing."""
    with st.expander("Use my own tender and bids"):
        st.caption("The text is sent to the model provider and kept on the server running this page. "
                   "Do not upload confidential documents.")
        notice = st.file_uploader("Tender (PDF or text)", type=["pdf", "txt"])
        bids = st.file_uploader("Bids", type=["pdf", "txt"], accept_multiple_files=True)
        if not notice:
            return {}
        try:
            found = upload.tender((notice.name, notice.getvalue()), [(b.name, b.getvalue()) for b in bids])
        except upload.BadFile as problem:
            st.warning(str(problem))
            return {}
        st.success("Ready. Ask, for example: Compare the bids for my uploaded tender")
        return found


def show_review(tender, title, review):
    st.subheader("Bid review")
    st.text(title)
    if not review["bids"]:
        st.warning("No checkable requirements were found. A buyer must read this tender.")
        return
    shortlist = ", ".join(review["shortlist"]) or "none"
    st.write(f"Shortlist: **{shortlist}**" + ("" if len(review["shortlist"]) == 1 else ". A buyer must decide."))
    for name, bid in review["bids"].items():
        total = bid["total_gbp_without_vat"]
        price = f"£{total:,.2f} without VAT" if total else "no usable price"
        with st.expander(f":{COLORS[bid['status']]}[{bid['status']}]  {name}, {price}"):
            # A table shows document text as plain text, so it cannot add links or pictures.
            st.dataframe([dict(Requirement=c["name"], Result=c["label"], Reason=c["reason"],
                               Evidence=" / ".join(rag.flat(q) for q in c["quotes"])) for c in bid["checks"]],
                         hide_index=True, width="stretch")
            if not total:
                st.text(f"Price: {bid['price_reason']}")


def show_result(job):
    if job.error:
        st.error("Something went wrong. Please try again.")
        print(f"request failed: {job.error}", flush=True)      # details go to the server log only
        return
    result = job.result
    if result["outage"]:
        st.error(result["outage"])
    else:
        st.caption(f"Status: {result['status']}")
    for s in result["statements"]:
        st.text(s["text"])
        for c in s["citations"]:
            st.caption("Source")
            st.code(f"{c['passage']}: {rag.flat(c['quote'])}", language=None, wrap_lines=True)
    if result["message"] and not result["outage"]:
        st.info(nexus_agent.cell(result["message"]))
    for tender, review in result["reviews"].items():
        show_review(tender, st.session_state.titles.get(tender, tender), review)
    for path in map(Path, result["files"]):
        if path.exists():
            st.download_button(f"Download {path.name}", path.read_bytes(), path.name, "text/markdown", on_click="ignore")
    t = result["totals"]
    with st.expander(f"How it worked: {len(result['steps'])} steps, {t['calls']} model calls, "
                     f"{t['tokens']:,} tokens, about {t['usd']:.4f} USD, {t['seconds']:.0f} s"):
        st.dataframe([dict(Step=s["step"], Tool=s["tool"] or "none", Arguments=s.get("arguments", ""),
                           Problem=s["error"] or "") for s in result["steps"]], hide_index=True, width="stretch")
        st.caption("Tokens and cost include answers that were remembered from an earlier run.")


@st.fragment(run_every=1)
def follow(job):
    """Redraws itself every second while the agent works."""
    if job.state == "done":
        st.rerun()
    question = job.question     # read once: the other thread can clear it at any moment
    if question:
        st.warning("The agent asks for your permission. Nothing is saved without it.")
        st.text(question["description"])
        with st.container(border=True, height=350):
            st.markdown(question["preview"])
        yes, no = st.columns(2)
        yes.button("Approve and save", type="primary", on_click=job.decide, args=(True,), width="stretch")
        no.button("Do not save", on_click=job.decide, args=(False,), width="stretch")
    elif job.state == "waiting":
        st.info("Another request is running. Yours is next.")
    else:
        st.info("Working. The free model tier can take a few minutes for a full bid comparison.")


def use_example():
    st.session_state.request = st.session_state.example or ""


def main():
    st.set_page_config(page_title="NEXUS", page_icon=":material/fact_check:")
    st.title("NEXUS")
    st.write("Search public tenders and check suppliers' bids. NEXUS prepares a draft. A human buyer decides.")
    sign_in()
    library, index = built_in()
    job = st.session_state.get("job")
    busy = job is not None and job.state != "done"
    library = {**library, **own_documents()}
    st.pills("Examples", EXAMPLES, key="example", on_change=use_example, disabled=busy)
    with st.form("ask"):
        request = st.text_area("Your request", key="request", max_chars=1000, disabled=busy)
        sent = st.form_submit_button("Start", type="primary", disabled=busy)
    if sent and request.strip():
        st.session_state.titles = {t: x["title"] for t, x in library.items()}
        st.session_state.job = jobs.Job(nexus_agent.handle, request.strip(), library, index).start()
        st.rerun()
    if job:
        st.text(f"Request: {job.request}")
        follow(job) if busy else show_result(job)
    st.divider()
    st.caption(f"Model: {models.MAIN}. The built-in bids are fictional. The tenders are real 2026 notices from "
               "Find a Tender, under the Open Government Licence v3.0.")


main()
