import os
import requests
import streamlit as st

API_URL=os.getenv("STUDY_API_URL","http://127.0.0.1:8000").rstrip("/")
st.set_page_config(page_title="StudyForge",page_icon="📚",layout="wide")
st.markdown("""<style>
.stApp{background:linear-gradient(145deg,#f7f9ff 0%,#fff 54%,#f0f7f4 100%)}
[data-testid="stSidebar"]{background:#17243a;color:#fff}
[data-testid="stSidebar"] *{color:#f5f7fb}
.hero{padding:1.7rem 2rem;border-radius:20px;background:linear-gradient(120deg,#17243a,#315d72);color:#fff;margin-bottom:1rem}
.hero h1{color:#fff;margin:0}.hero p{color:#e4eef3;margin:.4rem 0 0}
</style>""",unsafe_allow_html=True)

def api(method,path,**kwargs):
    try:
        response=requests.request(method,API_URL+path,timeout=120,**kwargs)
        if not response.ok:st.error(f"API error ({response.status_code}): {response.text}");return None
        return response.json() if response.content else {}
    except requests.RequestException as exc:st.error(f"Could not reach backend at {API_URL}: {exc}");return None

def cite(citations):return " · ".join(f"{c.get('document')} p. {c.get('page')}" for c in citations or [])

@st.fragment(run_every=5)
def refresh_job_progress(job_id):
    current=api("GET",f"/api/jobs/{job_id}")
    if not current:return
    if current["status"] in ("queued","running"):
        st.info("Generation is still running. This status refreshes automatically.")
        return
    if current["status"]=="failed":
        st.error(current.get("error") or "Generation failed. See the job details below.")
    if st.session_state.get("last_refreshed_job")!=job_id:
        st.session_state["last_refreshed_job"]=job_id
        st.rerun(scope="app")

st.sidebar.title("📚 StudyForge")
page=st.sidebar.radio("Workspace",["Dashboard","Documents","Study & Quiz","Teacher Review","Workflow Status"])
health=api("GET","/health")
if health:
    st.sidebar.caption("Backend connected")
    st.sidebar.caption("LLM: configured" if health.get("llm_configured") else "LLM: add API key in .env")

if page=="Dashboard":
    st.markdown("<div class='hero'><h1>StudyForge</h1><p>Evidence-grounded study materials, quizzes, and teacher review.</p></div>",unsafe_allow_html=True)
    docs=api("GET","/api/documents") or [];jobs=api("GET","/api/jobs") or [];runs=api("GET","/api/workflows") or []
    a,b,c=st.columns(3);a.metric("Course documents",len(docs));b.metric("Generation jobs",len(jobs));c.metric("Email workflows",len(runs))
    st.subheader("Recent activity")
    if jobs:
        for item in jobs[:5]:
            with st.container(border=True):
                st.write(f"**{item['id'][:8]}** · {item['status']} · {item['created_at'][:19]}")
                if item.get("error"):st.warning(item["error"])
    else:st.info("Upload a course PDF, then generate materials from its evidence.")
    st.caption("Generated material remains pending until a teacher approves it.")

elif page=="Documents":
    st.title("Course documents")
    with st.form("upload",clear_on_submit=True):
        files=st.file_uploader("Upload searchable course PDFs",type=["pdf"],accept_multiple_files=True);submit=st.form_submit_button("Analyze and index",type="primary")
    if submit and files:
        progress=st.progress(0)
        for i,file in enumerate(files):
            with st.spinner(f"Extracting and indexing {file.name}…"):
                result=api("POST","/api/documents",files={"file":(file.name,file.getvalue(),"application/pdf")})
            if result:st.success(f"{result['name']}: {result['page_count']} pages · {result['chunk_count']} chunks"+(" · duplicate already indexed" if result.get("duplicate") else ""))
            progress.progress((i+1)/len(files))
    st.subheader("Library")
    for doc in api("GET","/api/documents") or []:
        with st.container(border=True):
            left,right=st.columns([5,1]);left.markdown(f"**{doc['name']}**  \n{doc['page_count']} pages · {doc['chunk_count']} searchable passages")
            if right.button("Remove",key=f"delete-{doc['id']}"):api("DELETE",f"/api/documents/{doc['id']}");st.rerun()

elif page=="Study & Quiz":
    st.title("Generate study material");docs=api("GET","/api/documents") or []
    if not docs:st.info("Upload a PDF first.")
    else:
        labels={f"{d['name']} ({d['page_count']} pages)":d["id"] for d in docs};selected=st.multiselect("Use source documents",list(labels))
        topic=st.text_input("Chapter, topic, or study goal",placeholder="e.g. Cell division and mitosis")
        if st.button("Generate notes and quiz",type="primary",disabled=not selected or not topic):
            result=api("POST","/api/generate",json={"topic":topic,"document_ids":[labels[s] for s in selected]})
            if result:
                st.session_state["job_id"]=result["job_id"]
                st.session_state.pop("last_refreshed_job",None)
                st.info("Generation started. Job status will refresh automatically.")
    jobs=api("GET","/api/jobs") or []
    if jobs:
        choices={f"{j['id'][:8]} · {j['status']} · {j['created_at'][:10]}":j["id"] for j in jobs}
        values=list(choices.values());idx=values.index(st.session_state["job_id"]) if st.session_state.get("job_id") in values else 0
        chosen=st.selectbox("Open a job",list(choices),index=idx)
        refresh_job_progress(choices[chosen])
        job=api("GET",f"/api/jobs/{choices[chosen]}")
        if job:
            st.caption(f"Job status: **{job['status']}**")
            if job.get("error"):st.error(job["error"])
            bundle=job.get("bundle")
            if bundle:
                st.subheader(bundle.get("title","Study material"));st.write(bundle.get("summary",""));tabs=st.tabs(["Notes","Quiz","Evidence"])
                with tabs[0]:
                    for note in bundle.get("notes",[]):st.markdown(f"### {note.get('heading','Notes')}");st.write(note.get("content",""));st.caption("Sources: "+cite(note.get("citations")))
                with tabs[1]:
                    questions=bundle.get("questions",[])
                    if questions:
                        with st.form(f"quiz-{job['id']}"):
                            answers={}
                            for i,q in enumerate(questions):
                                st.markdown(f"**{i+1}. [{q['difficulty']}] {q['question']}**")
                                answers[q["id"]]=st.radio("Choose one",range(4),format_func=lambda x,q=q:f"{chr(65+x)}. {q['options'][x]}",key=f"ans-{job['id']}-{q['id']}",label_visibility="collapsed")
                            grade=st.form_submit_button("Check answers")
                        if grade:
                            result=api("POST",f"/api/jobs/{job['id']}/quiz/submit",json={"answers":answers})
                            if result:
                                st.metric("Score",f"{result['score']} / {result['total']} ({result['percent']}%)");st.write(result["feedback"])
                                for detail in result["details"]:st.write(("✅" if detail["correct"] else "❌")+" "+detail["explanation"]);st.caption("Sources: "+cite(detail["citations"]))
                    else:st.info("No quiz questions were produced.")
                with tabs[2]:
                    for ev in bundle.get("evidence",[]):st.markdown(f"**{ev['source']['document']} · page {ev['source']['page']}**  \n> {ev['text']}")
                with st.expander("Specialist verification"):st.json(bundle.get("verification",{}))

elif page=="Teacher Review":
    st.title("Teacher approval");jobs=api("GET","/api/jobs") or [];pending=[j for j in jobs if j.get("bundle") and j["status"] not in ("approved","rejected")]
    token=st.text_input("Approval token (optional; required if APPROVAL_TOKEN is configured)",type="password");reviewer=st.text_input("Reviewer name",value="Teacher")
    if not pending:st.info("No generated jobs are currently awaiting review.")
    for item in pending:
        job=api("GET",f"/api/jobs/{item['id']}");bundle=job.get("bundle") if job else None
        if not bundle:continue
        with st.expander(f"{bundle.get('title')} · {item['id'][:8]}",expanded=True):
            st.write(bundle.get("summary"));st.json(bundle.get("verification",{}));st.warning("Review source passages, citations, and specialist flags. Approval is required for distribution.")
            with st.form(f"review-{item['id']}"):
                decision=st.radio("Decision",["approve","reject"],horizontal=True);comment=st.text_area("Teacher comment");edit_json=st.text_area("Optional edited bundle JSON",placeholder="Leave blank to keep generated content")
                submit=st.form_submit_button("Save teacher decision",type="primary")
            if submit:
                payload={"decision":decision,"reviewer":reviewer,"comment":comment}
                if edit_json.strip():
                    import json
                    try:payload["edited_content"]=json.loads(edit_json)
                    except json.JSONDecodeError as exc:st.error(f"Invalid JSON: {exc}");continue
                headers={"X-Approval-Token":token} if token else {};result=api("POST",f"/api/jobs/{item['id']}/approval",json=payload,headers=headers)
                if result:st.success(f"Saved: {result['status']}");st.rerun()
    st.divider();st.subheader("Distribute approved material");approved=[j for j in jobs if j["status"]=="approved"]
    if approved:
        selected=st.selectbox("Approved job",approved,format_func=lambda j:f"{j['id'][:8]} · {j['bundle']['title']}");recipient=st.text_input("Test email recipient (or use EMAIL_TEST_RECIPIENT)")
        if st.button("Send approved content via n8n and email",type="primary"):
            payload={"job_id":selected["id"]}
            if recipient:payload["recipient"]=recipient
            result=api("POST","/api/workflows/email",json=payload)
            if result:st.success(f"Workflow started: {result['run_id']}")
    else:st.caption("No approved content available for distribution.")

else:
    st.title("Workflow status");jobs=api("GET","/api/jobs") or [];runs=api("GET","/api/workflows") or [];st.subheader("Generation jobs")
    for item in jobs:
        with st.container(border=True):st.write(f"**{item['id']}** · {item['status']} · {item['created_at'][:19]}");st.caption(item.get("error") or "")
    st.subheader("n8n and delivery runs")
    for run in runs:
        with st.container(border=True):
            st.write(f"**{run['id']}** · {run['status']} · n8n: {run.get('n8n_status')} · SMTP: {run.get('email_status')} · receipt: {run.get('receipt_status')}");st.json(run.get("details",{}))
    if st.button("Refresh status"):st.rerun()
